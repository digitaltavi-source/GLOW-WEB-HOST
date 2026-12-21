#!/usr/bin/env python3
"""
GLOW Video Host — Isolated One-Shot Worker V2.1 (Final Two Points)
- Single approval-bound job in isolated store (stops BEFORE claim on extra job / mismatch).
- Durable fsync write-ahead intent BEFORE calling renderer/stub endpoint.
- Lost-response / restart -> HOLD_UNCERTAIN reconcile by attempt_id (zero re-render, zero new attempt).
- Post-recovery chain head alignment (journal == state == WAL) + next receipt continuity.
Zero external dependencies (Python stdlib only, compatible with Python 3.9 and 3.14.4).
Zero secret values or per-token hashes emitted to stdout/logs/journals.
"""
from __future__ import annotations

import argparse
import fcntl
import hashlib
import hmac
import json
import os
import socket
import stat
import subprocess
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone

SOLE_ENDPOINT_ROUTE = "/glow-gateway-4locks/"
ALLOWED_PROJECT_ONLY = "proj-d8701b44ad06"
GENESIS_HASH = "0" * 64

DENY_PATH_MARKERS = (
    ".glow-gateway-state",
    "poller_hau_ky.py",
    "mcp-queue-v2",
    "mcp-queue-sop",
    "mcp-queue-v3b",
)

EXIT_OK = 0
EXIT_BAD_CONFIG = 10
EXIT_CONCURRENT_LOCK = 11
EXIT_ONESHOT_CONSUMED = 12
EXIT_BAD_ROUTE = 21
EXIT_BAD_JOB_ID = 22
EXIT_BAD_PROJECT = 23
EXIT_BAD_CREDIT = 24
EXIT_BAD_CRED_PERM = 25
EXIT_AUTH_REJECTED = 26
EXIT_STORE_EXTRA_JOBS = 41
EXIT_HOLD_UNCERTAIN = 42
EXIT_APPROVAL_MISMATCH = 43
EXIT_CHAIN_MISMATCH = 44
EXIT_JOURNAL_TAMPER = 31


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def canonical_json(obj: dict) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":")).encode("utf-8")


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sha256_file(p: str) -> str:
    with open(p, "rb") as f:
        return sha256_bytes(f.read())


