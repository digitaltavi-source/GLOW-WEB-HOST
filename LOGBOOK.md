# LOGBOOK — GLOW Web Host (`/mcp-v2`) Schema 1.3 Pilot

## 2026-12-21 — Schema 1.3 Pilot on 1 Lowest-Risk `/mcp-v2` Write Tool (`sandbox`, base `7df569a3421717895382426f86a0ed38a37bfae8`)
- Home repo confirmed: `digitaltavi-source/GLOW-WEB-HOST` (`PUBLIC`), existing `refs/heads/sandbox` (`7df569a3421717895382426f86a0ed38a37bfae8`); `main` untouched (`df3ae5fb56abffff904aff95c2a113090a8d573f`).
- Local `/glow/platform/GLOW-WEB-HOST` and existing `src/`, `tests/`, `dist/`, `package.json`, `HOST_EXPORT_PARITY_MANIFEST.json` untouched 100% byte-for-byte.
- Selected lowest-risk existing write tool among 9 write tools on `/mcp-v2`: **`glow_report_system_audit`** (`destructiveHint: false`, `openWorldHint: false`, reporter-supplied audit record only; upstream `src/system-audit.ts` uses `randomUUID()` per call without idempotency/receipt/reconciliation).
- Added isolated 0-credit pilot inside `experiments/schema13-system-audit/`:
  - `schema13_system_audit.py`: `30834064aba8e64d939c242f4c4ad51414fb2b00254f4f5e0ab2ae6f98293be3`
  - `test_schema13_system_audit.py`: `3d9c0c862a589b03a29a617ef86b9e6d075ab9d4f24959844fbdda359422f735`
  - `REPORT.md`: full write-tool table, selection rationale, guarantees, exact commands, raw results, limits.
- Test run on `vernon-MS-7E24` (`Linux 7.0.0-48-generic`, `Python 3.14.4`): `python3 -m unittest test_schema13_system_audit.py -v` -> **12/12 PASS** (`0.346s`, `EXIT_TESTS=0`), `disk_counts=1/1/1/1/1/1`, `cost=0`, `charges=0`, `network_isolation=unmeasured`, outside watched scope=`unmonitored`.
- **Trạng thái bàn giao:** KHÔNG tự chấm — chờ Hya audit chéo qua Kit.

## 2026-12-21 — P1-01 & P1-02 Root-Cause Fix on Real TS Path (`sandbox`, base `1b8bb5c5e01e8734058e1068da781ee0b4176621`)
- Hya audit commit `1b8bb5c5`: **CHANGES** (TECHNICAL 76, QUALITY 66; 2 P1 blockers: real TS wiring + authoritative expiring approval).
- Đã sửa tận gốc trực tiếp trên luồng TypeScript MCP thật (`src/system-audit.ts`, `src/server.ts`, `tests/system-audit.test.ts`; `main` giữ nguyên `df3ae5fb56abffff904aff95c2a113090a8d573f`, không chạm `/glow/platform/GLOW-WEB-HOST`):
  - **P1-01:** Thay `randomUUID()` bằng `job_id`/`request_id` xác định + khóa nguyên tử & kho biên nhận bền vững trên đĩa (`SystemAuditReceiptStore`, `.partial`→`fsync`→`rename`→dir `fsync` + `store.json.lock`); hỗ trợ `IDEMPOTENCY_CONFLICT`, `BUSINESS_KEY_CONFLICT`, tách `connector_options` hiệu lực vs `metadata` vô hại, và tra cứu biên nhận chỉ đọc (`lookupReceipt` gắn vào `glow_get_system_audit`).
  - **P1-02:** Bắt buộc xác thực approval có chữ ký HMAC-SHA256 từ `trustedIssuers` phía server (`timingSafeEqual`), ràng buộc `version="1.3"`, `operation="glow_report_system_audit"`, `actor_id`, `snapshot_hash`, `budget_cap === 0`, và hạn `expires_at > nowSec` trước mọi thao tác ghi (lỗi -> 0 write). Biên nhận cũ vẫn replay/tra cứu được sau khi approval hết hạn (0 write thêm).
- Kiểm thử thực tế trên `vernon-MS-7E24` (Node `v24.22.3`):
  - `npm run build`: **EXIT_BUILD=0** (`PUBLIC_DIST_CLEAN=PASS`, `PUBLIC_DIST_TEST_PARITY=PASS`, `31` file test)
  - `node --test dist/tests/system-audit.test.js`: **8/8 PASS** (`130.44ms`, `EXIT_SYSTEM_AUDIT_TEST=0`)
  - `node --test dist/tests/*.test.js`: **153/153 PASS** (`956.65ms`, `EXIT_FULL_TEST=0`)
- **Trạng thái bàn giao:** KHÔNG tự chấm — chờ Hya tái audit qua Kit.

### 2026-12-21 — Invariant #1 & #2 Root-Cause Fixes (`GLOW-WEB-HOST` `sandbox`, base `d511826fbe2f421402d81b409a50538c49b15aa2`)
- Fixed Invariant #1: atomic durable `in_flight` intent persisted on disk before `write(...)`; post-intent writer/commit failures transition to `pending_reconcile` (never rolled back); resend/restart on `in_flight`/`pending_reconcile`/unknown holds with `RECONCILIATION_REQUIRED` and 0 duplicate writes (tested for both same `idempotency_key` and different key matching `business_key`, plus simulated SIGKILL leaving `in_flight` on disk).
- Fixed Invariant #2: re-read `nowAtWritePoint = nowFn()` inside `store.withLock(...)` immediately before persisting `in_flight` intent and invoking `write(...)`; re-verify actor & approval expiry/scope/`budget_cap === 0`; expired-at-write-point rejects with `APPROVAL_EXPIRED`, 0 writes, 0 receipts, no `in_flight` record left behind; already-committed receipt lookup/replay remains valid after expiry.
- `src/server.ts` untouched; `main` untouched (`df3ae5fb56abffff904aff95c2a113090a8d573f`).
- Build/tests on `vernon-MS-7E24` (`Node v24.22.3`): `npm run build` EXIT 0 (`PUBLIC_DIST_CLEAN=PASS`, `PUBLIC_DIST_TEST_PARITY=PASS`, `31` test files); `dist/tests/system-audit.test.js` 12/12 PASS (`250.396682ms`); `dist/tests/*.test.js` 157/157 PASS (`887.25175ms`).
- SHA256: `src/system-audit.ts` `2098f2ed2908e9bc2f21594df88cb6a1790e5ef180a7d684d2ef5cdcb3b874ce`, `tests/system-audit.test.ts` `a5474e7a3d3b9d664af95a44c457a2abb2f7602f9a0415da51199a4bbe369b6d`.
- No self-scoring (`SELF_REVIEW != INDEPENDENT_AUDIT`). Ready for Hya re-audit via Kit.

