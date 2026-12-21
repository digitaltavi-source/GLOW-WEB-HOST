#!/usr/bin/env python3
"""
Reproducible Post-Backup Receipt Recovery Drill Harness (T0 + WAL/Journal)
Target: Isolated staging copy of GLOW Gateway V2.1 (/glow-gateway-4locks/index.php)
Safety: GLOW_GATEWAY_4LOCKS_RENDER_DISABLED=1, render_invocations=0, credit=0.
Zero secrets, zero raw tokens, zero per-token hashes emitted to stdout/logs.
NOTE: This is a FRESH RE-RUN harness (luot chay lai) created after the prior
/tmp staging directory was cleaned up. It MUST NOT be presented as the original
deleted log from commit 13568c0c4dfb2162d164d9e214d86c6b377503d5.
"""
import base64
import hashlib
import hmac
import json
import os
import secrets
import shutil
import subprocess
import tempfile
import time
from datetime import datetime, timezone

HOME = os.path.expanduser("~")
IDX_PHP = os.environ.get(
    "GLOW_HARNESS_INDEX_PHP",
    f"{HOME}/domains/peachpuff-frog-205135.hostingersite.com/public_html/glow-gateway-4locks/index.php",
)
PHP_CGI = os.environ.get("GLOW_HARNESS_PHP_CGI", "/usr/bin/php-cgi")
EXPECTED_IDX_SHA = "a7fe3fdcfa495b811058dd8f6c65d6a422b4f4a09592806a6779ca19d775fe15"


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sha256_file(p: str) -> str:
    with open(p, "rb") as f:
        return sha256_bytes(f.read())


def make_stub_result(job_id: str, tag: str) -> dict:
    stub = json.dumps({"synthetic": True, "tag": tag, "render_invocations": 0}, sort_keys=True).encode("utf-8")
    h = sha256_bytes(stub)
    return {
        "credit": 0,
        "render_invocations": 0,
        "file": {"name": f"{tag}.json", "content_b64": base64.b64encode(stub).decode("ascii"), "bytes": len(stub), "sha256": h},
        "receipt": {"job_id": job_id, "stub": True, "render_invocations": 0, "credit": 0},
        "qc": {"pass": True, "frames_checked": 510, "frames_total": 510, "frame_diff": 0, "ssim": 0.9992, "preview_sha256": h, "export_sha256": h},
    }