def fsync_dir(path: str) -> None:
    d = os.path.dirname(os.path.abspath(path)) or "."
    fd = os.open(d, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def load_locked_config(cfg_path: str) -> dict:
    cfg = json.load(open(cfg_path, "r", encoding="utf-8"))
    if cfg.get("endpoint_route") != SOLE_ENDPOINT_ROUTE:
        sys.exit(EXIT_BAD_ROUTE)
    if cfg.get("project_allowlist") != [ALLOWED_PROJECT_ONLY]:
        sys.exit(EXIT_BAD_PROJECT)
    if cfg.get("credit_ceiling") != 0:
        sys.exit(EXIT_BAD_CREDIT)
    if cfg.get("worker_scope") != "worker":
        sys.exit(EXIT_BAD_CONFIG)
    if not isinstance(cfg.get("permitted_job_id"), str) or not cfg["permitted_job_id"]:
        sys.exit(EXIT_BAD_JOB_ID)
    raw = json.dumps(cfg)
    for m in DENY_PATH_MARKERS:
        if m in raw:
            sys.exit(EXIT_BAD_CONFIG)
    return cfg


def verify_single_job_store(jobs: list, permitted_job_id: str) -> tuple[bool, int, str]:
    ids = [j.get("job_id") for j in jobs]
    if len(ids) == 0:
        return True, EXIT_OK, "EMPTY_STORE"
    if any(jid != permitted_job_id for jid in ids):
        return False, EXIT_STORE_EXTRA_JOBS, "STORE_HAS_EXTRA_OR_UNPERMITTED_JOBS"
    return True, EXIT_OK, "SINGLE_PERMITTED_JOB_ONLY"


def verify_approval_binding(job: dict, approval: dict, permitted_job_id: str) -> tuple[bool, int, str]:
    pl = job.get("payload") or {}
    if job.get("job_id") != permitted_job_id:
        return False, EXIT_BAD_JOB_ID, "JOB_ID_MISMATCH"
    if pl.get("project_id") != ALLOWED_PROJECT_ONLY or approval.get("project_id") != ALLOWED_PROJECT_ONLY:
        return False, EXIT_BAD_PROJECT, "PROJECT_ALLOWLIST_MISMATCH"
    if approval.get("credit_ceiling") != 0 or pl.get("credit_ceiling", 0) != 0:
        return False, EXIT_BAD_CREDIT, "CREDIT_CEILING_NONZERO"
    if not approval.get("approval_id") or pl.get("approval_id") != approval.get("approval_id"):
        return False, EXIT_APPROVAL_MISMATCH, "APPROVAL_ID_MISMATCH"
    if not approval.get("plan_hash") or pl.get("plan_hash") != approval.get("plan_hash"):
        return False, EXIT_APPROVAL_MISMATCH, "PLAN_HASH_MISMATCH"
    if not approval.get("idempotency_key") or job.get("idempotency_key") != approval.get("idempotency_key"):
        return False, EXIT_APPROVAL_MISMATCH, "IDEMPOTENCY_KEY_MISMATCH"
    return True, EXIT_OK, "APPROVAL_BINDING_OK"


def read_journal_entries(journal_path: str) -> tuple[int, str, list]:
    if not os.path.exists(journal_path):
        return 0, GENESIS_HASH, []
    seq = 0
    prev = GENESIS_HASH
    out = []
    with open(journal_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            rec = json.loads(line)
            h = rec.get("hash")
            body = {k: v for k, v in rec.items() if k != "hash"}
            if rec.get("prev_hash") != prev or h != sha256_bytes(canonical_json(body)):
                raise ValueError(f"JOURNAL_CHAIN_BROKEN at seq={rec.get('seq')}")
            seq = rec["seq"]
            prev = h
            out.append(rec)
    return seq, prev, out


def append_journal(journal_path: str, job_id: str, event: str, meta: dict) -> dict:
    seq, prev, _ = read_journal_entries(journal_path)
    entry = {
        "seq": seq + 1,
        "prev_hash": prev,
        "job_id": job_id,
        "event": event,
        "ts_utc": now_iso(),
        "meta": meta,
    }
    entry["hash"] = sha256_bytes(canonical_json(entry))
    os.makedirs(os.path.dirname(os.path.abspath(journal_path)), mode=0o700, exist_ok=True)
    with open(journal_path, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, sort_keys=True, separators=(",", ":")) + "\n")
        f.flush()
        os.fsync(f.fileno())
    fsync_dir(journal_path)
    return entry


def write_ahead_intent(journal_path: str, job_id: str, approval_id: str, plan_hash: str, attempt_id: str) -> dict:
    return append_journal(
        journal_path,
        job_id,
        "WRITE_AHEAD_INTENT",
        {
            "approval_id": approval_id,
            "plan_hash": plan_hash,
            "attempt_id": attempt_id,
            "credit_ceiling": 0,
        },
    )


def find_pending_intent(entries: list, job_id: str) -> dict | None:
    intent = None
    for e in entries:
        if e.get("job_id") == job_id and e.get("event") == "WRITE_AHEAD_INTENT":
            intent = e
        if e.get("job_id") == job_id and e.get("event") == "RECONCILE_FINAL_OUTCOME_RECORDED":
            return None
    return intent


def run_intent_or_reconcile(
    journal_path: str,
    job: dict,
    approval: dict,
    permitted_job_id: str,
    attempt_id: str,
    render_url: str,
    status_url: str,
    timeout_sec: float = 1.0,
) -> tuple[int, dict]:
    """Point 1 core flow:
    - If durable WRITE_AHEAD_INTENT already exists -> NEVER re-call render_url;
      query status_url by attempt_id, stay HOLD_UNCERTAIN if unknown, or record
      final outcome without re-calling render_url if definite.
    - Otherwise write durable fsync WRITE_AHEAD_INTENT BEFORE calling render_url.
    """
    ok, code, reason = verify_approval_binding(job, approval, permitted_job_id)
    if not ok:
        return code, {"ok": False, "error": reason}

    _, _, entries = read_journal_entries(journal_path)
    pending = find_pending_intent(entries, job["job_id"])

    if pending is not None:
        pmeta = pending["meta"]
        q_url = f"{status_url}?attempt_id={pmeta['attempt_id']}"
        with urllib.request.urlopen(q_url, timeout=timeout_sec) as resp:
            st_doc = json.loads(resp.read().decode("utf-8"))
        outcome = st_doc.get("status", "UNKNOWN")
        if outcome in ("PENDING", "UNKNOWN", "IN_FLIGHT"):
            ev = append_journal(
                journal_path,
                job["job_id"],
                "HOLD_UNCERTAIN",
                {
                    "approval_id": pmeta["approval_id"],
                    "attempt_id": pmeta["attempt_id"],
                    "queried_status": outcome,
                    "rerender_called": False,
                    "complete_called": False,
                },
            )
            return EXIT_HOLD_UNCERTAIN, {
                "ok": False,
                "status": "HOLD_UNCERTAIN",
                "job_id": job["job_id"],
                "approval_id": pmeta["approval_id"],
                "attempt_id": pmeta["attempt_id"],
                "rerender_called": False,
                "complete_called": False,
                "journal_seq": ev["seq"],
                "journal_hash": ev["hash"],
            }
        # Definite outcome returned during reconcile — record WITHOUT re-calling renderer!
        ev = append_journal(
            journal_path,
            job["job_id"],
            "RECONCILE_FINAL_OUTCOME_RECORDED",
            {
                "approval_id": pmeta["approval_id"],
                "attempt_id": pmeta["attempt_id"],
                "final_outcome": outcome,
                "rerender_called": False,
            },
        )
        return EXIT_OK, {
            "ok": True,
            "status": "RECONCILED_WITHOUT_RERENDER",
            "job_id": job["job_id"],
            "approval_id": pmeta["approval_id"],
            "attempt_id": pmeta["attempt_id"],
            "final_outcome": outcome,
            "rerender_called": False,
            "journal_seq": ev["seq"],
            "journal_hash": ev["hash"],
        }

    # First attempt: durable fsync WRITE_AHEAD_INTENT BEFORE calling renderer endpoint.
    intent_ev = write_ahead_intent(
        journal_path,
        job["job_id"],
        approval["approval_id"],
        approval["plan_hash"],
        attempt_id,
    )
    req = urllib.request.Request(
        render_url,
        data=json.dumps(
            {
                "job_id": job["job_id"],
                "approval_id": approval["approval_id"],
                "plan_hash": approval["plan_hash"],
                "attempt_id": attempt_id,
                "credit_ceiling": 0,
            },
            separators=(",", ":"),
        ).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
            doc = json.loads(resp.read().decode("utf-8"))
        ev = append_journal(
            journal_path,
            job["job_id"],
            "RENDER_RESPONSE_RECEIVED",
            {"approval_id": approval["approval_id"], "attempt_id": attempt_id, "outcome": doc.get("status")},
        )
        return EXIT_OK, {"ok": True, "status": doc.get("status"), "attempt_id": attempt_id, "journal_seq": ev["seq"], "journal_hash": ev["hash"]}
    except (urllib.error.URLError, socket.timeout, TimeoutError, OSError) as exc:
        ev = append_journal(
            journal_path,
            job["job_id"],
            "HOLD_UNCERTAIN",
            {
                "approval_id": approval["approval_id"],
                "attempt_id": attempt_id,
                "reason": type(exc).__name__,
                "rerender_called": False,
                "complete_called": False,
            },
        )
        return EXIT_HOLD_UNCERTAIN, {
            "ok": False,
            "status": "HOLD_UNCERTAIN",
            "job_id": job["job_id"],
            "approval_id": approval["approval_id"],
            "attempt_id": attempt_id,
            "intent_seq": intent_ev["seq"],
            "intent_hash": intent_ev["hash"],
            "journal_seq": ev["seq"],
            "journal_hash": ev["hash"],
            "complete_called": False,
        }


def recover_and_align_chain(snapshot_path: str, wal_path: str, out_state_dir: str, out_journal_path: str) -> dict:
    """Point 2 recovery code path:
    Restores T0 snapshot + replays hash-chained WAL, writes aligned journal + state
    so journal (seq, last_hash) == state (seq, last_hash) == WAL head (seq, last_hash).
    """
    snap_sha = sha256_file(snapshot_path)
    wal_sha = sha256_file(wal_path)
    state = json.load(open(snapshot_path, "r", encoding="utf-8"))
    seen_jobs = {j["job_id"] for j in state.get("jobs", [])}
    seen_aprs = {a["approval_id"] for a in state.get("approvals", [])}

    seq = 0
    prev = GENESIS_HASH
    wal_entries = []
    with open(wal_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            ev = json.loads(line)
            h = ev.get("hash")
            body = {k: v for k, v in ev.items() if k != "hash"}
            if ev.get("prev_hash") != prev or h != sha256_bytes(canonical_json(body)):
                raise ValueError(f"WAL_CHAIN_BROKEN at seq={ev.get('seq')}")
            seq = ev["seq"]
            prev = h
            wal_entries.append(ev)
            jrec = ev.get("job")
            if isinstance(jrec, dict) and jrec.get("job_id") and jrec["job_id"] not in seen_jobs:
                state["jobs"].append(jrec)
                seen_jobs.add(jrec["job_id"])
            for ap in ev.get("approvals", []):
                if ap.get("approval_id") not in seen_aprs:
                    state.setdefault("approvals", []).append(ap)
                    seen_aprs.add(ap["approval_id"])

    # Align state chain head EXACTLY to WAL head
    state["seq"] = seq
    state["last_hash"] = prev

    os.makedirs(out_state_dir, mode=0o700, exist_ok=True)
    out_state_path = os.path.join(out_state_dir, "state.json")
    tmp_s = out_state_path + ".tmp"
    fd = os.open(tmp_s, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(state, f)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp_s, out_state_path)
    fsync_dir(out_state_path)

    # Write aligned journal copy (exact same entries -> exact same seq & last_hash)
    os.makedirs(os.path.dirname(os.path.abspath(out_journal_path)), mode=0o700, exist_ok=True)
    tmp_j = out_journal_path + ".tmp"
    fd = os.open(tmp_j, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        for ev in wal_entries:
            f.write(json.dumps(ev, sort_keys=True, separators=(",", ":")) + "\n")
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp_j, out_journal_path)
    fsync_dir(out_journal_path)

    j_seq, j_last, _ = read_journal_entries(out_journal_path)
    aligned = (j_seq == state["seq"] == seq) and (j_last == state["last_hash"] == prev)
    if not aligned:
        raise ValueError("CHAIN_HEAD_MISMATCH")

    return {
        "input_snapshot_sha256": snap_sha,
        "input_wal_sha256": wal_sha,
        "recovered_state_sha256": sha256_file(out_state_path),
        "head_seq": seq,
        "head_last_hash": prev,
        "journal_seq": j_seq,
        "journal_last_hash": j_last,
        "state_seq": state["seq"],
        "state_last_hash": state["last_hash"],
        "chain_head_aligned": aligned,
        "recovered_job_count": len(state.get("jobs", [])),
    }


def append_next_receipt(journal_path: str, state_path: str, job_id: str, receipt_payload: dict) -> dict:
    """Point 2 write path: appends next receipt with seq=head_seq+1, prev_hash=recovered_last_hash."""
    j_seq, j_last, entries = read_journal_entries(journal_path)
    st = json.load(open(state_path, "r", encoding="utf-8"))
    if j_seq != st.get("seq") or j_last != st.get("last_hash"):
        raise ValueError("PRE_APPEND_CHAIN_HEAD_MISMATCH")

    # Idempotent replay check
    for e in entries:
        if e.get("job_id") == job_id and e.get("event") == "RECEIPT_ISSUED":
            return {"duplicate": True, "receipt": e, "seq": e["seq"], "prev_hash": e["prev_hash"], "receipt_hash": e["hash"]}

    entry = {
        "seq": j_seq + 1,
        "prev_hash": j_last,
        "job_id": job_id,
        "event": "RECEIPT_ISSUED",
        "ts_utc": now_iso(),
        "meta": receipt_payload,
    }
    entry["hash"] = sha256_bytes(canonical_json(entry))
    with open(journal_path, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, sort_keys=True, separators=(",", ":")) + "\n")
        f.flush()
        os.fsync(f.fileno())
    fsync_dir(journal_path)

    st["seq"] = entry["seq"]
    st["last_hash"] = entry["hash"]
    tmp_s = state_path + ".tmp"
    fd = os.open(tmp_s, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(st, f)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp_s, state_path)
    fsync_dir(state_path)
    return {"duplicate": False, "receipt": entry, "seq": entry["seq"], "prev_hash": entry["prev_hash"], "receipt_hash": entry["hash"]}


def call_gateway_cgi(index_php: str, php_cgi: str, state_dir: str, principals_file: str, hmac_file: str,
                     method: str, route: str, body: dict | None = None, principal_token: str | None = None) -> tuple[int, dict]:
    raw = b"" if body is None else json.dumps(body, separators=(",", ":")).encode("utf-8")
    hmac_key = open(hmac_file, "r", encoding="utf-8").read().strip()
    env = {
        "PATH": "/usr/local/bin:/usr/bin:/bin",
        "REQUEST_METHOD": method,
        "REQUEST_URI": "/glow-gateway-4locks" + route,
        "SCRIPT_FILENAME": index_php,
        "REDIRECT_STATUS": "200",
        "CONTENT_TYPE": "application/json",
        "CONTENT_LENGTH": str(len(raw)),
        "GLOW_GATEWAY_4LOCKS_STATE_DIR": state_dir,
        "GLOW_GATEWAY_4LOCKS_PRINCIPALS_FILE": principals_file,
        "GLOW_GATEWAY_4LOCKS_RENDER_DISABLED": "1",
        "GLOW_GATEWAY_SECRET_FILE": hmac_file,
    }
    if method == "POST":
        env["HTTP_X_GLOW_SIGNATURE"] = hmac.new(hmac_key.encode("utf-8"), raw, hashlib.sha256).hexdigest()
    if principal_token is not None:
        env["HTTP_X_GLOW_PRINCIPAL_TOKEN"] = principal_token
    proc = subprocess.run([php_cgi], input=raw, env=env, capture_output=True, timeout=15)
    out = proc.stdout.decode("utf-8", errors="replace")
    parts = out.split("\r\n\r\n", 1) if "\r\n\r\n" in out else out.split("\n\n", 1)
    hdrs, btxt = (parts[0], parts[1]) if len(parts) == 2 else ("", out)
    code = 200
    for line in hdrs.splitlines():
        if line.lower().startswith("status:"):
            code = int(line.split()[1])
    return code, json.loads(btxt)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["verify-journal", "recover-align"], required=True)
    ap.add_argument("--journal-file", required=False)
    ap.add_argument("--snapshot-file", required=False)
    ap.add_argument("--wal-file", required=False)
    ap.add_argument("--out-state-dir", required=False)
    args = ap.parse_args()

    if args.mode == "verify-journal":
        try:
            seq, last_h, entries = read_journal_entries(args.journal_file)
            print(json.dumps({"ok": True, "entries": seq, "last_hash": last_h, "count": len(entries)}))
            sys.exit(EXIT_OK)
        except Exception as e:
            print(json.dumps({"ok": False, "error": str(e)}))
            sys.exit(EXIT_JOURNAL_TAMPER)

    if args.mode == "recover-align":
        try:
            res = recover_and_align_chain(args.snapshot_file, args.wal_file, args.out_state_dir, args.journal_file)
            print(json.dumps({"ok": True, **res}))
            sys.exit(EXIT_OK)
        except Exception as e:
            print(json.dumps({"ok": False, "error": str(e)}))
            sys.exit(EXIT_CHAIN_MISMATCH)


if __name__ == "__main__":
    main()