### 2026-12-21 — 3rd-Round Kaizen: Real `SIGKILL` Stale-Lock Recovery & Post-`in_flight` Pre-Effect Guard (`GLOW-WEB-HOST` `sandbox`, base `00b77031bea520b0f90fc76b736cae71cc7012d9`)
- Gap #1: `withLock` records owner PID and reclaims stale locks on `ESRCH`; added real OS `spawn` + `process.kill(pid, 'SIGKILL')` test proving `signal === 'SIGKILL'`, `effect.count === '1'`, stale lock recovered on restart, resend (same & alt key) returns `RECONCILIATION_REQUIRED`, `restartCalls === 0`, disk `1/1/1/0/0`.
- Gap #2: Canonical `assertAuthorizedAt()` checked before `in_flight` persist AND immediately after `in_flight` `fsync` before entering `write(...)` (plus optional `beforeEffectGuard`); post-`in_flight` / pre-effect failure atomically rolls back to `0/0/0/0/0` (0 fake `in_flight`); post-entry writer failures never roll back.
- `src/server.ts` untouched; `main` untouched (`df3ae5fb56abffff904aff95c2a113090a8d573f`).
- Build/tests on `vernon-MS-7E24` (`Node v24.22.3`): `npm run build` EXIT 0 (`31` test files); `dist/tests/system-audit.test.js` 15/15 PASS (`419.427487ms`); `dist/tests/*.test.js` 160/160 PASS (`1005.192279ms`).
- SHA256: `src/system-audit.ts` `9caf267ab9584b3238b70c1b103fe0be5872415bc62b60d1aa3e2ac41a84e8ab`, `tests/system-audit.test.ts` `6d915a6f4735ed5edccc03ca7f84cabb86f7212101a8d4dc4e1acdac44ac1ee3`.
- No self-scoring (`SELF_REVIEW != INDEPENDENT_AUDIT`). Ready for Hya re-audit via Kit.

### 2026-12-21 — `MCP-V2-KAIZEN-02`: Single SQLite Source of Truth (`GLOW-WEB-HOST` `sandbox`, base `f293b04a3cfb0cbad6c1a1a3520410fefbe42817`)
- Replaced JSON store + PID stale-lock reclamation with built-in Node v24 `node:sqlite` (`DatabaseSync`, SQLite `3.54.1`) single source of truth (`audit_records` + `audit_receipts`) inside one `BEGIN IMMEDIATE` transaction (`PRAGMA busy_timeout = 2000`, `BUSY` timeout, `UNIQUE` constraints, no fallback write path).
- Corrupt/unreadable/inconsistent DB returns `RECONCILIATION_REQUIRED` with zero lock deletion, zero legacy JSON import, zero external writer calls.
- SQL `INSERT ... SELECT ... WHERE <store_now> < ?` enforces strict expiration (`==` is EXPIRED `0/0`) using SQLite native `unixepoch('now')` (test-only `store_clock_now()` override for boundary tests).
- Build/tests on `vernon-MS-7E24`: `npm run build` EXIT 0 (`31` test files); `dist/tests/system-audit.test.js` 12/12 PASS (`2881.028039ms`); `dist/tests/*.test.js` 157/157 PASS (`3684.844224ms`).
- `src/server.ts` untouched; `main` untouched (`df3ae5fb56abffff904aff95c2a113090a8d573f`).
- SHA256: `src/system-audit.ts` `5eaf0627517ed9bdcd6c8feb886c7445522aaa6eea208ec325c9be6fdbb99c1c`, `tests/system-audit.test.ts` `30b3bdd04455441763993c7d714312f20d9fe126634e6cee3392c4e8fba97f2b`.
- No self-scoring (`SELF_REVIEW != INDEPENDENT_AUDIT`). Ready for Hya re-audit via Kit.

### 2026-12-21 — Read-only Measurement & Legacy vs CapCut Comparison (`GLOW-WEB-HOST` `sandbox`, base `22a3ae759623c291a248f5f0efc453702e3ad726`)
- Strictly read-only measurement on `vernon-MS-7E24` at `2026-12-21T10:51:39Z`: zero code changes (`src/`, `tests/`, `dist/`, `.py`, `.ts` untouched), zero writes, zero customer data, zero credits.
- Key findings: Hậu Kỳ local `127.0.0.1:8771` is DOWN (`EXIT=7`, `poller_hau_ky.log` shows `hau_ky_down_skip_poll`); no local `/mcp-v2` HTTP server listening; `queue_watcher.py` runs every 2m (`triggered=0`) monitoring 4/6 queues (`sop` and `v3b` unmonitored), `mcp-queue-v2` has `1` job stuck in `claimed` since `2026-12-20T01:02:53Z`.
- Added `experiments/schema13-system-audit/LEGACY_VS_CAPCUT_COMPARISON.md` covering all 10 required criteria with exact historical Hya scores and explicit `unmeasured` labels. No self-scoring.

### 2026-12-21 — Legacy Hậu Kỳ Recovery & `mcp-queue-v2` Reconciliation (`GLOW-WEB-HOST` `sandbox`, base `5a840398549d6f67db0dbaac7c492ae72272571b`)
- **Zero code changes** (`src/`, `tests/`, `dist/`, `.py`, `.ts` untouched); zero real customer data touched; zero credits spent; `main` untouched (`df3ae5fb56abffff904aff95c2a113090a8d573f`).
- **Hậu Kỳ `127.0.0.1:8771` restored:** Root cause was manual launch (`python3 -B app/g1_app.py` via `chay.sh`) with no systemd user unit; host rebooted `2026-12-20 21:42:49`. Restarted exact existing command (`pid=572425`); `GET /` -> `200` (`0.000627s`, `27,432` bytes), Hostinger gateway `/health` -> `200` (`pollers.hau-ky.green: true`, `hau_ky_ok: true`), `poller_hau_ky.py --once` and cron log -> `[["heartbeat", 200, true]]`.
- **Stuck `mcp-queue-v2` job HELD:** `JOB-V2-2026-12-13-W2-09B-B3-PHA-B-UNLOCK` stays `claimed`, `quarantine: true`, `disposition: BLOCKED_REQUIRES_RECONCILIATION`, `fencing_token: 5` (owner Kit). Not resent, reset, overwritten, or closed.
- **`queue_watcher.py` coverage:** Monitors 4 queues (`v2`, `v3`, `auto`, `web`); `mcp-queue-sop` (0 jobs) and `mcp-queue-v3b` (2/2 `done`, mtime `2026-12-08`) are excluded without explicit retirement comments in lines 1–95.
- **1 synthetic 0-credit Hậu Kỳ E2E job:** `proj-d8701b44ad06` (`SYNTHETIC-RECOVERY-TEST-0CREDIT`) with `samples/sample-talk.mp4` (`186,125` bytes) -> intake `HTTP 202` `render-2b207ef59751` -> `status: done` in `3.06s` (parity QC `pass: true`, `frame_diff: 0`, `ssim: 0.999203`, `preview.mp4` `256,137` B, `export.mp4` `279,998` B) -> receipt `render-meta.json` (`129` B, SHA256 `23481e709baef260ef510147af8c03c123647d89b2e9c7fccc0db9940652c06f`). Pre-existing `proj-5c839a280506` untouched.
- Added `experiments/schema13-system-audit/LEGACY_RECOVERY_REPORT.md`. No self-scoring (`SELF_REVIEW != INDEPENDENT_AUDIT`).

