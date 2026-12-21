"""Self-test suite for the 4 Hậu Kỳ safety locks in isolated sandbox scope."""
from __future__ import annotations

import base64
import hashlib
import json
import os
import secrets
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hau_ky_4locks_sandbox import FourLockSandboxGateway, LockError

HAU_KY_APP = "/home/vernon/glow-hau-ky-fix4-20261218/work/app"
SAMPLE_MP4 = "/home/vernon/glow-hau-ky-fix4-20261218/work/samples/sample-talk.mp4"
sys.path.insert(0, HAU_KY_APP)
from project_core import ProjectStore
from render_engine import render_preview_export


def _make_tokens():
    # Ephemeral runtime-only tokens; NEVER printed or persisted.
    return {
        "propose": secrets.token_urlsafe(32),
        "read": secrets.token_urlsafe(32),
        "approve": secrets.token_urlsafe(32),
        "factory": secrets.token_urlsafe(32),
    }


def _sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


class TestFourSafetyLocks(unittest.TestCase):
    def setUp(self):
        self.t = _make_tokens()
        self.token_map = {
            self.t["propose"]: {"propose"},
            self.t["read"]: {"read"},
            self.t["approve"]: {"approve"},
            self.t["factory"]: {"factory"},
        }
        self.tmpdir = tempfile.mkdtemp(prefix="hk-4locks-")
        self.cmd = {"type": "video.render_preview_export", "params": {"credit": 0}, "base_revision": 1}

    def tearDown(self):
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def _stub_render(self, project_id: str, job_id: str):
        return {
            "mode": "HAU_KY_MCP",
            "credit": 0,
            "qc": {"pass": True, "same_plan_hash": True, "frame_diff": 0, "ssim": 0.9992},
            "artifacts": {"preview_sha256": "a" * 64, "export_sha256": "b" * 64},
        }

    def _gw(self, render_fn=None):
        return FourLockSandboxGateway(self.token_map, render_fn or self._stub_render)

    def test_01_allowlist_blocks_customer_and_unlisted(self):
        gw = self._gw()
        for bad_pid in ("proj-5c839a280506", "proj-unlisted-999"):
            with self.assertRaises(LockError) as ctx:
                gw.propose(self.t["propose"], bad_pid, self.cmd, 1)
            self.assertEqual(ctx.exception.code, "PROJECT_NOT_ALLOWLISTED")
            with self.assertRaises(LockError) as ctx2:
                gw.submit_and_render(self.t["factory"], bad_pid, self.cmd, 1, "tok-x", "idem-key-0001", credit_ceiling=0)
            self.assertEqual(ctx2.exception.code, "PROJECT_NOT_ALLOWLISTED")
        self.assertEqual(gw.render_count, 0)

    def test_02_nonzero_credit_blocked(self):
        gw = self._gw()
        for bad_credit in (1, -1, 0.0, True, "0"):
            with self.assertRaises(LockError) as ctx:
                gw.submit_and_render(self.t["factory"], "proj-d8701b44ad06", self.cmd, 1, "tok-x", "idem-key-0002", credit_ceiling=bad_credit)
            self.assertEqual(ctx.exception.code, "CREDIT_NOT_ALLOWED")
        self.assertEqual(gw.render_count, 0)

    def test_03_qc_gate_blocks_missing_or_failed_qc(self):
        gw = self._gw()
        bad_payloads = [
            {"mode": "HAU_KY_MCP", "credit": 0},  # missing qc
            {"mode": "HAU_KY_MCP", "credit": 0, "qc": {"pass": False, "same_plan_hash": True, "frame_diff": 0, "ssim": 0.99}, "artifacts": {"preview_sha256": "a" * 64, "export_sha256": "b" * 64}},
            {"mode": "HAU_KY_MCP", "credit": 0, "qc": {"pass": True, "same_plan_hash": False, "frame_diff": 0, "ssim": 0.99}, "artifacts": {"preview_sha256": "a" * 64, "export_sha256": "b" * 64}},
            {"mode": "HAU_KY_MCP", "credit": 0, "qc": {"pass": True, "same_plan_hash": True, "frame_diff": 1, "ssim": 0.99}, "artifacts": {"preview_sha256": "a" * 64, "export_sha256": "b" * 64}},
            {"mode": "HAU_KY_MCP", "credit": 0, "qc": {"pass": True, "same_plan_hash": True, "frame_diff": 0, "ssim": None}, "artifacts": {"preview_sha256": "a" * 64, "export_sha256": "b" * 64}},
            {"mode": "HAU_KY_MCP", "credit": 0, "qc": {"pass": True, "same_plan_hash": True, "frame_diff": 0, "ssim": 0.99}, "artifacts": {"preview_sha256": "bad", "export_sha256": "b" * 64}},
        ]
        for pl in bad_payloads:
            with self.assertRaises(LockError) as ctx:
                gw.complete_raw("JOB-test-qc", pl)
            self.assertEqual(ctx.exception.http_status, 422)

    def test_04_separation_of_duties_and_approval_bindings(self):
        gw = self._gw()
        prop = gw.propose(self.t["propose"], "proj-d8701b44ad06", self.cmd, 1)
        # Wrong scope cannot approve
        for bad_tok in (self.t["propose"], self.t["read"], self.t["factory"]):
            with self.assertRaises(LockError) as ctx:
                gw.approve(bad_tok, "proj-d8701b44ad06", self.cmd, 1, prop["proposer_hash"])
            self.assertEqual(ctx.exception.code, "FORBIDDEN_SCOPE")
        # Same principal as proposer cannot approve even if given approve scope
        shared = secrets.token_urlsafe(32)
        gw_shared = FourLockSandboxGateway(
            {shared: {"propose", "approve"}, self.t["factory"]: {"factory"}},
            self._stub_render,
        )
        sp = gw_shared.propose(shared, "proj-d8701b44ad06", self.cmd, 1)
        with self.assertRaises(LockError) as ctx:
            gw_shared.approve(shared, "proj-d8701b44ad06", self.cmd, 1, sp["proposer_hash"])
        self.assertEqual(ctx.exception.code, "SEPARATION_OF_DUTIES")
        # Expired TTL
        ap_exp = gw.approve(self.t["approve"], "proj-d8701b44ad06", self.cmd, 1, prop["proposer_hash"], now=1000.0)
        with self.assertRaises(LockError) as ctx:
            gw.submit_and_render(self.t["factory"], "proj-d8701b44ad06", self.cmd, 1, ap_exp["approval_token"], "idem-expired-1", credit_ceiling=0, now=1601.0)
        self.assertEqual(ctx.exception.code, "APPROVAL_INVALID")
        # Wrong revision binding
        ap_rev = gw.approve(self.t["approve"], "proj-d8701b44ad06", self.cmd, 1, prop["proposer_hash"])
        with self.assertRaises(LockError) as ctx:
            gw.submit_and_render(self.t["factory"], "proj-d8701b44ad06", self.cmd, 2, ap_rev["approval_token"], "idem-badrev-1", credit_ceiling=0)
        self.assertEqual(ctx.exception.code, "APPROVAL_MISMATCH")
        self.assertEqual(gw.render_count, 0)

    def test_05_single_real_0credit_render_qc_receipt_and_replay(self):
        store_dir = os.path.join(self.tmpdir, "g1-sandbox-data")
        store = ProjectStore(store_dir)
        proj = store.create("SYNTHETIC-4LOCKS-ISOLATED")
        iso_pid = proj["project_id"]
        media_dir = os.path.join(self.tmpdir, "media")
        os.makedirs(media_dir, exist_ok=True)
        dst_mp4 = os.path.join(media_dir, "sample-talk.mp4")
        shutil.copy2(SAMPLE_MP4, dst_mp4)
        p = store.load(iso_pid)
        media_id = "media-sandbox-01"
        p["source_media_id"] = media_id
        p["media"] = [{
            "media_id": media_id,
            "kind": "video",
            "sha256": _sha256_file(dst_mp4),
            "bytes": os.path.getsize(dst_mp4),
            "duration_ms": 17000,
            "width": 720,
            "height": 1280,
            "fps": None,
            "audio_channels": None,
            "sample_rate": None,
            "storage": {"scope": "local", "locator": dst_mp4},
            "provenance": "sandbox:sample-talk.mp4",
            "rights": "",
        }]
        p["segments"] = [{
            "segment_id": "seg-sandbox-01",
            "track_id": "track-video",
            "media_id": media_id,
            "kind": "video",
            "source_in_ms": 0,
            "source_out_ms": 17000,
            "timeline_start_ms": 0,
            "speed": 1.0,
            "volume_db": 0,
            "fade_in_ms": 0,
            "fade_out_ms": 0,
            "transition_in": None,
            "linked_segment_ids": [],
            "payload": None,
        }]
        p["edl"]["base_media_id"] = media_id
        store.save(p)

        out_dir = os.path.join(self.tmpdir, "render-out")

        def real_render(_pid: str, _job_id: str):
            res = render_preview_export(store.load(iso_pid), {media_id: dst_mp4}, out_dir)
            par = res["parity"]
            return {
                "mode": "HAU_KY_MCP",
                "credit": 0,
                "qc": {
                    "pass": bool(par["pass"]),
                    "same_plan_hash": bool(par["same_plan_hash"]),
                    "frame_diff": int(par["frame_diff"]),
                    "ssim": float(par["ssim"]),
                },
                "artifacts": {
                    "preview_sha256": _sha256_file(res["preview"]["out"]),
                    "export_sha256": _sha256_file(res["export"]["out"]),
                },
            }

        gw = FourLockSandboxGateway(self.token_map, real_render, allowed_projects={"proj-d8701b44ad06"})
        prop = gw.propose(self.t["propose"], "proj-d8701b44ad06", self.cmd, 1)
        ap = gw.approve(self.t["approve"], "proj-d8701b44ad06", self.cmd, 1, prop["proposer_hash"])

        rec1, replayed1 = gw.submit_and_render(
            self.t["factory"], "proj-d8701b44ad06", self.cmd, 1, ap["approval_token"], "idem-real-render-001", credit_ceiling=0
        )
        self.assertFalse(replayed1)
        self.assertEqual(rec1["status"], "COMPLETED")
        self.assertEqual(rec1["credit"], 0)
        self.assertEqual(gw.render_count, 1)
        self.assertTrue(rec1["result"]["qc"]["pass"])
        self.assertEqual(rec1["result"]["qc"]["frame_diff"], 0)

        # Receipt lookup matches SHA-256
        looked_up = gw.status(rec1["job_id"])
        fobj = looked_up["result"]["file"]
        raw = base64.b64decode(fobj["content_b64"])
        self.assertEqual(hashlib.sha256(raw).hexdigest(), fobj["sha256"])

        # Duplicate/replay returns exact same receipt and render_count stays 1
        rec2, replayed2 = gw.submit_and_render(
            self.t["factory"], "proj-d8701b44ad06", self.cmd, 1, ap["approval_token"], "idem-real-render-001", credit_ceiling=0
        )
        self.assertTrue(replayed2)
        self.assertEqual(rec2["job_id"], rec1["job_id"])
        self.assertEqual(rec2["result"]["file"]["sha256"], fobj["sha256"])
        self.assertEqual(gw.render_count, 1)

        # Reused approval token with DIFFERENT idempotency_key is rejected
        with self.assertRaises(LockError) as ctx:
            gw.submit_and_render(
                self.t["factory"], "proj-d8701b44ad06", self.cmd, 1, ap["approval_token"], "idem-reuse-attack-002", credit_ceiling=0
            )
        self.assertEqual(ctx.exception.code, "APPROVAL_INVALID")
        self.assertEqual(gw.render_count, 1)

        print("REAL_RENDER_EVIDENCE:", json.dumps({
            "job_id": rec1["job_id"],
            "credit": rec1["credit"],
            "render_count": gw.render_count,
            "qc": rec1["result"]["qc"],
            "artifacts": rec1["result"]["artifacts"],
            "receipt_sha256": fobj["sha256"],
            "replay_same_job_id": rec2["job_id"] == rec1["job_id"],
            "replay_same_receipt_sha": rec2["result"]["file"]["sha256"] == fobj["sha256"],
        }, sort_keys=True))


if __name__ == "__main__":
    unittest.main(verbosity=2)
