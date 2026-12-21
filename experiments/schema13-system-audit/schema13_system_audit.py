"""Schema 1.3 connection-formula pilot wrapper for GLOW Web Host `/mcp-v2`.

Target tool: `glow_report_system_audit` (selected as the lowest-risk existing
write tool on `/mcp-v2`: non-destructive, closed-world, reporter-supplied audit
record only; does not advance mission phases, issue GE evidence receipts, close
defects, fetch external HTTPS URLs, or execute builds/browsers/media providers).

This module runs strictly in 0-credit isolated mode using Python stdlib only:
- zero live network/provider calls
- zero customer data
- zero credit spend
- atomic fsync writes + cross-process fcntl file locking
- honest receipts (network_isolation defaults to "unmeasured" unless probed)
"""

from __future__ import annotations

import copy
import fcntl
import hashlib
import json
import os
import re
import time
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

SCHEMA_VERSION = "1.3"
TOOL_NAME = "glow_report_system_audit"
FINDING_VERIFICATION = "REPORTER_SUPPLIED"

ALLOWED_EFFECTFUL_KEYS = frozenset({"budget_cap", "budget_cap_reason", "custody"})
ALLOWED_METADATA_KEYS = frozenset({"client_note", "trace_id", "label", "debug_tag"})

ALLOWED_AREAS = frozenset({
    "AUTH_OAUTH", "PROCESS", "CAPABILITY", "EVIDENCE", "QUALITY",
    "BUILD_DEPLOY", "PERSISTENCE", "OBSERVABILITY", "UX_PRODUCT",
    "SECURITY", "GOVERNANCE",
})
ALLOWED_SEVERITIES = frozenset({"LOW", "MEDIUM", "HIGH", "CRITICAL"})
ALLOWED_CONFIDENCES = frozenset({"OBSERVED", "HYPOTHESIS"})
ALLOWED_EVIDENCE_KINDS = frozenset({"LOG", "SOURCE", "TEST", "OBSERVATION"})
ALLOWED_SCOPES = frozenset({"FACTORY", "MISSION"})

UUID_RE = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$",
    re.IGNORECASE,
)
MISSION_RE = re.compile(r"^NM-[a-f0-9]{12}$")
COMMIT_RE = re.compile(r"^[0-9a-f]{40}$")
AUDIT_ID_RE = re.compile(r"^SA-[0-9a-f]{32}$")
MAX_REPORT_BYTES = 1024 * 1024


class Schema13Error(Exception):
    def __init__(self, code: str, message: str = "") -> None:
        self.code = code
        self.message = message or code
        super().__init__(f"{code}: {self.message}")