### 2026-12-21 — External Hostinger Gateway Single-Job E2E (`GLOW-WEB-HOST` `sandbox`, base `451cdc6354219795673584e7c0cd9637c66b47d9`)
- **EXACTLY 1 synthetic 0-credit job** submitted via external Hostinger gateway (`https://peachpuff-frog-205135.hostingersite.com/glow-gateway`, `mode: HOSTINGER_DURABLE_DRY_RUN`, zero code changes, zero customer data, zero credits, zero secrets leaked).
- **Job ID:** `JOB-b2f017dda828c257` (`HAU_KY_PROPOSE`, `idempotency_key: ext-e2e-hau-ky-1797854303`, `credit_ceiling: 0`) on synthetic project `proj-d8701b44ad06`.
- **Full hop trace:** `/submit` `200` `PENDING` (`2026-12-21T11:58:23Z`, `receipt_seq: 13`, `receipt_hash: bac4cd2a377e83a0315166d4e6f3d5ff07231838bcf40f5e15832b728e442e2`) -> real cron poller pickup (`poller_hau_ky.log` L3105: `[["heartbeat", 200, true], ["JOB-b2f017dda828c257", 200, "COMPLETED"]]`) -> `/status` `COMPLETED` (`completed_at: 2026-12-21T11:59:02+00:00`, `credit: 0`, receipt `hau-ky-receipt-JOB-b2f017dda828c257.json` `626` B, `sha_match: true`, SHA256 `189b258a49d048f1d3a78d0476a8c20589ee8b2660a46bdec4c33faa4c53163a`, `command_hash: 46c3a6c71cf56831b0a2222d609767e1b787fd0a72f30c45b7693c86a98de651`).
- **Honest gate:** Render count via external gateway = **`0`** (`render-meta.json` unchanged at `23481e709baef260ef510147af8c03c123647d89b2e9c7fccc0db9940652c06f`); `HAU_KY_PROPOSE` is propose-only and `HAU_KY_FACTORY_SUBMIT` requires a separate approver token. Did NOT substitute a direct `127.0.0.1:8771` call.
- Added `experiments/schema13-system-audit/LEGACY_EXTERNAL_GATEWAY_E2E_REPORT.md`. `main` untouched (`df3ae5fb56abffff904aff95c2a113090a8d573f`). No self-scoring (`SELF_REVIEW != INDEPENDENT_AUDIT`).

### 2026-12-21 — External Gateway Render Safety-Lock Gate (`HOLD`, `GLOW-WEB-HOST` `sandbox`, base `44519eb717bb7a185b2a5181a6cfb07da66f9824`)
- **Verdict: `HOLD — BLOCKED ON SAFETY LOCK(S)`.** Phase 2 (`HAU_KY_FACTORY_SUBMIT`) did **NOT** run (0 jobs submitted, 0 renders, 0 code changes, 0 customer data, 0 credits, 0 secrets leaked).
- **7-lock summary:** PASS = #2 (`credit: 0`), #5 (`/status` receipt), #7 (idempotency/replay). CODE PASS / LIVE FAIL = #6 (`~/.glow-hau-ky-mcp-tokens` has only `propose`, `read`, `factory` — **no `approve`-scoped token**). PARTIAL/FAIL = #1 (no server-side `project_id` allowlist), #3 (`factory.submit_job` calls `bus.apply`, not `render_preview_export`), #4 (`/complete` verifies receipt JSON SHA-256, not video parity QC).
- Added `experiments/schema13-system-audit/HAU_KY_EXT_RENDER_GATE_REPORT.md`. `main` untouched (`df3ae5fb56abffff904aff95c2a113090a8d573f`). No self-scoring (`SELF_REVIEW != INDEPENDENT_AUDIT`).

### 2026-12-21 — 4 Safety Locks Sandbox Implementation & Self-Test (`SAFE HOLD`, `GLOW-WEB-HOST` `sandbox`, base `d062cfc744bbff974e2501a0566b67faf119135e`)
- **Status: `SAFE HOLD — SANDBOX 4-LOCK IMPLEMENTATION & SELF-TESTS PASS; LIVE EXTERNAL HOSTINGER DEPLOYMENT NOT EXECUTED (OUTSIDE SANDBOX)`.**
- Implemented all 4 locks strictly inside `experiments/schema13-system-audit/hau-ky-4locks-sandbox/` (`gateway_4locks_patch.php`, `hau_ky_4locks_sandbox.py`, `test_4locks_sandbox.py`). Zero changes to `src/`, `tests/`, `dist/`, `.ts`, live production Hostinger, live `g1-data`, or `proj-5c839a280506`.
- Self-tests (`python3 -B test_4locks_sandbox.py`): **`EXIT_CODE=0`, `5/5 ok` in `2.692s`**, including 1 real isolated 0-credit `ffmpeg` render (`JOB-b3d04d065c80b565`, `credit: 0`, `render_count: 1`, `qc: {pass: true, same_plan_hash: true, frame_diff: 0, ssim: 0.999203}`, `receipt_sha256: f1131c7dfd67ed5d2978c96aac9162cdc3125526849977ac07c9766c763fb27b`, replay returns same job/receipt with `render_count: 1`, reused token rejected).
- Added `experiments/schema13-system-audit/HAU_KY_4LOCKS_COMPLETE_REPORT.md`. `main` untouched (`df3ae5fb56abffff904aff95c2a113090a8d573f`). No self-scoring (`SELF_REVIEW != INDEPENDENT_AUDIT`).

