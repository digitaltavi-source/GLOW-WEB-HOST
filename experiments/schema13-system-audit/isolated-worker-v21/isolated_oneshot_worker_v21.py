#!/usr/bin/env python3
"""
GLOW Video Host — Isolated One-Shot Preflight Worker (V2.1)
Hard-locked to /glow-gateway-4locks/, single permitted synthetic job_id,
allowlist proj-d8701b44ad06 ONLY, credit_ceiling=0, worker principal hk-worker-01.
Renderer is UNCONDITIONALLY DISABLED in code (cannot be enabled via env vars).
Anti-overlap: exclusive non-blocking flock + durable atomic fsync one-shot marker.
Journal: append-only fsync hash-chained JSONL with tamper detection.
"""
import argparse
import fcntl
import hashlib
import json
import os
import stat
import sys
import time
from datetime import datetime, timezone

# UNCONDITIONAL HARD LOCK — cannot be overridden by any environment variable.
RENDER_ENABLED = False
SOLE_ENDPOINT_ROUTE = "/glow-gateway-4locks/"
ALLOWED_PROJECT_ONLY = "proj-d8701b44ad06"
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
EXIT_JOURNAL_TAMPER = 31


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def canonical_json(obj: dict) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":")).encode("utf-8")


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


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
    if cfg.get("renderer_disabled") is not True or RENDER_ENABLED is not False:
        sys.exit(EXIT_BAD_CONFIG)
    if cfg.get("worker_scope") != "worker":
        sys.exit(EXIT_BAD_CONFIG)
    if not isinstance(cfg.get("worker_principal_id"), str) or not cfg["worker_principal_id"].startswith("hk-worker-"):
        sys.exit(EXIT_BAD_CONFIG)
    if not isinstance(cfg.get("permitted_job_id"), str) or not cfg["permitted_job_id"]:
        sys.exit(EXIT_BAD_JOB_ID)
    raw_cfg = json.dumps(cfg)
    for m in DENY_PATH_MARKERS:
        if m in raw_cfg:
            sys.exit(EXIT_BAD_CONFIG)
    return cfg


def verify_cred_file_mode(cred_path: str) -> None:
    st = os.stat(cred_path)
    mode = stat.S_IMODE(st.st_mode)
    if mode != 0o600:
        sys.exit(EXIT_BAD_CRED_PERM)


def read_journal_tail(journal_path: str):
    if not os.path.exists(journal_path):
        return 0, GENESIS_HASH, set()
    seq = 0
    prev = GENESIS_HASH
    seen_events = set()
    with open(journal_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            rec = json.loads(line)
            h = rec.get("hash")
            body = {k: v for k, v in rec.items() if k != "hash"}
            calc = sha256_bytes(canonical_json(body))
            if rec.get("prev_hash") != prev or h != calc:
                raise ValueError(f"JOURNAL_CHAIN_BROKEN at seq={rec.get('seq')}")
            seq = rec["seq"]
            prev = h
            seen_events.add((rec.get("job_id"), rec.get("event")))
    return seq, prev, seen_events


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


def write_oneshot_marker(marker_path: str, job_id: str, last_hash: str, seq: int) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(marker_path)), mode=0o700, exist_ok=True)
    tmp = marker_path + ".tmp"
    doc = {
        "consumed": True,
        "job_id": job_id,
        "consumed_at_utc": now_iso(),
        "last_journal_seq": seq,
        "last_journal_hash": last_hash,
        "render_invocations": 0,
        "credit": 0,
    }
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(doc, f, sort_keys=True, indent=2)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, marker_path)
    fsync_dir(marker_path)