def _canonical_json(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_text(text: str) -> str:
    return _sha256_bytes(text.encode("utf-8"))


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()


def _fsync_dir(directory: Path) -> None:
    fd = os.open(str(directory), os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _atomic_write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.parent / f".{path.name}.{os.getpid()}.{uuid.uuid4().hex}.partial"
    with tmp.open("wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)
    _fsync_dir(path.parent)


def _atomic_write_json(path: Path, obj: Any) -> None:
    _atomic_write_bytes(path, (json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8"))


def _network_isolation_claim() -> dict[str, Any]:
    # Never self-promote via environment variables.
    return {
        "status": "unmeasured",
        "verified": False,
        "measured_in_this_run": False,
    }


def _check_non_empty_text(value: Any, field: str, max_len: int) -> str:
    if not isinstance(value, str):
        raise Schema13Error("INVALID_AUDIT_REPORT", f"{field} must be a string")
    stripped = value.strip()
    if not stripped or len(stripped) > max_len:
        raise Schema13Error("INVALID_AUDIT_REPORT", f"{field} length must be 1..{max_len}")
    return stripped


def validate_system_audit_report(raw: Any) -> dict[str, Any]:
    """Validate payload against GLOW-WEB-HOST src/system-audit.ts SystemAuditSchema."""
    if not isinstance(raw, dict):
        raise Schema13Error("INVALID_AUDIT_REPORT", "report must be a dict")
    expected_keys = {
        "submission_id", "scope", "mission_binding", "target",
        "method", "coverage", "limitations", "findings",
    }
    extra = set(raw.keys()) - expected_keys
    if extra:
        raise Schema13Error("INVALID_AUDIT_REPORT", f"unexpected keys: {sorted(extra)}")

    submission_id = raw.get("submission_id")
    if not isinstance(submission_id, str) or not UUID_RE.match(submission_id):
        raise Schema13Error("INVALID_AUDIT_REPORT", "submission_id must be a UUID")

    scope = raw.get("scope")
    if scope not in ALLOWED_SCOPES:
        raise Schema13Error("INVALID_AUDIT_REPORT", f"invalid scope: {scope!r}")

    mission_binding = raw.get("mission_binding")
    if (scope == "MISSION") != (mission_binding is not None):
        raise Schema13Error("AUDIT_SCOPE_BINDING_MISMATCH", "scope/mission_binding mismatch")
    if mission_binding is not None:
        if not isinstance(mission_binding, dict) or set(mission_binding.keys()) != {"mission_id", "expected_state_version"}:
            raise Schema13Error("INVALID_AUDIT_REPORT", "mission_binding must have exact keys")
        mid = mission_binding.get("mission_id")
        ver = mission_binding.get("expected_state_version")
        if not isinstance(mid, str) or not MISSION_RE.match(mid):
            raise Schema13Error("INVALID_AUDIT_REPORT", "invalid mission_id")
        if type(ver) is not int or ver < 1:
            raise Schema13Error("INVALID_AUDIT_REPORT", "expected_state_version must be int >= 1")

    target = raw.get("target")
    if not isinstance(target, dict) or set(target.keys()) != {"component", "source_commit", "runtime_version"}:
        raise Schema13Error("INVALID_AUDIT_REPORT", "target must have exact keys")
    _check_non_empty_text(target["component"], "target.component", 300)
    if not isinstance(target["source_commit"], str) or not COMMIT_RE.match(target["source_commit"]):
        raise Schema13Error("INVALID_AUDIT_REPORT", "target.source_commit must be 40-char lowercase hex")
    _check_non_empty_text(target["runtime_version"], "target.runtime_version", 128)

    _check_non_empty_text(raw.get("method"), "method", 2000)

    for arr_name in ("coverage", "limitations"):
        arr = raw.get(arr_name)
        if not isinstance(arr, list) or not (1 <= len(arr) <= 50):
            raise Schema13Error("INVALID_AUDIT_REPORT", f"{arr_name} must be list of 1..50 strings")
        for idx, item in enumerate(arr):
            _check_non_empty_text(item, f"{arr_name}[{idx}]", 300 if arr_name == "coverage" else 2000)

    findings = raw.get("findings")
    if not isinstance(findings, list) or len(findings) > 100:
        raise Schema13Error("INVALID_AUDIT_REPORT", "findings must be list of 0..100 items")
    seen_ids: set[str] = set()
    req_finding_keys = {
        "finding_id", "title", "area", "severity", "confidence",
        "expected_behavior", "observed_behavior", "reproduction_steps",
        "evidence", "recommended_repairs", "retest_criteria",
    }
    opt_finding_keys = {"root_cause_hypothesis"}
    for idx, f_item in enumerate(findings):
        if not isinstance(f_item, dict):
            raise Schema13Error("INVALID_AUDIT_REPORT", f"findings[{idx}] must be dict")
        fkeys = set(f_item.keys())
        if not req_finding_keys.issubset(fkeys) or (fkeys - req_finding_keys - opt_finding_keys):
            raise Schema13Error("INVALID_AUDIT_REPORT", f"findings[{idx}] invalid keys")
        fid = _check_non_empty_text(f_item["finding_id"], f"findings[{idx}].finding_id", 80)
        if fid in seen_ids:
            raise Schema13Error("AUDIT_DUPLICATE_FINDING_ID", f"duplicate finding_id: {fid}")
        seen_ids.add(fid)
        _check_non_empty_text(f_item["title"], f"findings[{idx}].title", 300)
        if f_item["area"] not in ALLOWED_AREAS:
            raise Schema13Error("INVALID_AUDIT_REPORT", f"findings[{idx}].area invalid")
        if f_item["severity"] not in ALLOWED_SEVERITIES:
            raise Schema13Error("INVALID_AUDIT_REPORT", f"findings[{idx}].severity invalid")
        if f_item["confidence"] not in ALLOWED_CONFIDENCES:
            raise Schema13Error("INVALID_AUDIT_REPORT", f"findings[{idx}].confidence invalid")
        _check_non_empty_text(f_item["expected_behavior"], f"findings[{idx}].expected_behavior", 4000)
        _check_non_empty_text(f_item["observed_behavior"], f"findings[{idx}].observed_behavior", 4000)
        if "root_cause_hypothesis" in f_item:
            _check_non_empty_text(f_item["root_cause_hypothesis"], f"findings[{idx}].root_cause_hypothesis", 4000)
        for list_k in ("reproduction_steps", "recommended_repairs", "retest_criteria"):
            lv = f_item[list_k]
            if not isinstance(lv, list) or not (1 <= len(lv) <= 20):
                raise Schema13Error("INVALID_AUDIT_REPORT", f"findings[{idx}].{list_k} invalid")
            for j, elem in enumerate(lv):
                _check_non_empty_text(elem, f"findings[{idx}].{list_k}[{j}]", 2000)
        ev = f_item["evidence"]
        if not isinstance(ev, list) or not (1 <= len(ev) <= 20):
            raise Schema13Error("INVALID_AUDIT_REPORT", f"findings[{idx}].evidence invalid")
        for j, ev_item in enumerate(ev):
            if not isinstance(ev_item, dict) or set(ev_item.keys()) != {"kind", "location", "observed"}:
                raise Schema13Error("INVALID_AUDIT_REPORT", f"findings[{idx}].evidence[{j}] invalid keys")
            if ev_item["kind"] not in ALLOWED_EVIDENCE_KINDS:
                raise Schema13Error("INVALID_AUDIT_REPORT", f"findings[{idx}].evidence[{j}].kind invalid")
            _check_non_empty_text(ev_item["location"], f"findings[{idx}].evidence[{j}].location", 2000)
            _check_non_empty_text(ev_item["observed"], f"findings[{idx}].evidence[{j}].observed", 4000)

    encoded_size = len(json.dumps(raw, ensure_ascii=False).encode("utf-8"))
    if encoded_size > MAX_REPORT_BYTES:
        raise Schema13Error("AUDIT_REPORT_SIZE_LIMIT", f"report exceeds {MAX_REPORT_BYTES} bytes")

    return copy.deepcopy(raw)


def validate_connector_effectful(options: dict[str, Any] | None) -> dict[str, Any]:
    opts = {} if options is None else dict(options)
    unknown = set(opts.keys()) - ALLOWED_EFFECTFUL_KEYS
    if unknown:
        raise Schema13Error("UNKNOWN_CONNECTOR_OPTION", f"unknown effectful keys: {sorted(unknown)}")
    if "budget_cap" not in opts:
        raise Schema13Error("INVALID_BUDGET_CAP", "budget_cap is required and must be int(0)")
    budget_cap = opts["budget_cap"]
    if type(budget_cap) is not int or budget_cap != 0:
        raise Schema13Error("INVALID_BUDGET_CAP", f"budget_cap must be strictly int(0), got {budget_cap!r} ({type(budget_cap).__name__})")
    reason = _check_non_empty_text(opts.get("budget_cap_reason", "zero-credit-pilot"), "budget_cap_reason", 200)
    custody = _check_non_empty_text(opts.get("custody", "LOCAL_ISOLATED_SANDBOX"), "custody", 100)
    return {
        "budget_cap": 0,
        "budget_cap_reason": reason,
        "custody": custody,
    }


def validate_connector_metadata(metadata: dict[str, Any] | None) -> dict[str, Any]:
    meta = {} if metadata is None else dict(metadata)
    unknown = set(meta.keys()) - ALLOWED_METADATA_KEYS
    if unknown:
        raise Schema13Error("UNKNOWN_METADATA_KEY", f"unknown metadata keys: {sorted(unknown)}")
    cleaned: dict[str, Any] = {}
    for k, v in meta.items():
        if not isinstance(v, str):
            raise Schema13Error("INVALID_METADATA", f"metadata.{k} must be a string")
        cleaned[k] = v
    return cleaned


class _Store:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)
        self.path = self.root / "store.json"
        self.lock_path = self.root / "store.json.lock"
        self.exec_locks_dir = self.root / ".exec_locks"
        self.exec_locks_dir.mkdir(parents=True, exist_ok=True)

    @contextmanager
    def locked(self) -> Iterator[dict[str, Any]]:
        self.lock_path.touch(exist_ok=True)
        with self.lock_path.open("r+") as lf:
            fcntl.flock(lf.fileno(), fcntl.LOCK_EX)
            try:
                data = self._read_unlocked()
                yield data
                _atomic_write_json(self.path, data)
            finally:
                fcntl.flock(lf.fileno(), fcntl.LOCK_UN)

    @contextmanager
    def job_exec_lock(self, job_id: str) -> Iterator[None]:
        lp = self.exec_locks_dir / f"{job_id}.lock"
        lp.touch(exist_ok=True)
        with lp.open("r+") as lf:
            fcntl.flock(lf.fileno(), fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(lf.fileno(), fcntl.LOCK_UN)

    def _read_unlocked(self) -> dict[str, Any]:
        if not self.path.exists():
            return {
                "schema_version": SCHEMA_VERSION,
                "approvals": {},
                "jobs": {},
                "idem_keys": {},
                "business_keys": {},
                "audit_effects": {},
                "receipts": {},
                "audits": {},
            }
        return json.loads(self.path.read_text(encoding="utf-8"))

    def read(self) -> dict[str, Any]:
        self.lock_path.touch(exist_ok=True)
        with self.lock_path.open("r+") as lf:
            fcntl.flock(lf.fileno(), fcntl.LOCK_SH)
            try:
                return self._read_unlocked()
            finally:
                fcntl.flock(lf.fileno(), fcntl.LOCK_UN)

    def disk_counts(self) -> dict[str, int]:
        d = self.read()
        artifacts_count = 0
        for rec in d["audits"].values():
            rp = Path(rec["record_path"])
            if rp.exists():
                artifacts_count += 1
        return {
            "jobs_count": len(d["jobs"]),
            "effects_count": len(d["audit_effects"]),
            "artifacts_count": artifacts_count,
            "receipts_count": len(d["receipts"]),
            "business_keys_count": len(d["business_keys"]),
            "idem_keys_count": len(d["idem_keys"]),
        }


class Schema13SystemAuditFlow:
    """Isolated 0-credit Schema 1.3 wrapper for `glow_report_system_audit`."""

    def __init__(self, root: str | Path) -> None:
        self.root = Path(root)
        self.store = _Store(self.root)
        self.counters = {
            "network_calls": 0,
            "provider_calls": 0,
            "charges": 0,
            "credits_used": 0,
            "executions": 0,
        }

    def _business_identity(self, subject: str, report: dict[str, Any]) -> str:
        ident = {
            "tool": TOOL_NAME,
            "subject": subject,
            "submission_id": report["submission_id"],
            "scope": report["scope"],
            "mission_binding": report.get("mission_binding"),
            "component": report["target"]["component"],
            "source_commit": report["target"]["source_commit"],
        }
        return _sha256_text(_canonical_json(ident))

    def _snapshot_hash(self, report: dict[str, Any]) -> str:
        snap = {
            "tool": TOOL_NAME,
            "scope": report["scope"],
            "mission_binding": report.get("mission_binding"),
            "target": report["target"],
            "method": report["method"],
            "coverage": report["coverage"],
            "limitations": report["limitations"],
            "findings": report["findings"],
        }
        return _sha256_text(_canonical_json(snap))

    def _payload_hash(self, subject: str, report: dict[str, Any], effectful: dict[str, Any]) -> str:
        return _sha256_text(_canonical_json({
            "schema_version": SCHEMA_VERSION,
            "tool": TOOL_NAME,
            "subject": subject,
            "report": report,
            "connector_effectful": effectful,
        }))

    def _paths(self, job_id: str) -> tuple[Path, Path]:
        job_dir = self.root / "audits" / job_id
        return job_dir / "system_audit.json", job_dir / "audit_complete.json"

    def approve(
        self,
        *,
        subject: str,
        report: dict[str, Any],
        connector_effectful: dict[str, Any],
    ) -> dict[str, Any]:
        subject = _check_non_empty_text(subject, "subject", 200)
        validated_report = validate_system_audit_report(report)
        effectful = validate_connector_effectful(connector_effectful)
        snapshot_hash = self._snapshot_hash(validated_report)
        payload_hash = self._payload_hash(subject, validated_report, effectful)
        plan_hash = _sha256_text(_canonical_json({
            "schema_version": SCHEMA_VERSION,
            "tool": TOOL_NAME,
            "subject": subject,
            "snapshot_hash": snapshot_hash,
            "payload_hash": payload_hash,
            "connector_effectful": effectful,
        }))
        approval_id = f"appr-{plan_hash[:12]}"
        approval = {
            "approval_id": approval_id,
            "schema_version": SCHEMA_VERSION,
            "tool": TOOL_NAME,
            "subject": subject,
            "plan_hash": plan_hash,
            "snapshot_hash": snapshot_hash,
            "payload_hash": payload_hash,
            "connector_effectful": effectful,
            "created_at": time.time(),
        }
        with self.store.locked() as d:
            d["approvals"][plan_hash] = approval
        return copy.deepcopy(approval)

    def submit(
        self,
        *,
        subject: str,
        idempotency_key: str,
        plan_hash: str,
        report: dict[str, Any],
        connector_effectful: dict[str, Any],
        connector_metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        subject = _check_non_empty_text(subject, "subject", 200)
        idempotency_key = _check_non_empty_text(idempotency_key, "idempotency_key", 200)
        plan_hash = _check_non_empty_text(plan_hash, "plan_hash", 64)
        validated_report = validate_system_audit_report(report)
        effectful = validate_connector_effectful(connector_effectful)
        metadata = validate_connector_metadata(connector_metadata)

        snapshot_hash = self._snapshot_hash(validated_report)
        payload_hash = self._payload_hash(subject, validated_report, effectful)
        bkey = self._business_identity(subject, validated_report)

        with self.store.locked() as d:
            if idempotency_key in d["idem_keys"]:
                existing_job_id = d["idem_keys"][idempotency_key]
                job = d["jobs"][existing_job_id]
                if job["payload_hash"] != payload_hash or job["plan_hash"] != plan_hash:
                    raise Schema13Error(
                        "IDEMPOTENCY_CONFLICT",
                        f"idempotency_key already bound to different payload or effectful options ({existing_job_id})",
                    )
                return {
                    "job_id": job["job_id"],
                    "idempotency_key": idempotency_key,
                    "snapshot_hash": job["snapshot_hash"],
                    "receipt_ref": job["receipt_ref"],
                    "state": job["state"],
                    "replayed": True,
                }

            if bkey in d["business_keys"]:
                other_job_id = d["business_keys"][bkey]
                raise Schema13Error(
                    "BUSINESS_KEY_CONFLICT",
                    f"business identity already bound to job {other_job_id} with a different idempotency_key",
                )

            approval = d["approvals"].get(plan_hash)
            if not approval:
                raise Schema13Error("APPROVAL_NOT_FOUND", "plan_hash has no valid approval")
            if approval["payload_hash"] != payload_hash or approval["snapshot_hash"] != snapshot_hash:
                raise Schema13Error("APPROVAL_MISMATCH", "approval does not match submitted payload/snapshot")

            job_id = f"job-{_sha256_text(idempotency_key + ':' + payload_hash)[:12]}"
            audit_id = f"SA-{_sha256_text('audit:' + job_id + ':' + snapshot_hash)[:32]}"
            d["idem_keys"][idempotency_key] = job_id
            d["business_keys"][bkey] = job_id
            d["jobs"][job_id] = {
                "schema_version": SCHEMA_VERSION,
                "tool": TOOL_NAME,
                "job_id": job_id,
                "audit_id": audit_id,
                "subject": subject,
                "idempotency_key": idempotency_key,
                "business_key": bkey,
                "plan_hash": plan_hash,
                "snapshot_hash": snapshot_hash,
                "payload_hash": payload_hash,
                "connector_effectful": effectful,
                "connector_metadata": metadata,
                "report": validated_report,
                "state": "submitted",
                "receipt_ref": None,
                "effect_id": None,
                "created_at": time.time(),
            }
            return {
                "job_id": job_id,
                "idempotency_key": idempotency_key,
                "snapshot_hash": snapshot_hash,
                "receipt_ref": None,
                "state": "submitted",
                "replayed": False,
            }

    def _assess_recovery_evidence(self, d: dict[str, Any], job: dict[str, Any]) -> tuple[str, dict[str, Any] | None]:
        job_id = job["job_id"]
        record_path, marker_path = self._paths(job_id)
        if not record_path.exists() and not marker_path.exists() and job.get("effect_id") is None:
            return "fresh", None

        if not record_path.exists() or not marker_path.exists():
            return "reconciliation_required", None

        try:
            marker = json.loads(marker_path.read_text(encoding="utf-8"))
        except Exception:
            return "reconciliation_required", None

        if not isinstance(marker, dict):
            return "reconciliation_required", None

        required_str_fields = (
            "schema_version", "job_id", "audit_id", "plan_hash",
            "snapshot_hash", "payload_hash", "effect_id",
            "record_path", "record_sha256",
        )
        for field in required_str_fields:
            if not isinstance(marker.get(field), str) or not marker[field]:
                return "reconciliation_required", None

        if marker["schema_version"] != SCHEMA_VERSION:
            return "reconciliation_required", None
        if marker["job_id"] != job["job_id"]:
            return "reconciliation_required", None
        if marker["audit_id"] != job["audit_id"]:
            return "reconciliation_required", None
        if marker["plan_hash"] != job["plan_hash"]:
            return "reconciliation_required", None
        if marker["snapshot_hash"] != job["snapshot_hash"]:
            return "reconciliation_required", None
        if marker["payload_hash"] != job["payload_hash"]:
            return "reconciliation_required", None
        if marker["record_path"] != str(record_path):
            return "reconciliation_required", None

        eff = d["audit_effects"].get(marker["effect_id"])
        if not eff or eff.get("job_id") != job["job_id"]:
            return "reconciliation_required", None
        if job.get("effect_id") is not None and job["effect_id"] != marker["effect_id"]:
            return "reconciliation_required", None

        actual_sha = _sha256_file(record_path)
        if actual_sha != marker["record_sha256"]:
            return "reconciliation_required", None

        return "valid_marker", marker

    def _issue_receipt_locked(self, d: dict[str, Any], job: dict[str, Any], marker: dict[str, Any]) -> dict[str, Any]:
        receipt_body = {
            "schema_version": SCHEMA_VERSION,
            "tool": TOOL_NAME,
            "job_id": job["job_id"],
            "audit_id": job["audit_id"],
            "subject": job["subject"],
            "idempotency_key": job["idempotency_key"],
            "plan_hash": job["plan_hash"],
            "snapshot_hash": job["snapshot_hash"],
            "payload_hash": job["payload_hash"],
            "effect_id": marker["effect_id"],
            "record_path": marker["record_path"],
            "record_sha256": marker["record_sha256"],
            "finding_verification": FINDING_VERIFICATION,
            "cost": 0,
            "charges": 0,
            "credits_used": 0,
            "network_isolation": _network_isolation_claim(),
        }
        receipt_hash = _sha256_text(_canonical_json(receipt_body))
        receipt = {
            **receipt_body,
            "receipt_hash": receipt_hash,
            "receipt_ref": receipt_hash,
            "issued_at": time.time(),
        }
        d["receipts"][receipt_hash] = receipt
        d["audits"][job["audit_id"]] = {
            "audit_id": job["audit_id"],
            "subject": job["subject"],
            "job_id": job["job_id"],
            "record_path": marker["record_path"],
            "record_sha256": marker["record_sha256"],
            "receipt_ref": receipt_hash,
            "finding_verification": FINDING_VERIFICATION,
        }
        job["state"] = "delivered"
        job["effect_id"] = marker["effect_id"]
        job["receipt_ref"] = receipt_hash
        return copy.deepcopy(receipt)

    def _recover_or_execute(self, job_id: str) -> dict[str, Any]:
        with self.store.job_exec_lock(job_id):
            d = self.store.read()
            job = d["jobs"].get(job_id)
            if not job:
                raise Schema13Error("JOB_NOT_FOUND", f"unknown job_id: {job_id}")

            if job["state"] == "delivered" and job.get("receipt_ref"):
                existing = d["receipts"].get(job["receipt_ref"])
                if existing and existing.get("receipt_hash") == job["receipt_ref"]:
                    return copy.deepcopy(existing)
                raise Schema13Error("RECONCILIATION_REQUIRED", "delivered job missing durable receipt")

            status, marker = self._assess_recovery_evidence(d, job)
            if status == "reconciliation_required":
                with self.store.locked() as wd:
                    wd["jobs"][job_id]["state"] = "reconciliation_required"
                raise Schema13Error("RECONCILIATION_REQUIRED", f"incomplete/corrupt/mismatched evidence for {job_id}")

            if status == "valid_marker" and marker is not None:
                with self.store.locked() as wd:
                    wjob = wd["jobs"][job_id]
                    if wjob["state"] == "delivered" and wjob.get("receipt_ref"):
                        return copy.deepcopy(wd["receipts"][wjob["receipt_ref"]])
                    return self._issue_receipt_locked(wd, wjob, marker)

            # Fresh execution (0-credit local write only)
            effect_id = f"eff-{_sha256_text(job_id + ':' + job['snapshot_hash'])[:12]}"
            record_path, marker_path = self._paths(job_id)
            with self.store.locked() as wd:
                wjob = wd["jobs"][job_id]
                wjob["effect_id"] = effect_id
                wd["audit_effects"][effect_id] = {
                    "effect_id": effect_id,
                    "job_id": job_id,
                    "audit_id": wjob["audit_id"],
                    "tool": TOOL_NAME,
                    "created_at": time.time(),
                }

            self.counters["executions"] += 1
            persisted_record = {
                "schema_version": SCHEMA_VERSION,
                "tool": TOOL_NAME,
                "job_id": job_id,
                "audit_id": job["audit_id"],
                "subject": job["subject"],
                "snapshot_hash": job["snapshot_hash"],
                "finding_verification": FINDING_VERIFICATION,
                "report": job["report"],
            }
            _atomic_write_json(record_path, persisted_record)
            record_sha256 = _sha256_file(record_path)

            marker_obj = {
                "schema_version": SCHEMA_VERSION,
                "job_id": job_id,
                "audit_id": job["audit_id"],
                "plan_hash": job["plan_hash"],
                "snapshot_hash": job["snapshot_hash"],
                "payload_hash": job["payload_hash"],
                "effect_id": effect_id,
                "record_path": str(record_path),
                "record_sha256": record_sha256,
            }
            _atomic_write_json(marker_path, marker_obj)

            with self.store.locked() as wd:
                wjob = wd["jobs"][job_id]
                return self._issue_receipt_locked(wd, wjob, marker_obj)

    def execute(self, job_id: str) -> dict[str, Any]:
        return self._recover_or_execute(job_id)

    def resume(self, job_id: str) -> dict[str, Any]:
        return self._recover_or_execute(job_id)

    def get_system_audit(self, *, subject: str, audit_id: str) -> dict[str, Any]:
        if not isinstance(audit_id, str) or not AUDIT_ID_RE.match(audit_id):
            raise Schema13Error("INVALID_AUDIT_ID", "audit_id must match ^SA-[0-9a-f]{32}$")
        d = self.store.read()
        entry = d["audits"].get(audit_id)
        if not entry or entry.get("subject") != subject:
            raise Schema13Error("AUDIT_NOT_FOUND", "audit not found for subject")
        record = json.loads(Path(entry["record_path"]).read_text(encoding="utf-8"))
        return {
            "audit_id": entry["audit_id"],
            "receipt_ref": entry["receipt_ref"],
            "record_sha256": entry["record_sha256"],
            "finding_verification": entry["finding_verification"],
            "record": record,
        }