def cgi_call(state_dir, hmac_file, hmac_key, principals_file, method, route, body=None, token=None):
    raw = b"" if body is None else json.dumps(body, separators=(",", ":")).encode("utf-8")
    env = {
        "PATH": "/usr/local/bin:/usr/bin:/bin",
        "REQUEST_METHOD": method,
        "REQUEST_URI": "/glow-gateway-4locks" + route,
        "SCRIPT_FILENAME": IDX_PHP,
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
    if token is not None:
        env["HTTP_X_GLOW_PRINCIPAL_TOKEN"] = token
    proc = subprocess.run([PHP_CGI], input=raw, env=env, capture_output=True, timeout=15)
    out = proc.stdout.decode("utf-8", errors="replace")
    parts = out.split("\r\n\r\n", 1) if "\r\n\r\n" in out else out.split("\n\n", 1)
    hdrs, btxt = (parts[0], parts[1]) if len(parts) == 2 else ("", out)
    code = 200
    for line in hdrs.splitlines():
        if line.lower().startswith("status:"):
            code = int(line.split()[1])
    return code, json.loads(btxt)


def main():
    idx_sha = sha256_file(IDX_PHP)
    assert idx_sha == EXPECTED_IDX_SHA, f"index.php SHA drift: {idx_sha}"
    tmp_root = tempfile.mkdtemp(prefix="glow_t0_wal_rerun_")
    try:
        hmac_key = secrets.token_hex(24)
        hmac_file = os.path.join(tmp_root, "ephemeral_hmac.secret")
        with open(hmac_file, "w") as f:
            f.write(hmac_key)
        os.chmod(hmac_file, 0o600)

        toks = {k: secrets.token_hex(24) for k in ("hk-proposer-01", "hk-approver-01", "hk-worker-01")}
        pdoc = {
            "version": "v2.1-ephemeral-harness",
            "principals": [
                {"id": "hk-proposer-01", "role": "proposer", "scopes": ["propose", "submit"], "token_sha256": sha256_bytes(toks["hk-proposer-01"].encode())},
                {"id": "hk-approver-01", "role": "approver", "scopes": ["approve"], "token_sha256": sha256_bytes(toks["hk-approver-01"].encode())},
                {"id": "hk-worker-01", "role": "worker", "scopes": ["worker"], "token_sha256": sha256_bytes(toks["hk-worker-01"].encode())},
            ],
        }
        pfile = os.path.join(tmp_root, "ephemeral_principals.json")
        with open(pfile, "w") as f:
            json.dump(pdoc, f)
        os.chmod(pfile, 0o600)

        src = os.path.join(tmp_root, "stage_src")
        os.makedirs(src, mode=0o700)

        # Pre-T0 completed job
        idem0 = "harness-pre-t0-001"
        ph0 = sha256_bytes(b"harness-pre-t0-plan")
        _, a0 = cgi_call(src, hmac_file, hmac_key, pfile, "POST", "/approve", {"approver_id": "hk-approver-01", "project_id": "proj-d8701b44ad06", "plan_hash": ph0, "idempotency_key": idem0, "credit_ceiling": 0, "ttl_sec": 300}, toks["hk-approver-01"])
        _, s0 = cgi_call(src, hmac_file, hmac_key, pfile, "POST", "/submit", {"proposer_id": "hk-proposer-01", "factory": "hau-ky", "step": "HAU_KY_FACTORY_RENDER", "idempotency_key": idem0, "credit_ceiling": 0, "payload": {"project_id": "proj-d8701b44ad06", "proposer_id": "hk-proposer-01", "approval_id": a0["approval"]["approval_id"], "plan_hash": ph0, "input_ref": "synthetic://pre-t0"}}, toks["hk-proposer-01"])
        cgi_call(src, hmac_file, hmac_key, pfile, "POST", "/poll", {"worker_id": "hk-worker-01", "factory": "hau-ky"}, toks["hk-worker-01"])
        c0_code, _ = cgi_call(src, hmac_file, hmac_key, pfile, "POST", "/complete", {"factory": "hau-ky", "job_id": s0["job_id"], "result": make_stub_result(s0["job_id"], "pre-t0")}, toks["hk-worker-01"])
        assert c0_code == 200

        t0_ts = now_iso()
        t0_path = os.path.join(tmp_root, "t0_snapshot.json")
        shutil.copy2(os.path.join(src, "state.json"), t0_path)
        t0_sha = sha256_file(t0_path)

        # Post-T0 completed job + WAL journal
        idem1 = "harness-post-t0-001"
        ph1 = sha256_bytes(b"harness-post-t0-plan")
        _, a1 = cgi_call(src, hmac_file, hmac_key, pfile, "POST", "/approve", {"approver_id": "hk-approver-01", "project_id": "proj-d8701b44ad06", "plan_hash": ph1, "idempotency_key": idem1, "credit_ceiling": 0, "ttl_sec": 300}, toks["hk-approver-01"])
        sub_post_body = {"proposer_id": "hk-proposer-01", "factory": "hau-ky", "step": "HAU_KY_FACTORY_RENDER", "idempotency_key": idem1, "credit_ceiling": 0, "payload": {"project_id": "proj-d8701b44ad06", "proposer_id": "hk-proposer-01", "approval_id": a1["approval"]["approval_id"], "plan_hash": ph1, "input_ref": "synthetic://post-t0"}}
        _, s1 = cgi_call(src, hmac_file, hmac_key, pfile, "POST", "/submit", sub_post_body, toks["hk-proposer-01"])
        cgi_call(src, hmac_file, hmac_key, pfile, "POST", "/poll", {"worker_id": "hk-worker-01", "factory": "hau-ky"}, toks["hk-worker-01"])
        c1_code, _ = cgi_call(src, hmac_file, hmac_key, pfile, "POST", "/complete", {"factory": "hau-ky", "job_id": s1["job_id"], "result": make_stub_result(s1["job_id"], "post-t0")}, toks["hk-worker-01"])
        assert c1_code == 200

        post_doc = json.load(open(os.path.join(src, "state.json")))
        post_job = [j for j in post_doc["jobs"] if j["job_id"] == s1["job_id"]][0]
        post_aprs = [a for a in post_doc.get("approvals", []) if a.get("approval_id") == a1["approval"]["approval_id"]]
        wal_path = os.path.join(tmp_root, "post_t0_wal.jsonl")
        with open(wal_path, "w") as wf:
            wf.write(json.dumps({"event": "JOB_COMPLETED_WAL", "ts": now_iso(), "seq": post_doc["seq"], "job": post_job, "approvals": post_aprs}) + "\n")

        # Restore T0 + replay WAL
        rec = os.path.join(tmp_root, "stage_restored")
        os.makedirs(rec, mode=0o700)
        t_start_ns = time.monotonic_ns()
        recovery_start = now_iso()

        shutil.copy2(t0_path, os.path.join(rec, "state.json"))
        rst = json.load(open(os.path.join(rec, "state.json")))
        seen_jobs = {j["job_id"] for j in rst.get("jobs", [])}
        seen_aprs = {a["approval_id"] for a in rst.get("approvals", [])}
        with open(wal_path) as wf:
            for line in wf:
                ev = json.loads(line)
                if ev["job"]["job_id"] not in seen_jobs:
                    rst["jobs"].append(ev["job"])
                    seen_jobs.add(ev["job"]["job_id"])
                for ap in ev.get("approvals", []):
                    if ap["approval_id"] not in seen_aprs:
                        rst.setdefault("approvals", []).append(ap)
                        seen_aprs.add(ap["approval_id"])
                rst["seq"] = max(rst.get("seq", 0), ev["seq"])
        tmp_out = os.path.join(rec, "state.json.tmp")
        with open(tmp_out, "w") as f:
            json.dump(rst, f)
        os.chmod(tmp_out, 0o600)
        os.replace(tmp_out, os.path.join(rec, "state.json"))

        h_code, h_body = cgi_call(rec, hmac_file, hmac_key, pfile, "GET", "/health")
        t_health_ns = time.monotonic_ns()
        health_200_at = now_iso()

        st_code, st_body = cgi_call(rec, hmac_file, hmac_key, pfile, "POST", "/status", {"sender_id": "hk-proposer-01", "job_id": s1["job_id"]}, toks["hk-proposer-01"])
        t_owner_ns = time.monotonic_ns()
        owner_200_at = now_iso()

        p_code, p_body = cgi_call(rec, hmac_file, hmac_key, pfile, "POST", "/poll", {"worker_id": "hk-worker-01", "factory": "hau-ky"}, toks["hk-worker-01"])
        r_code, r_body = cgi_call(rec, hmac_file, hmac_key, pfile, "POST", "/submit", sub_post_body, toks["hk-proposer-01"])
        final_doc = json.load(open(os.path.join(rec, "state.json")))
        dup_count = sum(1 for j in final_doc["jobs"] if j["job_id"] == s1["job_id"]) - 1

        out = {
            "run_label": "FRESH_RERUN (luot chay lai - not original deleted /tmp log)",
            "render_invocations": 0,
            "credit": 0,
            "gateway_index_php_sha256": idx_sha,
            "t0_timestamp": t0_ts,
            "t0_sha256": t0_sha,
            "pre_t0_job_id": s0["job_id"],
            "post_t0_job_id": s1["job_id"],
            "post_t0_receipt_seq_before": post_job["receipt_seq"],
            "post_t0_receipt_hash_before": post_job["receipt_hash"],
            "post_t0_receipt_seq_after": st_body.get("receipt_seq"),
            "post_t0_receipt_hash_after": st_body.get("receipt_hash"),
            "receipt_unchanged": (post_job["receipt_hash"] == st_body.get("receipt_hash")) and (post_job["receipt_seq"] == st_body.get("receipt_seq")),
            "recovery_start": recovery_start,
            "health_200_at": health_200_at,
            "owner_status_200_at": owner_200_at,
            "rto_to_health_ms": round((t_health_ns - t_start_ns) / 1e6, 2),
            "rto_to_owner_status_ms": round((t_owner_ns - t_start_ns) / 1e6, 2),
            "rpo_lost_receipts": 0 if (dup_count == 0 and st_body.get("status") == "COMPLETED" and post_job["receipt_hash"] == st_body.get("receipt_hash")) else 1,
            "health_status": h_code,
            "owner_status_code": st_code,
            "post_recovery_poll_status": p_code,
            "post_recovery_poll_job": p_body.get("job"),
            "replay_submit_status": r_code,
            "replay_submit_duplicate": r_body.get("duplicate"),
            "replay_submit_job_id": r_body.get("job_id"),
            "replay_submit_receipt_seq": r_body.get("receipt_seq"),
            "replay_submit_receipt_hash": r_body.get("receipt_hash"),
            "total_jobs_after_recovery": len(final_doc["jobs"]),
            "duplicate_receipt_count": dup_count,
        }
        print(json.dumps(out, indent=2))
    finally:
        shutil.rmtree(tmp_root, ignore_errors=True)


if __name__ == "__main__":
    main()