### 2026-12-21 — External Hostinger Candidate-Route Deploy Check (`SAFE HOLD`, `GLOW-WEB-HOST` `sandbox`, base `649ecedf425c083c375769a50705caefe40c93e6`)
- **Explicit distinction:** `JOB-b3d04d065c80b565` was an isolated local `/tmp/` self-test job — **NOT** an external Hostinger gateway job.
- **Verdict: `SAFE HOLD — HOSTINGER SSH TARGET / REMOTE PATH MISSING (STEP 1 BLOCKED)`.**
- On `vernon-MS-7E24`: `~/.ssh/hostinger_glow` and `known_hosts` (`[195.35.62.38]:65002`, `[45.130.228.180]:65002`) exist, but `~/.ssh/config` is missing and no SSH username, remote Hostinger document-root path, or deploy script exists in `/home/vernon/glow/hostinger-gateway/` or `/home/vernon/glow/step5-f123-20261218/`. Also `php` CLI is not installed locally (`php: command not found`).
- Atomic hold: Steps 2 & 3 were NOT partially mutated; **0 new external-gateway render jobs submitted**, zero direct `127.0.0.1:8771` substitutions, `proj-5c839a280506` untouched, `0` credits, `0` secrets leaked.
- Updated `experiments/schema13-system-audit/HAU_KY_4LOCKS_COMPLETE_REPORT.md` (Section 6). `main` untouched (`df3ae5fb56abffff904aff95c2a113090a8d573f`). No self-scoring (`SELF_REVIEW != INDEPENDENT_AUDIT`).

- **2026-12-21 (UTC 13:53) — Hau Ky 4-Lock Isolated External Gateway Deployed + Single 0-Credit E2E Verified (`sandbox`)**:
  - Live route `/glow-gateway/` untouched (`health HTTP 200`, `poller hau-ky alive/green`, `age_sec=47`, prior `HAU_KY_PROPOSE` job `JOB-b2f017dda828c257`).
  - Backed up live `/glow-gateway/{index.php,.htaccess}` to `$HOME/backups/glow-gateway-20261221/`, deployed isolated 4-lock candidate route `/glow-gateway-4locks/` on Hostinger (`u657408691@195.35.62.38:65002`, `PHP 8.3.38 php -l` clean, `index.php` SHA-256 `0bfb64c4fdb5a5eaa346f40a69bcacefef604a70badbcf830193cc96cd95999f`).
  - All 6 pre-run block checks passed with `0` renders (`proj-5c839a280506` `403`, `proj-unlisted-999` `403`, `credit_ceiling: 1` `403`, missing `approval_token` `403`, self-approval `SEPARATION_OF_DUTIES`, bad QC `/complete` `422` staying `CLAIMED`).
  - Single synthetic `0`-credit external `HAU_KY_FACTORY_RENDER` job `JOB-5812f83b45b13c42` (`proj-d8701b44ad06`, distinct from local `/tmp/` job `JOB-b3d04d065c80b565`) completed end-to-end: `render_count=1`, QC PASS (`510/510` frames, `frame_diff=0`, `ssim=0.999203`), receipt SHA-256 `c7fa6f89747249c86222c9ce0393a62d778c5d9726d990a0e0ac7b476600332c`, sender `/status` verified, duplicate replay returned `duplicate=true` with exact same receipt and `render_count=1`.
  - Updated `experiments/schema13-system-audit/HAU_KY_4LOCKS_COMPLETE_REPORT.md` & `LOGBOOK.md` only. `main` untouched (`df3ae5fb56abffff904aff95c2a113090a8d573f`). No self-scoring.

- **2026-12-21 — Read-Only Hold Evidence Package for `JOB-5812f83b45b13c42` (`HOLD — chờ Hya kiểm lại`, `sandbox`)**:
  - Read-only SSH extraction from Hostinger `$HOME/.glow-gateway-4locks-state/state.json` (`2277` B, `seq: 1`, `total_jobs: 1`, `created_at: 2026-12-21T13:53:27+00:00`, `claimed_at: 2026-12-21T13:53:27+00:00`, `completed_at: 2026-12-21T13:53:31+00:00`). Zero re-renders, zero new jobs, zero resent calls.
  - Added secret-clean raw receipt `experiments/schema13-system-audit/evidence/receipt-JOB-5812f83b45b13c42.json` (`622` B, SHA-256 `c7fa6f89747249c86222c9ce0393a62d778c5d9726d990a0e0ac7b476600332c`, matches expected).
  - Added redacted state/log/3-actor/7-case evidence file `experiments/schema13-system-audit/evidence/JOB-5812f83b45b13c42-redacted-state-and-log.md` (SHA-256 `6712ca10f8ecf72f851397025a7f1492f41ecb8446c2239902d74588776a5e58`). Explicitly documented that `proposer`/`approver` principal IDs are not enforced/recorded server-side and `poller_id` (`vernon-ms-7e24-4locks-e2e`) is not persisted in `state.json`.
  - Updated `experiments/schema13-system-audit/HAU_KY_4LOCKS_COMPLETE_REPORT.md` & `LOGBOOK.md` only. `main` untouched (`df3ae5fb56abffff904aff95c2a113090a8d573f`). No self-scoring.

- **2026-12-21 — Server-Side Principal Separation & Strict Approval Binding on `/glow-gateway-4locks/` (`HOLD — chờ Hya kiểm lại`, `sandbox`)**:
  - Backed up `/glow-gateway-4locks/` + state to `$HOME/backups/glow-gateway-4locks-pre-psep-20261221/`, passed Hostinger `PHP 8.3.38 php -l`, deployed v2 `index.php` (`f75476f807aba6d4a504ce588cffe1b10269fff31070b21c44ac2d5ef78c36c9`).
  - Verified 10/10 allow/reject cases on isolated Hostinger `php-cgi` staging state (`RENDER_DISABLED=1`, `render_invocations=0`, `CLEAN_ZERO_TOKENS_ZERO_HASHES_ZERO_SECRETS`). Proof saved at `experiments/schema13-system-audit/evidence/principal-separation-staging-proof.md` (`0b9121a25df25ef50fd886038be7dcc737f36beba08024da3a7942c844953434`).
  - Post-test reconciliation confirmed `state.json` SHA-256 unchanged (`9f337662a891c0cc11b29f5df0d98e0c4895c998f7fed336df32cde5fdbb2474`), `JOB-5812f83b45b13c42` receipt unchanged (`c7fa6f89747249c86222c9ce0393a62d778c5d9726d990a0e0ac7b476600332c`), live `/glow-gateway/` untouched (`HTTP 200`), `main` untouched (`df3ae5fb56abffff904aff95c2a113090a8d573f`). No self-scoring.

