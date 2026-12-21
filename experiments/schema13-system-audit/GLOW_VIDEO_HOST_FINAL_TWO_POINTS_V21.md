# GLOW Video Host V2.1 — Final Two Points Proof (Single Pinned SHA)

**Status:** **`HOLD duyệt dựng — chờ Hya kiểm chứng`**
**Base `sandbox` commit:** `e6204863bb0000174bc1566fcb20921ccfc48987`
**`main` commit (untouched):** `df3ae5fb56abffff904aff95c2a113090a8d573f`
**Timestamp (UTC):** `2026-12-21T16:16:54.871+00:00`
**Real renders / credit:** `real_render_invocations = 0`, `credit = 0`

## 1. Single Final Pinned SHA-256s (Zero Drift)

All evidence for BOTH Point 1 and Point 2 was executed against the exact same final pinned worker and config SHA-256s (zero mixed evidence from `e6204863`):

| Artifact | SHA-256 |
|---|---|
| `isolated_oneshot_worker_v21.py` | `06c6fa84cba107828977e801020b54aba460c3fae5a0a4dc5ba8249491b4a77c` |
| `isolated_worker_config_v21.json` | `69a03caf51e6d59b915976592bd88fb5772811c4cba3c53f5cc08d66fd11ee2c` |
| Hostinger `/glow-gateway-4locks/index.php` | `a7fe3fdcfa495b811058dd8f6c65d6a422b4f4a09592806a6779ca19d775fe15` |
| Hostinger `$HOME/.glow-gateway-4locks-principals.json` | `e3ae6d04664440c4bb9ec0ffdfc0b296f9cd0fa141c7889f296bd17a5c2c002a` |
| Live `/home/vernon/glow/hostinger-gateway/poller_hau_ky.py` (BEFORE == AFTER) | `d5097b6994750cc2660d36ed0a2f2b0616a9c85bf35b03919d0c392591557ee3` (`byte_identical = true`) |

## 2. Point 1 — Single Approval-Bound Job, Durable Write-Ahead Intent & Lost-Response → `HOLD_UNCERTAIN` Reconcile

- **Environment note:** Hostinger shared shell blocks local loopback `TCPServer` (`Errno 111 Connection refused`), so Point 1 ran against a loopback HTTP stub on `vernon-MS-7E24` using the exact same pinned worker SHA-256 (`06c6fa84cba107828977e801020b54aba460c3fae5a0a4dc5ba8249491b4a77c`).
- **Approval-bound single job:** `job_id = JOB-single-bound-p1`, `approval_id = APR-p1-bound-001`, `attempt_id = ATT-p1-bound-0001`, `project_id = proj-d8701b44ad06`, `credit_ceiling = 0`.
  - Single-job store check: `ok = true`, `exit = 0`, `msg = SINGLE_PERMITTED_JOB_ONLY`.
  - Extra/unpermitted job store rejected BEFORE claim: `ok = false`, `exit = 41`, `msg = STORE_HAS_EXTRA_OR_UNPERMITTED_JOBS`.
- **Write-ahead intent & lost-response / restart drill (`stub_call_count` stays `1 → 1 → 1`):**
  1. **Run 1 (stub drops response):** `fsync` durable `WRITE_AHEAD_INTENT` written at `seq = 1` (`hash = 8a93e0a7b139f8922b25af3f91f9b6128d00bce23ab3f8836ade5e2b8e02c40f`) BEFORE HTTP call. On `TimeoutError`, worker logs `HOLD_UNCERTAIN` at `seq = 2` (`hash = b9c690633481fbed0d0851045fead9079ce52797866d1595e21ff40d25a25c16`), exits `42`, `complete_called = false`, `stub_call_count = 1`.
  2. **Run 2 (restart, stub reports `UNKNOWN`):** worker reads intent, queries stub by `attempt_id`, does NOT re-call renderer (`rerender_called = false`, `stub_call_count = 1`), logs `HOLD_UNCERTAIN` at `seq = 3` (`hash = cf485646716ea2903855654a8f13cad501e2ef958fef5ee727014f0e612f4b4b`), exits `42`, `complete_called = false`.
  3. **Run 3 (restart, stub reports definite `COMPLETED`):** worker records `RECONCILE_FINAL_OUTCOME_RECORDED` at `seq = 4` (`hash = 907f99ffc72c63ea102a8e743462ff0667dd414137b173ff0b0a79e91fa1d2fb`), exits `0`, `rerender_called = false`, `stub_call_count = 1`.
