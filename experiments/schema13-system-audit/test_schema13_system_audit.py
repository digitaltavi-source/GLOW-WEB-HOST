"""Automated tests for Schema 1.3 pilot wrapper on `/mcp-v2` `glow_report_system_audit`."""

from __future__ import annotations

import copy
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path

from schema13_system_audit import (
    SCHEMA_VERSION,
    Schema13Error,
    Schema13SystemAuditFlow,
    _atomic_write_json,
    _sha256_file,
)


def sample_report(submission_id: str = "11111111-2222-4333-8444-555555555555") -> dict:
    return {
        "submission_id": submission_id,
        "scope": "FACTORY",
        "target": {
            "component": "glow-web-host/mcp-v2/glow_report_system_audit",
            "source_commit": "7df569a3421717895382426f86a0ed38a37bfae8",
            "runtime_version": "0.2.0-candidate",
        },
        "method": "Isolated 0-credit Schema 1.3 pilot verification (no live backend calls).",
        "coverage": ["idempotency", "budget_cap_int_zero", "reconciliation", "honest_receipt"],
        "limitations": ["No live OAuth backend invoked", "No network isolation probe executed"],
        "findings": [
            {
                "finding_id": "PILOT-001",
                "title": "Unbounded random request_id in upstream createSystemAuditExecutor",
                "area": "PERSISTENCE",
                "severity": "MEDIUM",
                "confidence": "OBSERVED",
                "expected_behavior": "Retrying identical report with same idempotency_key returns durable receipt.",
                "observed_behavior": "Upstream src/system-audit.ts assigns randomUUID() on every call.",
                "reproduction_steps": ["Inspect src/system-audit.ts line 45."],
                "evidence": [
                    {
                        "kind": "SOURCE",
                        "location": "src/system-audit.ts:45",
                        "observed": "request_id:randomUUID() used per invocation.",
                    }
                ],
                "root_cause_hypothesis": "Idempotency key not bound before upstream dispatch.",
                "recommended_repairs": ["Bind Schema 1.3 idempotency_key and durable receipt."],
                "retest_criteria": ["Replay returns same receipt_ref with 1 effect on disk."],
            }
        ],
    }


def base_effectful(**overrides) -> dict:
    opts = {
        "budget_cap": 0,
        "budget_cap_reason": "zero-credit-pilot",
        "custody": "LOCAL_ISOLATED_SANDBOX",
    }
    opts.update(overrides)
    return opts