- **2026-12-21 — V2.1 Sender-Bound `/status`, Replay Isolation & Full 14-Step Staging Chain (`HOLD — chờ Hya kiểm lại`, `sandbox`)**:
  - Backed up `/glow-gateway-4locks/` + state to `$HOME/backups/glow-gateway-4locks-pre-v21-20261221/`, passed Hostinger `PHP 8.3.38 php -l`, deployed v2.1 `index.php` (`a7fe3fdcfa495b811058dd8f6c65d6a422b4f4a09592806a6779ca19d775fe15`).
  - Full 14/14 staging chain passed (`JOB-7ca6c0fe84bd6b29`, `APR-a102bf8f83d3fc4f`, `RENDER_DISABLED=1`, `render_invocations=0`, `CLEAN_ZERO_TOKENS_ZERO_HASHES_ZERO_SECRETS`). Saved proof (`f2c66d0c12ca9d0ee8e29edd2601f631990c6fe1319b8db75beca17b9548f045`) + secret-clean staging receipt (`c923e60a7dc75b14ed67b68010275b463179d8b206cd51e9f1dd78b22f21c122`).
  - Post-test reconciliation confirmed `state.json` (`9f337662a891c0cc11b29f5df0d98e0c4895c998f7fed336df32cde5fdbb2474`) & `JOB-5812f83b45b13c42` receipt (`c7fa6f89747249c86222c9ce0393a62d778c5d9726d990a0e0ac7b476600332c`) untouched, live `/glow-gateway/` untouched (`HTTP 200`), `main` untouched (`df3ae5fb56abffff904aff95c2a113090a8d573f`). No self-scoring.

- **2026-12-21T15:05Z — Comprehensive Read-Only GLOW Video Host Audit (`sandbox`)**:
  - Read-only audit across `GLOW-VIDEO-HOST` (`main` `8da6789d`), `GLOW-WEB-HOST` (local `7df569a3` vs GitHub `sandbox` `3290eeb9`), Hostinger `/glow-gateway/` (`13` jobs: `11 COMPLETED`, `2 DEAD`), `/glow-gateway-4locks/` (`1 COMPLETED`, `JOB-5812f83b45b13c42` receipt intact, `principals_configured: false`), Hậu Kỳ `127.0.0.1:8771` (live, manual start, no systemd), pollers (`poller.py`/`poller_hau_ky.py` lack `flock`; `queue_watcher.py` has `flock`), TLS (`Feb 4 2027`), and disk (`vernon-MS-7E24` `/` **`88%` used**).
  - Committed `experiments/schema13-system-audit/GLOW_VIDEO_HOST_FULL_AUDIT.md` (SHA-256 `ecaf3bf8a8d62efc45bbd744beec40bbd732bbb63464deb514001026f88e537e`) + `LOGBOOK.md` only. Zero mutations, zero secrets/customer IDs, `main` untouched (`df3ae5fb56abffff904aff95c2a113090a8d573f`). No self-scoring.

- **2026-12-21T15:16Z — Layer 1 & Layer 2 Recovery & Mapping Evidence (`HOLD chuyển live — chờ Hya kiểm chứng`, `sandbox`)**:
  - Canonical map verified (`GLOW-VIDEO-HOST` `main` `8da6789d`; local `GLOW-WEB-HOST` `7df569a3` behind GitHub `sandbox`; live `/glow-gateway/` matches `index-hau-ky-candidate.php`; `/glow-gateway-4locks/` matches V2.1 `gateway_4locks_principal_sep.php` with `principals_configured: false`; no separate admin read-only endpoint).
  - Reconciled 2 `DEAD` jobs on `/glow-gateway/` (`receipt_seq` `11`, `12`, `attempts=5`, `2026-12-18`, no result) and 2 unwatched queues (`mcp-queue-sop` `15.0d`, `mcp-queue-v3b` `13.3d`).
  - All 3 isolated Hostinger PHP 8.3.38 staging drills **PASSED**: single-writer (`hk-worker-02` won, `hk-worker-01` null), restart recovery (`receipt_seqs: [1, 2]`), rollback (`0.223 ms`, `RPO=0`, `JOB-5812f83b45b13c42` SHA-256 intact). Disk dry-run: `83.0%` (`would_fire=True` at `80%`, no alert script present).
  - Committed `experiments/schema13-system-audit/GLOW_VIDEO_HOST_RECOVERY_AND_MAPPING_EVIDENCE.md` (SHA-256 `385e447d16d876d3969322f1e1c9514b0ab0b6a32f48f4b8ffe84fc8101ab14d`) + `LOGBOOK.md` only. `main` untouched (`df3ae5fb56abffff904aff95c2a113090a8d573f`). No self-scoring.

- **2026-12-21T15:33Z — Final Proof Package V2.1 (`HOLD — chờ Hya kiểm chứng`, `sandbox`)**:
  - **Item 1 (Isolated V2.1 Pinned Identities & 3-Role Verification)**: Provisioned `$HOME/.glow-gateway-4locks-principals.json` (`0o600`, outside webroot, file SHA-256 `e3ae6d04664440c4bb9ec0ffdfc0b296f9cd0fa141c7889f296bd17a5c2c002a`, rollback `rm -f $HOME/.glow-gateway-4locks-principals.json`). Full staging chain `JOB-0bc5b77b5883deeb` (`APR-71221f34faf4cd1d`, `RENDER_DISABLED=1`, `render_invocations=0`, `credit=0`) passed `approve→submit→poll→complete` (`200`). `/status` matrix: owner `200`, other proposer `403 STATUS_ACCESS_DENIED`, approver/worker `403 PRINCIPAL_SCOPE_DENIED`, missing cred `401 PRINCIPAL_AUTH_REQUIRED`, ID mismatch `403 PRINCIPAL_ID_MISMATCH`. Historical `JOB-5812f83b45b13c42` verified fail-closed (`403 STATUS_ACCESS_DENIED`, zero leak, live state byte-identical). Live `/glow-gateway/` rejected invalid-sig probe (`HTTP 401 BAD_SIGNATURE`, canonical `(seq, last_hash, jobs)` SHA-256 unchanged).
  - **Item 2 (`T0` + Post-`T0` WAL/Journal Recovery & Owners Reconciliation)**: Snapshot `T0` (`b1dc83ae…`) → post-`T0` completed job `JOB-58e64cdf2f842248` (`receipt_seq=2`, `receipt_hash=ad6f6335…`) → restore+replay **RTO to `/health` 200 = `131.35 ms`**, **RTO to owner `/status` 200 = `266.30 ms`**, **RPO = `0`**, post-recovery `/poll` `job: null`, replay `/submit` `200 duplicate: true` with exact same receipt, `0` duplicates. Reconciled live `DEAD` discrepancy (`seq 10` `COMPLETED` `HAU_KY_GET_PROJECT` w/ file; `seq 11` `DEAD` `HAU_KY_GET_PROJECT` `attempts=5`; `seq 12` `DEAD` `HAU_KY_PROPOSE` `attempts=5`) + 2 unwatched queues (`mcp-queue-sop` `15.0d`, `mcp-queue-v3b` `13.3d`) with owners `đề xuất chờ Bòo/Hya chốt`.
  - Committed `experiments/schema13-system-audit/GLOW_VIDEO_HOST_FINAL_PROOF_V21.md` + `LOGBOOK.md` only. Zero secrets/tokens/per-token hashes/customer IDs. `main` untouched (`df3ae5fb56abffff904aff95c2a113090a8d573f`). No self-scoring.

