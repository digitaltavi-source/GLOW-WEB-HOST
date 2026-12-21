# GLOW Video Host V2.1 — Two Focused Supplementary Proofs

**Trạng thái:** **`HOLD dựng thật — chờ Hya kiểm chứng`**
**Base `sandbox` commit:** `3733c895a886b697a8c8fa7530d6ba4520958b9d`
**`main` commit (không đổi):** `df3ae5fb56abffff904aff95c2a113090a8d573f`
**Timestamp (UTC):** `2026-12-21T16:44:59.225+00:00`
**Real renders / credit:** `real_render_invocations = 0`, `credit = 0`

## 1. Exact Pinned Candidate SHAs (Không chỉnh sửa)

- `worker_v21_candidate.py`: `bb6a2316883afcd1d496fac6ee5b9c658fa138d4126c872194b0598cc47ae973`
- `gateway_v21_candidate.php`: `a7fe3fdcfa495b811058dd8f6c65d6a422b4f4a09592806a6779ca19d775fe15`
- `real_render_config_v21_isolated.json`: `9be8ef7479fccc462ca208697c780f0361fe64489083a322e6b2bbce32000f96`
- Live `poller_hau_ky.py` (BEFORE == AFTER): `d5097b6994750cc2660d36ed0a2f2b0616a9c85bf35b03919d0c392591557ee3` (`byte_identical = True`)

## 2. Evidence 1 — Pinned Isolated Real-Render Config + Same-`attempt_id` Reconcile-Only (`0` Render Calls)

- **Config cô lập:** `experiments/schema13-system-audit/integrated-candidate-v21/real_render_config_v21_isolated.json` (`execution_enabled = false`, route `/glow-gateway-4locks/`, `hk-worker-01`, scope `worker`, `X-Glow-Principal-Token`, `proj-d8701b44ad06`, `credit_ceiling = 0`, env var NAMES only).
- **Static scan:** zero live state dir (`has_live_state_dir = false`), zero live route (`has_live_route_exact = false`), zero live poller (`has_live_poller_path = false`), zero live secret path (`has_live_secret_path = false`).
- **Reconcile-only trên cùng `attempt_id` (`ATT-supp-e1-0001`):**
  - `render_calls_in_this_run = 0`
  - `all_queries_same_attempt_id = True` (`["ATT-supp-e1-0001", "ATT-supp-e1-0001"]`)
  - Journal trước: `seq = 3`, `hash = 63c94e1b132415e144755e6f274813c6d5cca9f29d5c3291a1b0ccebac7dadb8`
  - Pass A (`UNKNOWN`): giữ `HOLD_UNCERTAIN` (`exit = 42`, `seq = 4`)
  - Pass B (`COMPLETED`): ghi outcome, qua QC gate, gọi `/complete` (`exit = 0`, `HTTP 200`, `seq = 7`, `last_hash = 9ee80456f484a58d35ee750a42b9a73c6f43fa134a020e33ff9eee12febcdce8`)
- **Log:** `experiments/schema13-system-audit/integrated-candidate-v21/reconcile_only_same_attempt_log.txt`.

## 3. Evidence 2 — Post-`T0` Receipt Absent in Snapshot, Present After WAL Replay, Next Receipt Chained

- **`T0` snapshot SHA-256:** `7e0a9db6a75da4422d3040f5e1dc18786931e35b15af6fa8ff5a69904bead0a8` (`seq = 1`, `last_hash = 27450dba28d5bac95c4abc939e8184b1dee60c2b6fc740a26036a28247efa503`)
- **Chứng minh vắng mặt trong `T0` snapshot:**
  - `post_t0_job_id = JOB-4d2508ecce0c2c55`, `post_t0_receipt_seq = 2`, `post_t0_receipt_hash = 0159fb912f2cc977cd46c56117879291e31256ccf973b003f3406de0cb6ca338`
  - Tìm theo `job_id`: **`False`** (NOT FOUND)
  - Tìm theo `receipt_hash`: **`False`** (NOT FOUND)
- **Sau khi replay WAL (`input_wal_sha256 = 16c37df063fc3f097ab9b20716286ffd708ff48cc63b98670265247d7f1e67ed`) qua đúng gateway ứng viên:**
  - `post_replay_state_sha256 = 5bb2e88ae1ed9678d1c219964e67edd63d25734a7ed1811a7e8a038063e96f16`
  - Chain head: `seq = 2`, `last_hash = 0159fb912f2cc977cd46c56117879291e31256ccf973b003f3406de0cb6ca338`
  - Owner proposer lookup: **`HTTP 200` (`COMPLETED`)**; non-owner: `HTTP 403`; `/poll`: `null`.
- **Biên nhận tiếp theo (`JOB-bc14241cbe4a8354`) qua chính endpoint gateway ứng viên:**
  - `seq = 3` (`equals_post_t0_plus_1 = True`)
  - `prev_hash = 0159fb912f2cc977cd46c56117879291e31256ccf973b003f3406de0cb6ca338` (`equals_post_t0_receipt_hash = True`)
  - `receipt_hash = e88728e285d70b55c8edf95f642f8468dd537f66c59458088abf4c5ac04e4004` (`recomputed_match = True`)
  - Replay: `duplicate = True`, `same_hash = True`, `duplicate_receipt_count = 0`, `/poll`: `null`.
- **Log:** `experiments/schema13-system-audit/integrated-candidate-v21/wal_replay_absent_next_receipt_log.txt`.

## 4. Non-Interference & Transparency Note

- Live `/glow-gateway/` job counters & sequence are identical BEFORE == AFTER: `seq = 13`, `13` jobs (`11 COMPLETED`, `2 DEAD`). Canonical SHA-256 changed (`a8f2a91adba1cb49e43401ce2a92aed9c75053e95ba6f856d69aa976a3f0e03e` → `d3424af4012b262f45597e0e6b210de1ae933f4eab9f1a83c18e8b3450f84842`) solely due to the live cron poller's periodic heartbeat timestamp update (zero jobs/receipts modified).
- Live `poller_hau_ky.py`: byte-identical `d5097b6994750cc2660d36ed0a2f2b0616a9c85bf35b03919d0c392591557ee3`.
- Zero secrets, tokens, per-token hashes, or customer data anywhere.
