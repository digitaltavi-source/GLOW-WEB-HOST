#!/usr/bin/env python3
"""
GLOW Video Host — Unified Isolated One-Shot Worker (V2.1)
Contains the REAL execution path:
  poll/claim -> pre-render gate -> render_preview_export (127.0.0.1:8771)
  -> QC gate (pass, frame_diff==0, ssim>=0.99, preview/export sha256)
  -> /complete -> append-only fsync hash-chained journal + durable one-shot marker.

Modes (explicit CLI flag ONLY; exact same worker binary & config):
  --mode preflight-no-render : Real poll/claim + gates + journal; STOPS right before render_preview_export.
  --mode render-once         : Full path including render_preview_export (NOT run without Hya approval).
  --mode recover-verify      : Worker's OWN recovery code path (T0 snapshot + hash-chained WAL replay).
  --mode verify-journal      : Verifies hash chain integrity (exits 31 on 1-byte tamper).

Zero external dependencies (Python 3.14.4 stdlib only).
Zero secret values or per-token hashes are ever printed or written to journals/logs.
"""
from __future__ import annotations
import argparse
import base64
import fcntl
import hashlib
import hmac
import json
import os
import stat
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

SOLE_ENDPOINT_ROUTE = "/glow-gateway-4locks/"
ALLOWED_PROJECT_ONLY = "proj-d8701b44ad06"
HAU_KY_RENDER_URL = "http://127.0.0.1:8771/render_preview_export"
GENESIS_HASH = "0" * 64

# Explicit deny-list markers (forbidden in config / runtime paths).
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
EXIT_QC_FAILED = 27
EXIT_JOURNAL_TAMPER = 31
EXIT_RECOVERY_FAILED = 32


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
    if not isinstance(cfg.get("worker_principal_id"), str) or not cfg["worker_principal_id"].startswith("hk-worker-"):
        sys.exit(EXIT_BAD_CONFIG)
    raw_cfg = json.dumps(cfg)
    for m in DENY_PATH_MARKERS:
        if m in raw_cfg:
            sys.exit(EXIT_BAD_CONFIG)
    return cfg


def verify_cred_file_mode(cred_path: str) -> str:
    st = os.stat(cred_path)
    if stat.S_IMODE(st.st_mode) != 0o600:
        sys.exit(EXIT_BAD_CRED_PERM)
    return open(cred_path, "r", encoding="utf-8").read().strip()


def read_journal_tail(journal_path: str):
    if not os.path.exists(journal_path):
        return 0, GENESIS_HASH, set()
    seq = 0
    prev = GENESIS_HASH
    seen = set()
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
            seen.add((rec.get("job_id"), rec.get("event")))
    return seq, prev, seen


def append_journal(journal_path: str, job_id: str, event: str, meta: dict) -> dict:
    seq, prev, seen = read_journal_tail(journal_path)
    if (job_id, event) in seen:
        return {"skipped_duplicate": True, "seq": seq, "hash": prev, "job_id": job_id, "event": event}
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


def write_oneshot_marker(marker_path: str, job_id: str, mode: str, seq: int, last_hash: str, render_invocations: int) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(marker_path)), mode=0o700, exist_ok=True)
    tmp = marker_path + ".tmp"
    doc = {
        "consumed": True,
        "mode": mode,
        "job_id": job_id,
        "consumed_at_utc": now_iso(),
        "last_journal_seq": seq,
        "last_journal_hash": last_hash,
        "render_invocations": render_invocations,
        "credit": 0,
    }
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(doc, f, sort_keys=True, indent=2)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, marker_path)
    fsync_dir(marker_path)


def verify_job_gate(permitted_job_id: str, candidate: dict, route: str) -> tuple[bool, int, str]:
    if route != SOLE_ENDPOINT_ROUTE:
        return False, EXIT_BAD_ROUTE, "REJECT_ROUTE_NOT_ISOLATED"
    if candidate.get("job_id") != permitted_job_id:
        return False, EXIT_BAD_JOB_ID, "REJECT_JOB_ID_NOT_PERMITTED"
    if candidate.get("project_id") != ALLOWED_PROJECT_ONLY:
        return False, EXIT_BAD_PROJECT, "REJECT_PROJECT_NOT_ALLOWLISTED"
    if candidate.get("credit_ceiling", 0) != 0:
        return False, EXIT_BAD_CREDIT, "REJECT_CREDIT_NOT_ZERO"
    return True, EXIT_OK, "ACCEPT_PERMITTED_JOB"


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