- **2026-12-21T15:45Z — No-Render Preflight Receipt V2.1 (`HOLD duyệt dựng — chờ Hya kiểm chứng`, `sandbox`)**:
  - Cross-checked Hostinger pins live (NO drift): `index.php` (`a7fe3fdcfa495b811058dd8f6c65d6a422b4f4a09592806a6779ca19d775fe15`), `principals.json` (`e3ae6d04664440c4bb9ec0ffdfc0b296f9cd0fa141c7889f296bd17a5c2c002a`, `0o600`), `iso_state.json` (`9f337662a891c0cc11b29f5df0d98e0c4895c998f7fed336df32cde5fdbb2474`, `0o600`).
  - Documented honest gaps in `/home/vernon/glow/hostinger-gateway/poller_hau_ky.py` (`d5097b6994750cc2660d36ed0a2f2b0616a9c85bf35b03919d0c392591557ee3`, `Python 3.14.4`) with NO refactoring: lacks `flock`, defaults to live `/glow-gateway`, lacks hardcoded `proj-d8701b44ad06`/single-`job_id` pin and `X-Glow-Principal-Token` support.
  - Verified exact historical post-`T0` `job_id` in commit `13568c0c4dfb2162d164d9e214d86c6b377503d5`: **`JOB-58e64cdf2f842248`** (`receipt_seq=2`, `ad6f6335b79aba59179b5efe54890f59f2acb16e485cd2a6f55b78ab12329b88`).
  - Committed structured receipt (`preflight-no-render-receipt-v21.json`), reproducible harness (`recovery_t0_wal_harness.py`), and `FRESH_RERUN` redacted log (`recovery_t0_wal_log.txt`: `JOB-5ae21acbda115c8a`, RTO `/health` `148.39 ms`, RTO owner `/status` `292.40 ms`, RPO `0`). Live probe rejected (`HTTP 401 BAD_SIGNATURE`), live canonical `(seq=13, total=13)` unchanged, `render_invocations=0`, `credit=0`, `main` untouched (`df3ae5fb56abffff904aff95c2a113090a8d573f`). No self-scoring.

- **2026-12-21T15:54Z — Isolated One-Shot Preflight Worker V2.1 (`HOLD duyệt dựng — chờ Hya kiểm chứng`, `sandbox`)**:
  - Created standalone isolated worker `experiments/schema13-system-audit/isolated-worker-v21/isolated_oneshot_worker_v21.py` (`04e79edd3371d4e4749ef79e7ea7a251a26dc432bbddbf36ba8422e0ff74967e`, `Python 3.14.4`, `RENDER_ENABLED=False` unconditionally) + locked config (`06d724298cbbe7c846ef5c792fb79ed0f42790952dfd1ae62e98fe33baae5fbe`, `/glow-gateway-4locks/`, `JOB-edf4b272bb4f19f8`, `proj-d8701b44ad06`, `credit_ceiling=0`, `hk-worker-01`).
  - Live `poller_hau_ky.py` untouched (BEFORE == AFTER == `d5097b6994750cc2660d36ed0a2f2b0616a9c85bf35b03919d0c392591557ee3`). Static scan clean (`0` live refs outside `DENY_PATH_MARKERS`).
  - `flock` concurrent test rejected (`exit 11`, `claims=0`); sequential 2nd run rejected (`exit 12`, `ONESHOT_ALREADY_CONSUMED`, `claims=0`); pre-claim gate matrix (`21`/`22`/`22`/`23`/`24`/`25`) + Hostinger V2.1 auth matrix (`401`/`403`/`403`/`200`) all passed. Live `/glow-gateway/` unchanged (`seq=13`, `11 COMPLETED`, `2 DEAD`, canonical SHA-256 `03e40639fc5de3ec4c69afb4b34ca892d11105c718c3d0fd65d5703acea7893d`).
  - Append-only `fsync` hash-chained journal verified (`seq=3`, replay skipped duplicate, clean verify `exit 0`, **1-byte tamper detected `exit 31`**). `render_invocations=0`, `credit=0`, `main` untouched (`df3ae5fb56abffff904aff95c2a113090a8d573f`). No self-scoring.

- **2026-12-21T16:06Z — Unified Isolated One-Shot Worker V2.1 (Real Render Path, `HOLD duyệt dựng — chờ Hya kiểm chứng`, `sandbox`)**:
  - Upgraded `isolated_oneshot_worker_v21.py` (`59eb209b3ee4c2576a1ee79a213d34ff6ddda4bca69884c171357ae29a6c9d6d`, stdlib only) to contain the **real** render path (`poll/claim -> render_preview_export on 127.0.0.1:8771 -> QC gate -> /complete -> fsync hash-chained journal`) + explicit `--mode preflight-no-render` / `--mode render-once` / `--mode recover-verify` / `--mode verify-journal`. CLI diff: `--mode` and `--job-id` only.
  - Executed real `--mode preflight-no-render` on Hostinger PHP 8.3.38 V2.1 staging (`JOB-d8e6ab7e8b75591f`, `render_invocations=0`, `credit=0`, stopped at `STOPPED_BEFORE_RENDER_PREFLIGHT`, `journal_seq=2`, `0e0698a9…`). Concurrent `flock` rejected (`exit 11`), sequential 2nd run rejected (`exit 12`), rejection matrix passed (`22`/`21`/`24`/`26`/`26`/`25`/`403`/`403`), 1-byte tamper detected (`exit 31`).
  - Recovery executed via the **worker's own `recover_verify_code_path()`**: `T0` (`3fe08ced…`) + WAL (`6f9e1f36…`) → `JOB-f32a7ee340f6cfd3` (`receipt_seq=2`, `7bc178f6…`), owner `200`, non-owner `403`, `/poll = null`, replay `duplicate=true`, `duplicate_receipt_count=0`, **RTO `/health` = `151.13 ms`**, **RTO owner `/status` = `294.64 ms`**, **RPO = `0`**.
  - Live `poller_hau_ky.py` byte-identical (`d5097b6994750cc2660d36ed0a2f2b0616a9c85bf35b03919d0c392591557ee3`), live `/glow-gateway/` unchanged (`seq=13`, `11 COMPLETED`, `2 DEAD`), `main` untouched (`df3ae5fb56abffff904aff95c2a113090a8d573f`). No self-scoring.