class TestSchema13SystemAudit(unittest.TestCase):
    def setUp(self) -> None:
        self.parent = Path(tempfile.mkdtemp(prefix="glow-mcp-v2-s13-"))
        self.root = self.parent / "runtime"
        self.flow = Schema13SystemAuditFlow(self.root)
        self.subject = "operator-pilot-subject"

    def tearDown(self) -> None:
        shutil.rmtree(self.parent, ignore_errors=True)

    def _run_happy(self, idem: str = "idem-happy-001", report=None, eff=None, meta=None):
        rep = sample_report() if report is None else report
        ef = base_effectful() if eff is None else eff
        appr = self.flow.approve(subject=self.subject, report=rep, connector_effectful=ef)
        sub = self.flow.submit(
            subject=self.subject,
            idempotency_key=idem,
            plan_hash=appr["plan_hash"],
            report=rep,
            connector_effectful=ef,
            connector_metadata=meta,
        )
        rcpt = self.flow.execute(sub["job_id"])
        return appr, sub, rcpt

    def test_01_happy_path_zero_credit(self) -> None:
        _, sub, rcpt = self._run_happy()
        self.assertEqual(rcpt["schema_version"], SCHEMA_VERSION)
        self.assertEqual(rcpt["cost"], 0)
        self.assertEqual(rcpt["charges"], 0)
        self.assertEqual(rcpt["credits_used"], 0)
        self.assertEqual(rcpt["finding_verification"], "REPORTER_SUPPLIED")
        self.assertEqual(
            rcpt["network_isolation"],
            {"status": "unmeasured", "verified": False, "measured_in_this_run": False},
        )
        self.assertEqual(rcpt["receipt_ref"], rcpt["receipt_hash"])
        self.assertEqual(self.flow.counters["network_calls"], 0)
        self.assertEqual(self.flow.counters["provider_calls"], 0)
        self.assertEqual(self.flow.counters["executions"], 1)

        got = self.flow.get_system_audit(subject=self.subject, audit_id=rcpt["audit_id"])
        self.assertEqual(got["receipt_ref"], rcpt["receipt_ref"])
        self.assertEqual(got["record_sha256"], rcpt["record_sha256"])

        counts = self.flow.store.disk_counts()
        self.assertEqual(
            counts,
            {
                "jobs_count": 1,
                "effects_count": 1,
                "artifacts_count": 1,
                "receipts_count": 1,
                "business_keys_count": 1,
                "idem_keys_count": 1,
            },
        )
        self.assertIsNotNone(sub["job_id"])

    def test_02_duplicate_same_key_replay(self) -> None:
        rep = sample_report()
        ef = base_effectful()
        appr, sub1, rcpt1 = self._run_happy(report=rep, eff=ef)
        sub2 = self.flow.submit(
            subject=self.subject,
            idempotency_key="idem-happy-001",
            plan_hash=appr["plan_hash"],
            report=rep,
            connector_effectful=ef,
        )
        self.assertTrue(sub2["replayed"])
        self.assertEqual(sub2["job_id"], sub1["job_id"])
        rcpt2 = self.flow.execute(sub2["job_id"])
        self.assertEqual(rcpt2["receipt_ref"], rcpt1["receipt_ref"])
        self.assertEqual(self.flow.counters["executions"], 1)
        self.assertEqual(self.flow.store.disk_counts()["receipts_count"], 1)

    def test_03_same_key_different_payload_conflict(self) -> None:
        rep1 = sample_report()
        ef = base_effectful()
        appr1, _, _ = self._run_happy(report=rep1, eff=ef)
        rep2 = copy.deepcopy(rep1)
        rep2["method"] = "Modified method payload"
        with self.assertRaises(Schema13Error) as ctx:
            self.flow.submit(
                subject=self.subject,
                idempotency_key="idem-happy-001",
                plan_hash=appr1["plan_hash"],
                report=rep2,
                connector_effectful=ef,
            )
        self.assertEqual(ctx.exception.code, "IDEMPOTENCY_CONFLICT")

    def test_04_same_key_different_effectful_option_conflict(self) -> None:
        rep = sample_report()
        appr, _, _ = self._run_happy(report=rep, eff=base_effectful())
        for changed in (
            base_effectful(custody="REMOTE_ESCROW"),
            base_effectful(budget_cap_reason="different-approved-reason"),
        ):
            with self.assertRaises(Schema13Error) as ctx:
                self.flow.submit(
                    subject=self.subject,
                    idempotency_key="idem-happy-001",
                    plan_hash=appr["plan_hash"],
                    report=rep,
                    connector_effectful=changed,
                )
            self.assertEqual(ctx.exception.code, "IDEMPOTENCY_CONFLICT")

    def test_05_harmless_metadata_replay(self) -> None:
        rep = sample_report()
        ef = base_effectful()
        appr, _, rcpt1 = self._run_happy(
            report=rep,
            eff=ef,
            meta={"client_note": "first", "trace_id": "t-1"},
        )
        sub2 = self.flow.submit(
            subject=self.subject,
            idempotency_key="idem-happy-001",
            plan_hash=appr["plan_hash"],
            report=rep,
            connector_effectful=ef,
            connector_metadata={"client_note": "second", "trace_id": "t-2", "label": "retry", "debug_tag": "dbg"},
        )
        self.assertTrue(sub2["replayed"])
        rcpt2 = self.flow.execute(sub2["job_id"])
        self.assertEqual(rcpt2["receipt_ref"], rcpt1["receipt_ref"])

    def test_06_different_key_same_business_identity_conflict(self) -> None:
        rep = sample_report()
        ef = base_effectful()
        appr, _, _ = self._run_happy(idem="idem-a", report=rep, eff=ef)
        with self.assertRaises(Schema13Error) as ctx:
            self.flow.submit(
                subject=self.subject,
                idempotency_key="idem-b",
                plan_hash=appr["plan_hash"],
                report=rep,
                connector_effectful=ef,
            )
        self.assertEqual(ctx.exception.code, "BUSINESS_KEY_CONFLICT")
        self.assertEqual(self.flow.store.disk_counts()["jobs_count"], 1)

    def test_07_invalid_budget_cap_rejected_both_approve_and_submit(self) -> None:
        rep = sample_report()
        valid_appr = self.flow.approve(subject=self.subject, report=rep, connector_effectful=base_effectful())
        bad_caps = [-1, 1, 10, 0.0, True, False, "0", None]
        for bad in bad_caps:
            with self.assertRaises(Schema13Error) as ctx_a:
                self.flow.approve(subject=self.subject, report=rep, connector_effectful=base_effectful(budget_cap=bad))
            self.assertEqual(ctx_a.exception.code, "INVALID_BUDGET_CAP")
            with self.assertRaises(Schema13Error) as ctx_s:
                self.flow.submit(
                    subject=self.subject,
                    idempotency_key=f"idem-bad-{type(bad).__name__}-{bad}",
                    plan_hash=valid_appr["plan_hash"],
                    report=rep,
                    connector_effectful=base_effectful(budget_cap=bad),
                )
            self.assertEqual(ctx_s.exception.code, "INVALID_BUDGET_CAP")
        # 0 jobs created, only 1 valid approval
        d = self.flow.store.read()
        self.assertEqual(len(d["approvals"]), 1)
        self.assertEqual(len(d["jobs"]), 0)

    def test_08_unknown_effectful_option_fail_closed(self) -> None:
        with self.assertRaises(Schema13Error) as ctx:
            self.flow.approve(
                subject=self.subject,
                report=sample_report(),
                connector_effectful={**base_effectful(), "secret_override": True},
            )
        self.assertEqual(ctx.exception.code, "UNKNOWN_CONNECTOR_OPTION")

    def test_09_lost_response_post_durable_receipt_recovery(self) -> None:
        _, sub, rcpt1 = self._run_happy()
        raw_store = json.loads((self.root / "store.json").read_text(encoding="utf-8"))
        job_on_disk = raw_store["jobs"][sub["job_id"]]
        self.assertEqual(job_on_disk["state"], "delivered")
        self.assertIsNotNone(job_on_disk["receipt_ref"])
        self.assertEqual(job_on_disk["receipt_ref"], rcpt1["receipt_hash"])
        self.assertIn(job_on_disk["receipt_ref"], raw_store["receipts"])

        before_sha = _sha256_file(Path(rcpt1["record_path"]))
        # Simulate dropped client handle and fresh reopen
        fresh_flow = Schema13SystemAuditFlow(self.root)
        recovered = fresh_flow.resume(sub["job_id"])
        after_sha = _sha256_file(Path(rcpt1["record_path"]))

        self.assertEqual(recovered["receipt_ref"], rcpt1["receipt_ref"])
        self.assertEqual(before_sha, after_sha)
        self.assertEqual(fresh_flow.counters["executions"], 0)
        self.assertEqual(
            fresh_flow.store.disk_counts(),
            {
                "jobs_count": 1,
                "effects_count": 1,
                "artifacts_count": 1,
                "receipts_count": 1,
                "business_keys_count": 1,
                "idem_keys_count": 1,
            },
        )

    def test_10_disk_reconciliation_valid_marker_delivers_once(self) -> None:
        rep = sample_report()
        ef = base_effectful()
        appr = self.flow.approve(subject=self.subject, report=rep, connector_effectful=ef)
        sub = self.flow.submit(
            subject=self.subject,
            idempotency_key="idem-rec-valid",
            plan_hash=appr["plan_hash"],
            report=rep,
            connector_effectful=ef,
        )
        job_id = sub["job_id"]
        rcpt1 = self.flow.execute(job_id)
        before_sha = _sha256_file(Path(rcpt1["record_path"]))

        # Roll back store state to simulate crash after marker write, before receipt persisted
        with self.flow.store.locked() as d:
            d["receipts"].clear()
            d["audits"].clear()
            d["jobs"][job_id]["state"] = "submitted"
            d["jobs"][job_id]["receipt_ref"] = None

        reopened = Schema13SystemAuditFlow(self.root)
        rcpt2 = reopened.resume(job_id)
        after_sha = _sha256_file(Path(rcpt1["record_path"]))
        self.assertEqual(rcpt2["receipt_ref"], rcpt1["receipt_ref"])
        self.assertEqual(before_sha, after_sha)
        self.assertEqual(reopened.counters["executions"], 0)
        self.assertEqual(reopened.store.disk_counts()["receipts_count"], 1)

    def test_11_disk_reconciliation_mismatched_marker_holds(self) -> None:
        rep = sample_report()
        ef = base_effectful()
        appr = self.flow.approve(subject=self.subject, report=rep, connector_effectful=ef)
        sub = self.flow.submit(
            subject=self.subject,
            idempotency_key="idem-rec-bad",
            plan_hash=appr["plan_hash"],
            report=rep,
            connector_effectful=ef,
        )
        job_id = sub["job_id"]
        rcpt1 = self.flow.execute(job_id)
        rec_path = Path(rcpt1["record_path"])
        marker_path = rec_path.parent / "audit_complete.json"
        before_rec_sha = _sha256_file(rec_path)

        # Roll back receipt and tamper marker job_id
        with self.flow.store.locked() as d:
            d["receipts"].clear()
            d["audits"].clear()
            d["jobs"][job_id]["state"] = "submitted"
            d["jobs"][job_id]["receipt_ref"] = None
        marker = json.loads(marker_path.read_text(encoding="utf-8"))
        marker["job_id"] = "job-tampered0000"
        _atomic_write_json(marker_path, marker)

        with self.assertRaises(Schema13Error) as ctx:
            self.flow.resume(job_id)
        self.assertEqual(ctx.exception.code, "RECONCILIATION_REQUIRED")
        self.assertEqual(_sha256_file(rec_path), before_rec_sha)
        self.assertEqual(self.flow.store.disk_counts()["receipts_count"], 0)

    def test_12_scoped_write_verification(self) -> None:
        before_parent = sorted(p.name for p in self.parent.iterdir())
        _, sub, rcpt = self._run_happy()
        after_parent = sorted(p.name for p in self.parent.iterdir())
        self.assertEqual(before_parent, ["runtime"])
        self.assertEqual(after_parent, ["runtime"])

        rel_files = sorted(
            str(p.relative_to(self.root))
            for p in self.root.rglob("*")
            if p.is_file()
        )
        expected = sorted([
            f".exec_locks/{sub['job_id']}.lock",
            f"audits/{sub['job_id']}/audit_complete.json",
            f"audits/{sub['job_id']}/system_audit.json",
            "store.json",
            "store.json.lock",
        ])
        self.assertEqual(rel_files, expected)
        self.assertTrue(os.path.exists(rcpt["record_path"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
