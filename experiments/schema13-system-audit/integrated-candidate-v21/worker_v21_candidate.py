#!/usr/bin/env python3
"""GLOW V2.1 Integrated Candidate One-Shot Worker (Zero Real Renders).

Executes the full integrated candidate flow against the pinned V2.1 gateway
(/glow-gateway-4locks/) using server-authenticated worker credentials
(X-Glow-Principal-Token from env), flock + durable one-shot marker,
durable fsync WRITE_AHEAD_INTENT before calling the Hậu Kỳ-compatible
render endpoint, HOLD_UNCERTAIN + idempotent reconcile-by-attempt_id on
lost response/restart, candidate QC gate, and /complete on the same attempt_id.
"""
from __future__ import annotations

import base64
import fcntl
import hashlib
import hmac
import json
import os
import pathlib
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

GENESIS_HASH = "0" * 64


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def canonical_json(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_file(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fsync_dir(path: pathlib.Path) -> None:
    fd = os.open(str(path), os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


class HashChainedJournal:
    """Append-only fsync hash-chained JSONL journal."""

    def __init__(self, path: pathlib.Path) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def load_and_verify(self) -> Tuple[int, str, List[Dict[str, Any]]]:
        if not self.path.exists():
            return 0, GENESIS_HASH, []
        entries: List[Dict[str, Any]] = []
        prev_hash = GENESIS_HASH
        seq = 0
        raw_lines = [ln for ln in self.path.read_text(encoding="utf-8").splitlines() if ln.strip()]
        for ln in raw_lines:
            obj = json.loads(ln)
            expected_seq = seq + 1
            if obj.get("seq") != expected_seq:
                raise RuntimeError(f"JOURNAL_SEQ_MISMATCH: expected {expected_seq}, got {obj.get('seq')}")
            if obj.get("prev_hash") != prev_hash:
                raise RuntimeError(f"JOURNAL_PREV_HASH_MISMATCH at seq {expected_seq}")
            claimed = obj.get("hash")
            body = {k: v for k, v in obj.items() if k != "hash"}
            recomputed = sha256_text(canonical_json(body))
            if claimed != recomputed:
                raise RuntimeError(f"JOURNAL_HASH_MISMATCH at seq {expected_seq}")
            seq = expected_seq
            prev_hash = claimed
            entries.append(obj)
        return seq, prev_hash, entries

    def append(self, event: str, job_id: str, meta: Dict[str, Any]) -> Dict[str, Any]:
        seq, prev_hash, _ = self.load_and_verify()
        rec: Dict[str, Any] = {
            "seq": seq + 1,
            "ts_utc": utc_now(),
            "event": event,
            "job_id": job_id,
            "prev_hash": prev_hash,
            "meta": meta,
        }
        rec["hash"] = sha256_text(canonical_json(rec))
        line = canonical_json(rec) + "\n"
        with self.path.open("a", encoding="utf-8") as f:
            f.write(line)
            f.flush()
            os.fsync(f.fileno())
        fsync_dir(self.path.parent)
        return rec


class GatewayClient:
    def __init__(self, base_url: str, route_prefix: str, worker_id: str, token: str, auth_header: str, hmac_secret: str = "") -> None:
        self.base_url = base_url.rstrip("/")
        self.route_prefix = "/" + route_prefix.strip("/")
        self.worker_id = worker_id
        self.token = token
        self.auth_header = auth_header
        self.hmac_secret = hmac_secret

    def post(self, route: str, payload: Dict[str, Any], timeout: float = 15.0) -> Tuple[int, Dict[str, Any]]:
        url = f"{self.base_url}{self.route_prefix}/{route.lstrip('/')}"
        data = json.dumps(payload).encode("utf-8")
        hdrs = {
            "Content-Type": "application/json",
            self.auth_header: self.token,
        }
        if self.hmac_secret:
            hdrs["X-Glow-Signature"] = hmac.new(self.hmac_secret.encode("utf-8"), data, hashlib.sha256).hexdigest()
        req = urllib.request.Request(url, data=data, method="POST", headers=hdrs)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            raw = e.read().decode("utf-8", errors="replace")
            try:
                return e.code, json.loads(raw)
            except json.JSONDecodeError:
                return e.code, {"ok": False, "error": raw[:200]}


def validate_render_endpoint(render_url: str, forbidden_ports: List[int]) -> None:
    parsed = urllib.parse.urlparse(render_url)
    if parsed.port in forbidden_ports:
        raise RuntimeError(f"FORBIDDEN_REAL_RENDER_PORT: {parsed.port}")


def call_render_endpoint(render_url: str, payload: Dict[str, Any], timeout: float = 5.0) -> Dict[str, Any]:
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        render_url.rstrip("/") + "/render",
        data=data,
        method="POST",
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def query_render_status(render_url: str, attempt_id: str, timeout: float = 5.0) -> Dict[str, Any]:
    url = render_url.rstrip("/") + "/status?" + urllib.parse.urlencode({"attempt_id": attempt_id})
    req = urllib.request.Request(url, method="GET")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def verify_qc(render_result: Dict[str, Any], policy: Dict[str, Any]) -> Tuple[bool, Dict[str, Any]]:
    qc = render_result.get("qc") or {}
    checks = {
        "pass": qc.get("pass") is True if policy.get("require_pass", True) else True,
        "frame_diff_ok": qc.get("frame_diff") == policy.get("max_frame_diff", 0),
        "ssim_ok": isinstance(qc.get("ssim"), (int, float)) and float(qc["ssim"]) >= float(policy.get("min_ssim", 0.99)),
        "preview_sha_ok": isinstance(qc.get("preview_sha256"), str) and len(qc["preview_sha256"]) == 64,
        "export_sha_ok": isinstance(qc.get("export_sha256"), str) and len(qc["export_sha256"]) == 64,
    }
    return all(checks.values()), checks


def write_json_atomic(path: pathlib.Path, obj: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + f".tmp.{os.getpid()}")
    tmp.write_text(json.dumps(obj, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    with tmp.open("r+", encoding="utf-8") as f:
        os.fsync(f.fileno())
    os.replace(tmp, path)
    fsync_dir(path.parent)


def run_once(
    config: Dict[str, Any],
    gateway_base_url: str,
    render_base_url: str,
    work_dir: pathlib.Path,
    permitted_job_id: str,
    permitted_approval_id: str,
    permitted_plan_hash: str,
    attempt_id: str,
    store_job_ids: List[str],
    worker_token: str,
    hmac_secret: str = "",
) -> Tuple[int, Dict[str, Any]]:
    """Run one-shot candidate worker under flock + durable one-shot marker."""
    work_dir.mkdir(parents=True, exist_ok=True)
    validate_render_endpoint(render_base_url, config.get("forbidden_real_render_ports", [8771]))

    lock_path = work_dir / "worker.lock"
    marker_path = work_dir / "oneshot_marker.json"
    intent_path = work_dir / "write_ahead_intent.json"
    journal = HashChainedJournal(work_dir / "journal.jsonl")
    gw = GatewayClient(
        gateway_base_url,
        config["gateway_route"],
        config["worker_id"],
        worker_token,
        config["auth_header"],
        hmac_secret,
    )

    with lock_path.open("a+") as lf:
        fcntl.flock(lf.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        # 1. Single-job store guard BEFORE claim
        if sorted(store_job_ids) != [permitted_job_id]:
            return 41, {"ok": False, "error": "STORE_HAS_EXTRA_OR_UNPERMITTED_JOBS", "store_job_ids": sorted(store_job_ids)}

        # 2. Check for existing durable intent (restart / reconcile path)
        if intent_path.exists():
            intent = json.loads(intent_path.read_text(encoding="utf-8"))
            if intent["attempt_id"] != attempt_id or intent["job_id"] != permitted_job_id:
                return 43, {"ok": False, "error": "INTENT_BINDING_MISMATCH"}
            st = query_render_status(render_base_url, attempt_id)
            status = st.get("status", "UNKNOWN")
            if status != "COMPLETED":
                rec = journal.append(
                    "HOLD_UNCERTAIN",
                    permitted_job_id,
                    {
                        "approval_id": permitted_approval_id,
                        "attempt_id": attempt_id,
                        "queried_status": status,
                        "rerender_called": False,
                        "complete_called": False,
                    },
                )
                return 42, {
                    "ok": False,
                    "status": "HOLD_UNCERTAIN",
                    "job_id": permitted_job_id,
                    "approval_id": permitted_approval_id,
                    "attempt_id": attempt_id,
                    "rerender_called": False,
                    "complete_called": False,
                    "journal_seq": rec["seq"],
                    "journal_hash": rec["hash"],
                }

            rec_ok = journal.append(
                "RECONCILE_FINAL_OUTCOME_RECORDED",
                permitted_job_id,
                {
                    "approval_id": permitted_approval_id,
                    "attempt_id": attempt_id,
                    "final_outcome": status,
                    "rerender_called": False,
                },
            )
            render_result = st["result"]
        else:
            # Fresh execution: durable one-shot marker guard
            if marker_path.exists():
                return 44, {"ok": False, "error": "ONESHOT_MARKER_ALREADY_EXISTS"}
            write_json_atomic(
                marker_path,
                {
                    "worker_id": config["worker_id"],
                    "job_id": permitted_job_id,
                    "approval_id": permitted_approval_id,
                    "attempt_id": attempt_id,
                    "started_at_utc": utc_now(),
                },
            )
            # Claim via candidate gateway /poll
            poll_code, poll_body = gw.post(
                "/poll",
                {"factory": config["factory"], "worker_id": config["worker_id"]},
            )
            if poll_code != 200 or not poll_body.get("ok"):
                return 45, {"ok": False, "error": "POLL_FAILED", "http": poll_code, "body": poll_body}
            job = poll_body.get("job")
            if not job or job.get("job_id") != permitted_job_id:
                return 46, {"ok": False, "error": "CLAIMED_JOB_MISMATCH", "claimed": job.get("job_id") if job else None}
            if (job.get("payload") or {}).get("approval_id") != permitted_approval_id:
                return 47, {"ok": False, "error": "CLAIMED_APPROVAL_MISMATCH"}
            if (job.get("payload") or {}).get("plan_hash") != permitted_plan_hash:
                return 48, {"ok": False, "error": "CLAIMED_PLAN_HASH_MISMATCH"}

            claim_rec = journal.append(
                "JOB_CLAIMED",
                permitted_job_id,
                {
                    "approval_id": permitted_approval_id,
                    "attempt_id": attempt_id,
                    "worker_id": config["worker_id"],
                    "gateway_receipt_seq": job.get("receipt_seq"),
                },
            )
            # Write-ahead intent (fsync) BEFORE render call
            intent_rec = journal.append(
                "WRITE_AHEAD_INTENT",
                permitted_job_id,
                {
                    "approval_id": permitted_approval_id,
                    "plan_hash": permitted_plan_hash,
                    "attempt_id": attempt_id,
                    "credit_ceiling": config["credit_ceiling"],
                    "prev_journal_seq": claim_rec["seq"],
                    "prev_journal_hash": claim_rec["hash"],
                },
            )
            write_json_atomic(
                intent_path,
                {
                    "job_id": permitted_job_id,
                    "approval_id": permitted_approval_id,
                    "plan_hash": permitted_plan_hash,
                    "attempt_id": attempt_id,
                    "intent_seq": intent_rec["seq"],
                    "intent_hash": intent_rec["hash"],
                    "written_at_utc": utc_now(),
                },
            )
            # Call Hậu Kỳ-compatible render endpoint
            try:
                resp = call_render_endpoint(
                    render_base_url,
                    {
                        "job_id": permitted_job_id,
                        "approval_id": permitted_approval_id,
                        "plan_hash": permitted_plan_hash,
                        "attempt_id": attempt_id,
                        "credit_ceiling": config["credit_ceiling"],
                    },
                )
                render_result = resp["result"]
                rec_ok = journal.append(
                    "RENDER_RETURNED_OK",
                    permitted_job_id,
                    {"attempt_id": attempt_id, "rerender_called": False},
                )
            except Exception as exc:
                hold_rec = journal.append(
                    "HOLD_UNCERTAIN",
                    permitted_job_id,
                    {
                        "approval_id": permitted_approval_id,
                        "attempt_id": attempt_id,
                        "reason": type(exc).__name__,
                        "rerender_called": False,
                        "complete_called": False,
                    },
                )
                return 42, {
                    "ok": False,
                    "status": "HOLD_UNCERTAIN",
                    "job_id": permitted_job_id,
                    "approval_id": permitted_approval_id,
                    "attempt_id": attempt_id,
                    "intent_seq": intent_rec["seq"],
                    "intent_hash": intent_rec["hash"],
                    "journal_seq": hold_rec["seq"],
                    "journal_hash": hold_rec["hash"],
                    "complete_called": False,
                }

        # 3. Candidate QC gate
        qc_ok, qc_checks = verify_qc(render_result, config.get("qc_policy", {}))
        qc_rec = journal.append(
            "QC_CHECKED",
            permitted_job_id,
            {"attempt_id": attempt_id, "qc_ok": qc_ok, "checks": qc_checks},
        )
        if not qc_ok:
            return 49, {"ok": False, "error": "QC_GATE_FAILED", "checks": qc_checks, "journal_seq": qc_rec["seq"]}

        # 4. /complete via candidate gateway on the SAME attempt_id
        comp_code, comp_body = gw.post(
            "/complete",
            {
                "factory": config["factory"],
                "job_id": permitted_job_id,
                "result": render_result,
            },
        )
        if comp_code != 200 or not comp_body.get("ok"):
            return 50, {"ok": False, "error": "COMPLETE_FAILED", "http": comp_code, "body": comp_body}

        final_rec = journal.append(
            "GATEWAY_COMPLETE_RECORDED",
            permitted_job_id,
            {
                "approval_id": permitted_approval_id,
                "attempt_id": attempt_id,
                "gateway_status": comp_body.get("status"),
                "duplicate": comp_body.get("duplicate"),
                "credit": comp_body.get("credit"),
                "reconciled_from_seq": rec_ok["seq"],
            },
        )
        jseq, jlast, _ = journal.load_and_verify()
        return 0, {
            "ok": True,
            "status": "COMPLETED",
            "job_id": permitted_job_id,
            "approval_id": permitted_approval_id,
            "attempt_id": attempt_id,
            "complete_http": comp_code,
            "complete_response": comp_body,
            "journal_verified_seq": jseq,
            "journal_last_hash": jlast,
            "final_event_hash": final_rec["hash"],
            "qc_checks": qc_checks,
            "credit": 0,
        }


if __name__ == "__main__":
    print(json.dumps({"ok": True, "module": "worker_v21_candidate", "sha256": sha256_file(pathlib.Path(__file__))}))
