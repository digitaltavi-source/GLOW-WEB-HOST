"""Isolated sandbox implementation of the 4 Hậu Kỳ safety locks (commit d062cfc7).

NEVER writes to live production Hostinger, live g1-data, or customer project
proj-5c839a280506. All state and rendered artifacts live in the caller-supplied
sandbox temp directory.
"""
from __future__ import annotations

import base64
import hashlib
import json
import math
import os
import secrets
import time
from typing import Any, Callable, Dict, Optional, Set, Tuple

ALLOWED_PROJECTS: Set[str] = {"proj-d8701b44ad06"}
KNOWN_SCOPES: Set[str] = {"propose", "read", "approve", "factory"}


class LockError(RuntimeError):
    def __init__(self, code: str, message: str, http_status: int = 403):
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message
        self.http_status = http_status


def _sha256_str(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def _sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _command_hash(project_id: str, command: Dict[str, Any]) -> str:
    canon = json.dumps({"project_id": project_id, "command": command}, sort_keys=True, separators=(",", ":"))
    return _sha256_str(canon)


class FourLockSandboxGateway:
    """Enforces all 4 locks across submit -> approve -> render -> QC -> complete -> status."""

    def __init__(
        self,
        tokens: Dict[str, Set[str]],
        render_fn: Callable[[str, str], Dict[str, Any]],
        allowed_projects: Optional[Set[str]] = None,
        approval_ttl_sec: int = 600,
    ):
        for tok, scopes in tokens.items():
            if not isinstance(tok, str) or not tok or not scopes or not (scopes <= KNOWN_SCOPES):
                raise LockError("BAD_TOKEN_CONFIG", "Invalid token/scope config.", 500)
        if not any("approve" in sc for sc in tokens.values()):
            raise LockError("MISSING_APPROVE_PRINCIPAL", "Separate approve principal required.", 500)
        self.tokens = tokens
        self.render_fn = render_fn
        self.allowed_projects = set(allowed_projects if allowed_projects is not None else ALLOWED_PROJECTS)
        self.approval_ttl_sec = approval_ttl_sec
        self.approvals: Dict[str, Dict[str, Any]] = {}
        self.jobs: Dict[str, Dict[str, Any]] = {}
        self.by_idem: Dict[str, str] = {}
        self.seq = 0
        self.render_count = 0

    def _require_scope(self, token: str, scope: str) -> str:
        scopes = self.tokens.get(token) if isinstance(token, str) else None
        if not scopes or scope not in scopes:
            raise LockError("FORBIDDEN_SCOPE", f"Token lacks required scope '{scope}'.", 403)
        return _sha256_str(token)

    def _assert_project_allowed(self, project_id: str) -> None:
        if project_id not in self.allowed_projects:
            raise LockError("PROJECT_NOT_ALLOWLISTED", f"Project '{project_id}' is not allowlisted.", 403)

    def _assert_zero_credit(self, credit: Any) -> None:
        if type(credit) is not int or credit != 0:
            raise LockError("CREDIT_NOT_ALLOWED", "Only credit === 0 is permitted.", 403)

    def propose(self, token: str, project_id: str, command: Dict[str, Any], revision: int) -> Dict[str, Any]:
        proposer_hash = self._require_scope(token, "propose")
        self._assert_project_allowed(project_id)
        return {
            "project_id": project_id,
            "revision": revision,
            "command_hash": _command_hash(project_id, command),
            "proposer_hash": proposer_hash,
            "credit": 0,
        }

    def approve(
        self,
        token: str,
        project_id: str,
        command: Dict[str, Any],
        revision: int,
        proposer_hash: str,
        now: Optional[float] = None,
    ) -> Dict[str, Any]:
        approver_hash = self._require_scope(token, "approve")
        self._assert_project_allowed(project_id)
        if approver_hash == proposer_hash:
            raise LockError("SEPARATION_OF_DUTIES", "Approver must be distinct from proposer.", 403)
        ts = time.time() if now is None else now
        raw_tok = secrets.token_urlsafe(24)
        tok_hash = _sha256_str(raw_tok)
        ch = _command_hash(project_id, command)
        self.approvals[tok_hash] = {
            "project_id": project_id,
            "command_hash": ch,
            "revision": revision,
            "expires": ts + self.approval_ttl_sec,
            "approver_hash": approver_hash,
            "proposer_hash": proposer_hash,
        }
        return {"approval_token": raw_tok, "command_hash": ch, "revision": revision, "credit": 0}

    def _validate_qc_gate(self, result: Dict[str, Any]) -> None:
        if result.get("mode") != "HAU_KY_MCP":
            raise LockError("BAD_RESULT_MODE", "Invalid result mode.", 400)
        self._assert_zero_credit(result.get("credit"))
        qc = result.get("qc")
        if not isinstance(qc, dict):
            raise LockError("QC_MISSING", "Missing video QC payload.", 422)
        if qc.get("pass") is not True:
            raise LockError("QC_GATE_FAILED", "Video QC did not pass.", 422)
        if qc.get("same_plan_hash") is not True:
            raise LockError("QC_PLAN_HASH_MISMATCH", "Preview/export plan_hash mismatch.", 422)
        if qc.get("frame_diff") != 0 or type(qc.get("frame_diff")) is not int:
            raise LockError("QC_FRAME_DIFF_NONZERO", "Non-zero frame_diff rejected.", 422)
        ssim = qc.get("ssim")
        if not isinstance(ssim, (int, float)) or isinstance(ssim, bool) or not math.isfinite(ssim) or not (0.90 <= float(ssim) <= 1.0):
            raise LockError("QC_SSIM_INVALID", "Invalid SSIM score.", 422)
        arts = result.get("artifacts")
        if not isinstance(arts, dict):
            raise LockError("QC_ARTIFACTS_MISSING", "Missing artifact metadata.", 422)
        for key in ("preview_sha256", "export_sha256"):
            val = arts.get(key)
            if not isinstance(val, str) or len(val) != 64 or any(c not in "0123456789abcdef" for c in val):
                raise LockError("QC_ARTIFACT_SHA_INVALID", f"Invalid {key}.", 422)

    def submit_and_render(
        self,
        factory_token: str,
        project_id: str,
        command: Dict[str, Any],
        current_revision: int,
        approval_token: str,
        idempotency_key: str,
        credit_ceiling: int = 0,
        now: Optional[float] = None,
    ) -> Tuple[Dict[str, Any], bool]:
        executor_hash = self._require_scope(factory_token, "factory")
        self._assert_zero_credit(credit_ceiling)
        self._assert_project_allowed(project_id)
        if not isinstance(idempotency_key, str) or not (8 <= len(idempotency_key) <= 128):
            raise LockError("BAD_IDEMPOTENCY_KEY", "Invalid idempotency_key.", 400)

        ch = _command_hash(project_id, command)
        ap_hash = _sha256_str(approval_token or "")

        # Lock #7: idempotency replay check BEFORE consuming approval or rendering.
        if idempotency_key in self.by_idem:
            job_id = self.by_idem[idempotency_key]
            existing = self.jobs[job_id]
            if existing["_approval_hash"] != ap_hash:
                raise LockError("APPROVAL_INVALID", "Replay must present original approval_token.", 403)
            if existing["command_hash"] != ch or existing["project_id"] != project_id:
                raise LockError("IDEMPOTENCY_CONFLICT", "idempotency_key reused for different command/project.", 409)
            return {k: v for k, v in existing.items() if not k.startswith("_")}, True

        # Lock #6: validate separate approval principal, binding, TTL, single-use.
        ap = self.approvals.get(ap_hash)
        ts = time.time() if now is None else now
        if not ap or ap["expires"] < ts:
            raise LockError("APPROVAL_INVALID", "Approval token missing, expired, or already used.", 403)
        if ap["approver_hash"] == executor_hash or ap["proposer_hash"] == executor_hash:
            raise LockError("SEPARATION_OF_DUTIES", "Executor must differ from approver and proposer.", 403)
        if ap["project_id"] != project_id or ap["command_hash"] != ch or ap["revision"] != current_revision:
            raise LockError("APPROVAL_MISMATCH", "Approval binding mismatch.", 403)

        # Consume single-use token BEFORE executing render.
        self.approvals.pop(ap_hash)

        self.seq += 1
        job_id = "JOB-" + _sha256_str(f"{project_id}:{idempotency_key}:{ch}")[:16]
        self.render_count += 1
        render_out = self.render_fn(project_id, job_id)
        self._validate_qc_gate(render_out)

        receipt = {
            "job_id": job_id,
            "project_id": project_id,
            "command_hash": ch,
            "revision": current_revision,
            "credit": 0,
            "qc": render_out["qc"],
            "artifacts": render_out["artifacts"],
            "finished_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        }
        receipt_bytes = json.dumps(receipt, sort_keys=True, indent=1).encode("utf-8")
        record = {
            "ok": True,
            "job_id": job_id,
            "project_id": project_id,
            "command_hash": ch,
            "status": "COMPLETED",
            "receipt_seq": self.seq,
            "credit": 0,
            "result": {
                "mode": "HAU_KY_MCP",
                "credit": 0,
                "qc": render_out["qc"],
                "artifacts": render_out["artifacts"],
                "file": {
                    "name": f"hau-ky-receipt-{job_id}.json",
                    "bytes": len(receipt_bytes),
                    "sha256": hashlib.sha256(receipt_bytes).hexdigest(),
                    "content_b64": base64.b64encode(receipt_bytes).decode("ascii"),
                },
            },
            "_approval_hash": ap_hash,
        }
        self.jobs[job_id] = record
        self.by_idem[idempotency_key] = job_id
        return {k: v for k, v in record.items() if not k.startswith("_")}, False

    def complete_raw(self, job_id: str, result: Dict[str, Any]) -> Dict[str, Any]:
        """Direct /complete gate test helper (verifies QC before setting COMPLETED)."""
        self._validate_qc_gate(result)
        return {"ok": True, "job_id": job_id, "status": "COMPLETED", "credit": 0}

    def status(self, job_id: str) -> Dict[str, Any]:
        if job_id not in self.jobs:
            raise LockError("JOB_NOT_FOUND", "Unknown job_id.", 404)
        rec = self.jobs[job_id]
        return {k: v for k, v in rec.items() if not k.startswith("_")}