## 2026-12-21 — V2.1 Final Two Points Proof (Single Pinned SHA, NO Real Renders)
- Status: **`HOLD duyệt dựng — chờ Hya kiểm chứng`** (base `e6204863bb0000174bc1566fcb20921ccfc48987`, `main` untouched at `df3ae5fb56abffff904aff95c2a113090a8d573f`).
- Single final pinned SHA-256s: `isolated_oneshot_worker_v21.py` = `06c6fa84cba107828977e801020b54aba460c3fae5a0a4dc5ba8249491b4a77c`, `isolated_worker_config_v21.json` = `69a03caf51e6d59b915976592bd88fb5772811c4cba3c53f5cc08d66fd11ee2c`.
- Point 1 (single approval-bound job, durable `fsync` write-ahead intent, lost-response → `HOLD_UNCERTAIN` reconcile): extra job rejected before claim (`exit 41`); `stub_call_count` stayed `1 → 1 → 1` across drop (`exit 42`), restart `UNKNOWN` (`exit 42`), and definite `COMPLETED` reconcile (`exit 0`); journal verified `seq = 4`, `last_hash = 907f99ffc72c63ea102a8e743462ff0667dd414137b173ff0b0a79e91fa1d2fb`.
- Point 2 (post-recovery chain head alignment & next receipt continuity on Hostinger PHP 8.3.38 staging): `head_seq = journal_seq = state_seq = 1`, `last_hash = 78d0e3b27a719f2d2a5060092c9e0459185f904a759593f2aa69f82e31cc21e8`; next receipt `seq = 2`, `prev_hash = 78d0e3b27a719f2d2a5060092c9e0459185f904a759593f2aa69f82e31cc21e8`, `receipt_hash = 12d88966efe6e4aedd8a128ae023810f20353325fc44165a0fdc7fbb0af18567`; replay `duplicate = true` (same hash); owner `200`, non-owner `403`, `/poll` `null`.
- Live `/glow-gateway/` (`seq = 13`, `13` jobs, `11 COMPLETED`, `2 DEAD`, `03e40639fc5de3ec4c69afb4b34ca892d11105c718c3d0fd65d5703acea7893d`), isolated `state.json`, and live `poller_hau_ky.py` (`d5097b6994750cc2660d36ed0a2f2b0616a9c85bf35b03919d0c392591557ee3`) all byte-identical BEFORE == AFTER; `real_render_invocations = 0`, `credit = 0`.

## 2026-12-21 — V2.1 Integrated Candidate (Single SHA Set, Zero Real Renders)
- Status: **`Ứng viên tích hợp duy nhất — chờ Hya kiểm chứng và chấm (không tự chấm)`** (base `32e927297f1900c070f7807188a36aaaa9f35348`, `main` untouched at `df3ae5fb56abffff904aff95c2a113090a8d573f`).
- Single candidate SHA-256s: `gateway_v21_candidate.php` = `a7fe3fdcfa495b811058dd8f6c65d6a422b4f4a09592806a6779ca19d775fe15`, `worker_v21_candidate.py` = `bb6a2316883afcd1d496fac6ee5b9c658fa138d4126c872194b0598cc47ae973`, `config_v21_candidate.json` = `ffb8a6ce79328d3a28c44b383c91bc84666fdf3fbeaf561f5a4a06aac9df0512`.
- Part 1 (`claim → intent → fake render → lost-response/restart reconcile → QC → /complete`): `stub_render_calls` stayed `1 → 1 → 1`, `rc = [42, 42, 0]`, `receipt_seq = 1`, `receipt_hash = 71d8feefbbaacd809db3bebaba0c66266bc717bd2d190e16ce196241b94edef9`; owner `200`, non-owner `403`, replay `duplicate = true`.
- Part 2 (recovery & next receipt through candidate gateway endpoints): `chain_head_aligned = true` (`seq = 1`), next receipt `seq = 2`, `prev_hash = 71d8feefbbaacd809db3bebaba0c66266bc717bd2d190e16ce196241b94edef9`, `receipt_hash = 96a00e767977e3d2468e276084d4bcb6bc5f3adb9378ef1bf8b07c77756bd00b`, `duplicate_receipt_count = 0`, `/poll` `null`, owner `200`, non-owner `403`.
- Live `/glow-gateway/` (`seq = 13`, `13` jobs, `11 COMPLETED`, `2 DEAD`, `bf18ecb921961dd649b1426dbb0d92ba35ecb92dfa062d97dfeb28725dd613e5`) and live `poller_hau_ky.py` (`d5097b6994750cc2660d36ed0a2f2b0616a9c85bf35b03919d0c392591557ee3`) unchanged BEFORE == AFTER; `real_render_invocations = 0`, `credit = 0`.

## 2026-12-21 — V2.1 Two Focused Supplementary Proofs (Zero Real Renders)
- Status: **`HOLD dựng thật — chờ Hya kiểm chứng`** (base `3733c895a886b697a8c8fa7530d6ba4520958b9d`, `main` untouched at `df3ae5fb56abffff904aff95c2a113090a8d573f`).
- Exact pinned SHAs unchanged: `worker_v21_candidate.py` = `bb6a2316883afcd1d496fac6ee5b9c658fa138d4126c872194b0598cc47ae973`, `gateway_v21_candidate.php` = `a7fe3fdcfa495b811058dd8f6c65d6a422b4f4a09592806a6779ca19d775fe15`.
- Evidence 1: pinned `real_render_config_v21_isolated.json` (`9be8ef7479fccc462ca208697c780f0361fe64489083a322e6b2bbce32000f96`, `execution_enabled = false`, zero live paths); reconcile-only on `ATT-supp-e1-0001` ran with `render_calls_in_this_run = 0`, `rc = [42, 0]`.
- Evidence 2: post-`T0` receipt (`JOB-4d2508ecce0c2c55`, `seq = 2`) confirmed absent in `T0` snapshot (`false` by both `job_id` & `receipt_hash`), present after WAL replay (`HTTP 200`), and next receipt (`seq = 3`, `prev_hash = 0159fb912f2cc977cd46c56117879291e31256ccf973b003f3406de0cb6ca338`) chained cleanly with `duplicate_receipt_count = 0`.
- Live `/glow-gateway/` (`seq = 13`, `13` jobs, `11 COMPLETED`, `2 DEAD`; canon SHA rotated only from live cron heartbeat) & live `poller_hau_ky.py` (`d5097b6994750cc2660d36ed0a2f2b0616a9c85bf35b03919d0c392591557ee3`) untouched; `real_render_invocations = 0`, `credit = 0`.