- **Verified journal:** `seq = 4`, `last_hash = 907f99ffc72c63ea102a8e743462ff0667dd414137b173ff0b0a79e91fa1d2fb`.
- **Log file:** `experiments/schema13-system-audit/isolated-worker-v21/point1_intent_reconcile_log.txt`.

## 3. Point 2 — Post-Recovery Chain Head Alignment & Next Receipt Continuity

- **Environment:** Hostinger PHP 8.3.38 (`/usr/bin/php-cgi`, isolated staging copy) using the exact same pinned worker SHA-256 (`06c6fa84cba107828977e801020b54aba460c3fae5a0a4dc5ba8249491b4a77c`).
- **Snapshot + WAL recovery via worker's own `recover_and_align_chain()`:**
  - `input_snapshot_sha256 = 44225e1b45d274ff85d88d34118646c19ae667038fa46e39bdd0a97a9b209baf`
  - `input_wal_sha256 = a056a67bfe75a3929f44829f45f84dad2ae5c57508445e414e06b7118cd095f6`
  - `recovered_state_sha256 = b549939f7808fbe8de89606f3ba49da0b44380bcb903db036d09302b66a0603c`
  - Chain head aligned (`chain_head_aligned = true`): `head_seq = journal_seq = state_seq = 1`, `head_last_hash = journal_last_hash = state_last_hash = 78d0e3b27a719f2d2a5060092c9e0459185f904a759593f2aa69f82e31cc21e8`.
  - `recovered_job_count = 2`.
- **Next receipt continuity via worker's own `append_next_receipt()`:**
  - Job: `JOB-p2-next-receipt-002`
  - `seq = 2` (`seq_equals_head_plus_1 = True`)
  - `prev_hash = 78d0e3b27a719f2d2a5060092c9e0459185f904a759593f2aa69f82e31cc21e8` (`prev_hash_equals_recovered_head = True`)
  - `receipt_hash = 12d88966efe6e4aedd8a128ae023810f20353325fc44165a0fdc7fbb0af18567`
  - Replay: `duplicate = True`, `same_hash = True`.
  - Full chain verify: `seq = 2`, `last_hash = 12d88966efe6e4aedd8a128ae023810f20353325fc44165a0fdc7fbb0af18567`.
- **Post-recovery V2.1 staging checks:**
  - Owner lookup: `HTTP 200` (`COMPLETED`).
  - Non-owner lookup: `HTTP 403` (`STATUS_ACCESS_DENIED`).
  - Post-recovery `/poll`: `job = null`.
  - Replay submit: `duplicate = True`.
  - `real_render_invocations = 0`.
- **Log file:** `experiments/schema13-system-audit/isolated-worker-v21/point2_chain_alignment_log.txt`.

## 4. Non-Interference & Redaction Checks

- Live `/glow-gateway/` (BEFORE == AFTER): `seq = 13`, `13` jobs (`11 COMPLETED`, `2 DEAD`), canonical SHA-256 `03e40639fc5de3ec4c69afb4b34ca892d11105c718c3d0fd65d5703acea7893d`, `live_unchanged = True`.
- Isolated `state.json`: `iso_state_unchanged = True`.
- Live `poller_hau_ky.py`: byte-identical SHA-256 `d5097b6994750cc2660d36ed0a2f2b0616a9c85bf35b03919d0c392591557ee3`.
- Zero secrets, tokens, per-token hashes, or customer data in code, config, logs, or report.
- Status remains **`HOLD duyệt dựng — chờ Hya kiểm chứng`**.