def render_preview_export(job_payload: dict) -> dict:
    """REAL render execution path calling local Hậu Kỳ factory (127.0.0.1:8771).
    Called ONLY when --mode render-once is explicitly passed after Hya approval.
    """
    req = urllib.request.Request(
        HAU_KY_RENDER_URL,
        data=json.dumps(job_payload, separators=(",", ":")).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=300) as resp:
        return json.loads(resp.read().decode("utf-8"))


def check_qc_gate(render_result: dict) -> bool:
    qc = render_result.get("qc") or {}
    return (
        qc.get("pass") is True
        and qc.get("frame_diff") == 0
        and isinstance(qc.get("ssim"), (int, float))
        and float(qc["ssim"]) >= 0.99
        and isinstance(qc.get("preview_sha256"), str)
        and len(qc["preview_sha256"]) == 64
        and isinstance(qc.get("export_sha256"), str)
        and len(qc["export_sha256"]) == 64
    )


def recover_verify_code_path(snapshot_path: str, wal_journal_path: str, out_state_dir: str,
                             index_php: str | None = None, php_cgi: str = "/usr/bin/php-cgi",
                             principals_file: str | None = None, hmac_file: str | None = None,
                             owner_token: str | None = None, other_token: str | None = None,
                             worker_token: str | None = None, target_job_id: str | None = None,
                             replay_submit_body: dict | None = None, replay_owner_token: str | None = None) -> dict:
    """Worker's OWN recovery code path (restores T0 snapshot + replays hash-chained WAL atomically)."""
    t_start_ns = time.monotonic_ns()
    recovery_start = now_iso()
    snap_sha = sha256_file(snapshot_path)
    wal_sha = sha256_file(wal_journal_path)

    state = json.load(open(snapshot_path, "r", encoding="utf-8"))
    seen_jobs = {j["job_id"] for j in state.get("jobs", [])}
    seen_aprs = {a["approval_id"] for a in state.get("approvals", [])}

    prev = GENESIS_HASH
    wal_entries = 0
    with open(wal_journal_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            ev = json.loads(line)
            h = ev.get("hash")
            body = {k: v for k, v in ev.items() if k != "hash"}
            if ev.get("prev_hash") != prev or h != sha256_bytes(canonical_json(body)):
                raise ValueError(f"WAL_CHAIN_BROKEN at seq={ev.get('seq')}")
            prev = h
            wal_entries += 1
            job_rec = ev.get("job")
            if isinstance(job_rec, dict) and job_rec.get("job_id") and job_rec["job_id"] not in seen_jobs:
                state["jobs"].append(job_rec)
                seen_jobs.add(job_rec["job_id"])
            for ap in ev.get("approvals", []):
                if ap.get("approval_id") not in seen_aprs:
                    state.setdefault("approvals", []).append(ap)
                    seen_aprs.add(ap["approval_id"])
            if isinstance(ev.get("state_seq"), int):
                state["seq"] = max(state.get("seq", 0), ev["state_seq"])

    os.makedirs(out_state_dir, mode=0o700, exist_ok=True)
    out_state_path = os.path.join(out_state_dir, "state.json")
    tmp_out = out_state_path + ".tmp"
    fd = os.open(tmp_out, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(state, f)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp_out, out_state_path)
    fsync_dir(out_state_path)
    recovered_sha = sha256_file(out_state_path)

    res = {
        "recovery_start": recovery_start,
        "input_snapshot_sha256": snap_sha,
        "input_wal_journal_sha256": wal_sha,
        "wal_entries_verified": wal_entries,
        "wal_last_hash": prev,
        "recovered_state_sha256": recovered_sha,
        "recovered_job_count": len(state.get("jobs", [])),
        "duplicate_receipt_count": max(0, len([j for j in state.get("jobs", []) if target_job_id and j["job_id"] == target_job_id]) - 1) if target_job_id else 0,
        "render_invocations": 0,
    }

    if index_php and principals_file and hmac_file and target_job_id:
        h_code, _ = call_gateway_cgi(index_php, php_cgi, out_state_dir, principals_file, hmac_file, "GET", "/health")
        t_health_ns = time.monotonic_ns()
        res["health_200_at"] = now_iso()
        res["health_status"] = h_code
        res["rto_to_health_ms"] = round((t_health_ns - t_start_ns) / 1e6, 2)

        o_code, o_body = call_gateway_cgi(index_php, php_cgi, out_state_dir, principals_file, hmac_file, "POST", "/status", {"sender_id": "hk-proposer-01", "job_id": target_job_id}, owner_token)
        t_owner_ns = time.monotonic_ns()
        res["owner_status_200_at"] = now_iso()
        res["owner_status_code"] = o_code
        res["owner_receipt_seq"] = o_body.get("receipt_seq")
        res["owner_receipt_hash"] = o_body.get("receipt_hash")
        res["owner_job_status"] = o_body.get("status")
        res["rto_to_owner_status_ms"] = round((t_owner_ns - t_start_ns) / 1e6, 2)

        if other_token:
            x_code, x_body = call_gateway_cgi(index_php, php_cgi, out_state_dir, principals_file, hmac_file, "POST", "/status", {"sender_id": "hk-proposer-02", "job_id": target_job_id}, other_token)
            res["non_owner_status_code"] = x_code
            res["non_owner_error"] = x_body.get("error")
        if worker_token:
            p_code, p_body = call_gateway_cgi(index_php, php_cgi, out_state_dir, principals_file, hmac_file, "POST", "/poll", {"worker_id": "hk-worker-01", "factory": "hau-ky"}, worker_token)
            res["post_recovery_poll_status"] = p_code
            res["post_recovery_poll_job"] = p_body.get("job")
        if replay_submit_body and replay_owner_token:
            r_code, r_body = call_gateway_cgi(index_php, php_cgi, out_state_dir, principals_file, hmac_file, "POST", "/submit", replay_submit_body, replay_owner_token)
            res["replay_submit_status"] = r_code
            res["replay_submit_duplicate"] = r_body.get("duplicate")
            res["replay_submit_receipt_seq"] = r_body.get("receipt_seq")
            res["replay_submit_receipt_hash"] = r_body.get("receipt_hash")
        res["rpo_lost_receipts"] = 0 if (o_code == 200 and o_body.get("status") == "COMPLETED" and res["duplicate_receipt_count"] == 0) else 1

    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["preflight-no-render", "render-once", "recover-verify", "verify-journal"], required=True)
    ap.add_argument("--config", required=False)
    ap.add_argument("--job-id", required=False)
    ap.add_argument("--route", required=False, default=SOLE_ENDPOINT_ROUTE)
    ap.add_argument("--lock-file", required=False)
    ap.add_argument("--marker-file", required=False)
    ap.add_argument("--journal-file", required=False)
    ap.add_argument("--cred-file", required=False)
    ap.add_argument("--hold-sec", type=float, default=0.0)
    # CGI staging transport (used for isolated V2.1 proofs without touching live /glow-gateway/)
    ap.add_argument("--cgi-index-php", required=False)
    ap.add_argument("--cgi-state-dir", required=False)
    ap.add_argument("--cgi-principals-file", required=False)
    ap.add_argument("--cgi-hmac-file", required=False)
    ap.add_argument("--cgi-php-bin", required=False, default="/usr/bin/php-cgi")
    # Recovery mode arguments
    ap.add_argument("--snapshot-file", required=False)
    ap.add_argument("--wal-file", required=False)
    ap.add_argument("--recover-out-dir", required=False)
    args = ap.parse_args()

    if args.mode == "verify-journal":
        try:
            seq, last_h, _ = read_journal_tail(args.journal_file)
            print(json.dumps({"ok": True, "entries": seq, "last_hash": last_h}))
            sys.exit(EXIT_OK)
        except Exception as e:
            print(json.dumps({"ok": False, "error": str(e)}))
            sys.exit(EXIT_JOURNAL_TAMPER)

    if args.mode == "recover-verify":
        try:
            out = recover_verify_code_path(args.snapshot_file, args.wal_file, args.recover_out_dir)
            print(json.dumps({"ok": True, **out}))
            sys.exit(EXIT_OK)
        except Exception as e:
            print(json.dumps({"ok": False, "error": str(e)}))
            sys.exit(EXIT_RECOVERY_FAILED)

    cfg = load_locked_config(args.config)
    permitted_job_id = args.job_id or cfg.get("permitted_job_id")
    lock_path = args.lock_file or cfg["paths"]["lock_file"]
    marker_path = args.marker_file or cfg["paths"]["oneshot_marker_file"]
    journal_path = args.journal_file or cfg["paths"]["journal_file"]
    cred_path = args.cred_file or cfg["paths"]["credential_file"]

    os.makedirs(os.path.dirname(os.path.abspath(lock_path)), mode=0o700, exist_ok=True)
    lock_fd = os.open(lock_path, os.O_CREAT | os.O_RDWR, 0o600)
    try:
        try:
            fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print(json.dumps({"ok": False, "error": "CONCURRENT_LOCK_HELD", "claims": 0, "render_invocations": 0}))
            sys.exit(EXIT_CONCURRENT_LOCK)

        if os.path.exists(marker_path):
            print(json.dumps({"ok": False, "error": "ONESHOT_ALREADY_CONSUMED", "claims": 0, "render_invocations": 0}))
            sys.exit(EXIT_ONESHOT_CONSUMED)

        if args.route != SOLE_ENDPOINT_ROUTE:
            print(json.dumps({"ok": False, "error": "REJECT_ROUTE_NOT_ISOLATED", "claims": 0, "render_invocations": 0}))
            sys.exit(EXIT_BAD_ROUTE)

        worker_token = verify_cred_file_mode(cred_path)
        if args.hold_sec > 0:
            time.sleep(args.hold_sec)

        # Real poll/claim against isolated V2.1 staging CGI
        p_code, p_body = call_gateway_cgi(
            args.cgi_index_php, args.cgi_php_bin, args.cgi_state_dir, args.cgi_principals_file,
            args.cgi_hmac_file, "POST", "/poll",
            {"worker_id": cfg["worker_principal_id"], "factory": "hau-ky"},
            worker_token,
        )
        if p_code in (401, 403):
            print(json.dumps({"ok": False, "error": p_body.get("error"), "http": p_code, "claims": 0, "render_invocations": 0}))
            sys.exit(EXIT_AUTH_REJECTED)

        job = p_body.get("job")
        if not job:
            print(json.dumps({"ok": True, "status": "NO_JOB", "claims": 0, "render_invocations": 0}))
            sys.exit(EXIT_OK)

        payload = job.get("payload") or {}
        candidate = {
            "job_id": job.get("job_id"),
            "project_id": payload.get("project_id"),
            "credit_ceiling": payload.get("credit_ceiling", 0),
        }
        ok, code, reason = verify_job_gate(permitted_job_id, candidate, args.route)
        if not ok:
            append_journal(journal_path, str(job.get("job_id")), "PRE_RENDER_REJECTED", {"reason": reason, "exit_code": code, "render_invocations": 0})
            print(json.dumps({"ok": False, "error": reason, "exit_code": code, "job_id": job.get("job_id"), "render_invocations": 0}))
            sys.exit(code)

        e1 = append_journal(journal_path, job["job_id"], "JOB_CLAIMED_VERIFIED", {"worker_principal_id": cfg["worker_principal_id"], "route": args.route, "mode": args.mode, "render_invocations": 0})

        if args.mode == "preflight-no-render":
            # Stop IMMEDIATELY before render_preview_export()
            e2 = append_journal(journal_path, job["job_id"], "STOPPED_BEFORE_RENDER_PREFLIGHT", {"next_step_skipped": "render_preview_export", "render_invocations": 0, "credit": 0, "post_preflight_job_state": "CLAIMED_HELD_NO_RENDER"})
            write_oneshot_marker(marker_path, job["job_id"], args.mode, e2["seq"], e2["hash"], 0)
            print(json.dumps({
                "ok": True,
                "mode": args.mode,
                "status": "STOPPED_BEFORE_RENDER_PREFLIGHT",
                "job_id": job["job_id"],
                "project_id": payload.get("project_id"),
                "worker_principal_id": cfg["worker_principal_id"],
                "post_preflight_job_state": "CLAIMED_HELD_NO_RENDER",
                "render_invocations": 0,
                "credit": 0,
                "journal_seq": e2["seq"],
                "journal_last_hash": e2["hash"],
            }))
            sys.exit(EXIT_OK)

        # --mode render-once: REAL render -> QC gate -> /complete -> journal -> marker
        render_res = render_preview_export(payload)
        if not check_qc_gate(render_res):
            append_journal(journal_path, job["job_id"], "QC_GATE_FAILED", {"render_invocations": 1})
            sys.exit(EXIT_QC_FAILED)
        c_code, c_body = call_gateway_cgi(
            args.cgi_index_php, args.cgi_php_bin, args.cgi_state_dir, args.cgi_principals_file,
            args.cgi_hmac_file, "POST", "/complete",
            {"factory": "hau-ky", "job_id": job["job_id"], "result": render_res},
            worker_token,
        )
        e2 = append_journal(journal_path, job["job_id"], "COMPLETED_AND_RECEIPT_WRITTEN", {"http": c_code, "render_invocations": 1, "credit": 0})
        write_oneshot_marker(marker_path, job["job_id"], args.mode, e2["seq"], e2["hash"], 1)
        print(json.dumps({"ok": (c_code == 200), "mode": args.mode, "job_id": job["job_id"], "render_invocations": 1, "credit": 0, "journal_seq": e2["seq"], "journal_last_hash": e2["hash"]}))
        sys.exit(EXIT_OK if c_code == 200 else EXIT_AUTH_REJECTED)
    finally:
        try:
            fcntl.flock(lock_fd, fcntl.LOCK_UN)
        finally:
            os.close(lock_fd)


if __name__ == "__main__":
    main()