def verify_job_gate(cfg: dict, candidate: dict) -> tuple[bool, int, str]:
    if candidate.get("route") != SOLE_ENDPOINT_ROUTE:
        return False, EXIT_BAD_ROUTE, "REJECT_ROUTE_NOT_ISOLATED"
    if candidate.get("job_id") != cfg["permitted_job_id"]:
        return False, EXIT_BAD_JOB_ID, "REJECT_JOB_ID_NOT_PERMITTED"
    if candidate.get("project_id") != ALLOWED_PROJECT_ONLY:
        return False, EXIT_BAD_PROJECT, "REJECT_PROJECT_NOT_ALLOWLISTED"
    if candidate.get("credit_ceiling", 0) != 0:
        return False, EXIT_BAD_CREDIT, "REJECT_CREDIT_NOT_ZERO"
    return True, EXIT_OK, "ACCEPT_DRY_RUN_NO_RENDER"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=False)
    ap.add_argument("--lock-file", required=False)
    ap.add_argument("--marker-file", required=False)
    ap.add_argument("--journal-file", required=False)
    ap.add_argument("--cred-file", required=False)
    ap.add_argument("--hold-sec", type=float, default=0.0)
    ap.add_argument("--candidate-json", required=False)
    ap.add_argument("--verify-journal", required=False)
    ap.add_argument("--resume-journal-only", action="store_true")
    args = ap.parse_args()

    if args.verify_journal:
        try:
            seq, last_h, _ = read_journal_tail(args.verify_journal)
            print(json.dumps({"ok": True, "entries": seq, "last_hash": last_h}))
            sys.exit(EXIT_OK)
        except Exception as e:
            print(json.dumps({"ok": False, "error": str(e)}))
            sys.exit(EXIT_JOURNAL_TAMPER)

    cfg = load_locked_config(args.config)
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
            print(json.dumps({"ok": False, "error": "CONCURRENT_LOCK_HELD", "claims": 0}))
            sys.exit(EXIT_CONCURRENT_LOCK)

        if args.resume_journal_only:
            entry = append_journal(
                journal_path,
                cfg["permitted_job_id"],
                "PREFLIGHT_RESUMED_REPLAY_CHECK",
                {"render_invocations": 0, "credit": 0, "mode": "DRY_RUN_RESUME"},
            )
            seq, last_h, _ = read_journal_tail(journal_path)
            print(json.dumps({"ok": True, "entry": entry, "seq": seq, "last_hash": last_h, "claims": 0}))
            sys.exit(EXIT_OK)

        if os.path.exists(marker_path):
            print(json.dumps({"ok": False, "error": "ONESHOT_ALREADY_CONSUMED", "claims": 0}))
            sys.exit(EXIT_ONESHOT_CONSUMED)

        if cred_path and os.path.exists(cred_path):
            verify_cred_file_mode(cred_path)

        # Hold flock briefly if testing concurrent invocation overlap.
        if args.hold_sec > 0:
            time.sleep(args.hold_sec)

        candidate = json.loads(args.candidate_json) if args.candidate_json else {
            "route": cfg["endpoint_route"],
            "job_id": cfg["permitted_job_id"],
            "project_id": ALLOWED_PROJECT_ONLY,
            "credit_ceiling": 0,
        }
        ok, code, reason = verify_job_gate(cfg, candidate)
        if not ok:
            print(json.dumps({"ok": False, "error": reason, "exit_code": code, "claims": 0}))
            sys.exit(code)

        # Unconditionally NO RENDER — record dry-run receipt & consume one-shot marker atomically.
        e1 = append_journal(
            journal_path,
            cfg["permitted_job_id"],
            "PREFLIGHT_STARTED",
            {"worker_principal_id": cfg["worker_principal_id"], "route": SOLE_ENDPOINT_ROUTE, "render_enabled": RENDER_ENABLED},
        )
        e2 = append_journal(
            journal_path,
            cfg["permitted_job_id"],
            "PREFLIGHT_DRY_RUN_ACCEPTED",
            {"project_id": ALLOWED_PROJECT_ONLY, "credit": 0, "render_invocations": 0, "header_contract": "X-Glow-Principal-Token"},
        )
        write_oneshot_marker(marker_path, cfg["permitted_job_id"], e2["hash"], e2["seq"])
        print(json.dumps({
            "ok": True,
            "status": "DRY_RUN_ACCEPTED_NO_RENDER",
            "job_id": cfg["permitted_job_id"],
            "worker_principal_id": cfg["worker_principal_id"],
            "render_invocations": 0,
            "credit": 0,
            "claims": 0,
            "journal_seq": e2["seq"],
            "journal_last_hash": e2["hash"],
            "events": [e1["event"], e2["event"]],
        }))
        sys.exit(EXIT_OK)
    finally:
        try:
            fcntl.flock(lock_fd, fcntl.LOCK_UN)
        finally:
            os.close(lock_fd)


if __name__ == "__main__":
    main()