## 2026-12-21 — Lệnh Đêm Của Bòo (Overnight Report, Plan B Executed)
- Base `sandbox` commit: `afc1e562be9512431a371b12a29f1489e8231771` (`main` untouched at `df3ae5fb56abffff904aff95c2a113090a8d573f`).
- Conductor ops skill `07-glow-conductor-ops-single.md` verified (`4122a30a1df1658b0fa835becf6b00301b412be9c8da8b4f89ff4fe11593f225`).
- Trio consensus on `afc1e562`: **`CHƯA ĐỒNG THUẬN`** (Hya chưa có verdict mới trên `afc1e562`; Kit chưa có sign-off mới trên `afc1e562`) → **Plan B executed**, `real_render_invocations = 0`, `credit = 0`.
- All 10 files in `integrated-candidate-v21/` verified byte-for-byte; noted prompt 63-char typo for `real_render_config_v21_isolated.json` (actual 64-char SHA-256 ends in `...000f96`).
- Live `poller_hau_ky.py` (`d5097b6994750cc2660d36ed0a2f2b0616a9c85bf35b03919d0c392591557ee3`), Hostinger `/glow-gateway-4locks/index.php` (`a7fe3fdcfa495b811058dd8f6c65d6a422b4f4a09592806a6779ca19d775fe15`), and live `/glow-gateway/` (`seq = 13`, `11 COMPLETED`, `2 DEAD`) untouched.
- Local Hậu Kỳ `127.0.0.1:8771` read-only check: `GET /` `HTTP 200`, `GET /health` `HTTP 403` (`BAD_TOKEN` — session-token-gated, up and listening).

## 2026-12-21 — Cập Nhật Lập Trường Geni (`ĐỒNG Ý CÓ ĐIỀU KIỆN`) & Geni Plan B
- Ghi nguyên văn lập trường **Geni**: `ĐỒNG Ý CÓ ĐIỀU KIỆN` — giữ `HOLD dựng thật` đến khi 2 bằng chứng bổ sung (`afc1e562be9512431a371b12a29f1489e8231771`) đóng và Hya chấm độc lập; chỉ tối đa 1 lượt render synthetic `0` credit khi đủ điều kiện & Trio đồng thuận; áp dụng **3-strike rotation rule**.
- Trio trên `afc1e562`: Bòo (đã phát lệnh đêm), Geni (`ĐỒNG Ý CÓ ĐIỀU KIỆN`), Hya (`CHƯA CHẤM ĐỘC LẬP` — verdict gần nhất trên `3733c895`: `TECHNICAL 93`, `QUALITY 78`, `HOLD dựng thật`), Kit (`CHƯA CÓ Ý KIẾN MỚI`).
- Đã thực thi **Geni Plan B**: đóng băng 3 SHA ứng viên (`bb6a2316...`, `a7fe3fdc...`, `9be8ef74...000f96`), kiểm tra `py_compile` cục bộ không render (`real_render_invocations = 0`, `credit = 0`), và bổ sung hồ sơ **`FACT / OPEN / BLOCKER`** vào `GLOW_OVERNIGHT_REPORT_20261221.md`.
- Không chạm live, không merge `main` (`df3ae5fb56abffff904aff95c2a113090a8d573f`), không hỏi Bòo ban đêm.

## 2026-12-22 08:00 (Asia/Saigon) — Báo Cáo Sáng & Đóng Băng (`HOLD phương án B`) [DOCS-ONLY]
- Base `sandbox` commit: `7ddf66e55cadc779278d6c2573b5f0062cca5bb8` (`main` untouched at `df3ae5fb56abffff904aff95c2a113090a8d573f`).
- **Hya verdict verbatim:** `HOLD phương án B`, `TECHNICAL 94`, `QUALITY 79` trên commit `afc1e562be9512431a371b12a29f1489e8231771`.
- **Geni verbatim:** `ĐỒNG Ý CÓ ĐIỀU KIỆN` (giữ `HOLD dựng thật` đến khi 2 bằng chứng bổ sung đóng & Hya xác nhận độc lập; Plan B; 3-strike rotation rule).
- **Kit:** chưa có sign-off mới trên `afc1e562`.
- **Frozen SHA read-only check:** `worker_v21_candidate.py` = `bb6a2316...`, `gateway_v21_candidate.php` = `a7fe3fdc...`, `real_render_config_v21_isolated.json` = `9be8ef74...000f96` (`execution_enabled = false`, 0 drift).
- **Trạng thái:** `ĐÓNG BĂNG — HOLD phương án B (real_render_invocations = 0, credit = 0)`, docs-only commit, không sửa code/config, không chạm live.

## 2026-12-22 — Ghi Nhận Sign-Off Của Kit Cho Hồ Sơ Đóng Băng Plan B [DOCS-ONLY]
- Base `sandbox` commit: `d83450027db69e655fd149eaa1bdef5afe1c5709` (`main` untouched at `df3ae5fb56abffff904aff95c2a113090a8d573f`).
- **Kit (nguyên văn):** đồng ý có điều kiện trên `afc1e562be9512431a371b12a29f1489e8231771` và **sign-off hồ sơ đóng băng Plan B tại commit `d83450027db69e655fd149eaa1bdef5afe1c5709`**. **Kit KHÔNG sign-off mở lại hay thực thi render.**
- Cập nhật `FACT / OPEN / BLOCKER` trong `GLOW_MORNING_REPORT_20261222_0800.md`: sign-off hồ sơ Plan B đã vào `FACT`; `OPEN` giữ rõ chưa ai sign-off mở lại/thực thi render; giữ nguyên `HOLD phương án B`, `execution_enabled = false`, `real_render_invocations = 0`, `credit = 0`.


### 2026-12-22 07:16 ICT — Hya Builder 8771: HOLD
Tái lập từ chối 8771 trên ứng viên `afc1e562`, 0 claim/0 dựng. Thiếu định danh/hợp đồng renderer cô lập; không sửa code hay mở cổng bằng đổi số. Bảng bất biến và bàn giao: [HYA-BUILDER-8771-20261222.md](experiments/schema13-system-audit/HYA-BUILDER-8771-20261222.md). Kit xác nhận/giao manifest cô lập, Hya làm ứng viên, Kit/Geni phúc kiểm cùng SHA; Plan B giữ đóng băng, không live/main/credit/dữ liệu khách.


### 2026-12-22 07:23 ICT — Hya verified fix4 API, HOLD
Exact ZIP 86a35583 and entrypoint 586cf5b9 rehashed. PID reported by Kit is the legacy instance; render lookup is RAM-only, with no caller attempt binding. Static checks 7/7 in both modes; zero renderer calls, zero claim, zero render. See [Hya report](experiments/schema13-system-audit/HYA-BUILDER-8771-20261222.md). Plan B unchanged.
