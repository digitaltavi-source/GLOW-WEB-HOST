# Hậu Kỳ 4 Safety Locks — Isolated Sandbox Implementation & Self-Test Report

- **Date (UTC):** 2026-12-21
- **Host:** `vernon-MS-7E24` (`Linux 7.0.0-48-generic #48-Ubuntu`)
- **Repo / Branch:** `digitaltavi-source/GLOW-WEB-HOST` `sandbox` (base `d062cfc744bbff974e2501a0566b67faf119135e`)
- **Protected Branch:** `main` untouched at `df3ae5fb56abffff904aff95c2a113090a8d573f`
- **Status:** **`SAFE HOLD — SANDBOX 4-LOCK IMPLEMENTATION & SELF-TESTS PASS; LIVE EXTERNAL HOSTINGER DEPLOYMENT NOT EXECUTED (OUTSIDE SANDBOX)`**
- **Audit Note:** **No self-scoring** (`SELF_REVIEW != INDEPENDENT_AUDIT`). Ready for Hya verification & scoring via Kit.

## 1. Deployment Boundary Decision (Why Live External Gateway Was Not Modified)
- Live external Hostinger gateway (`https://peachpuff-frog-205135.hostingersite.com/glow-gateway`), live poller files (`/home/vernon/glow/hostinger-gateway/`), live Hậu Kỳ files (`/home/vernon/glow-hau-ky-fix4-20261218/work/`), and `~/.glow-hau-ky-mcp-tokens` sit **outside sandbox scope**.
- Per hard rules: no live production files were overwritten, no `127.0.0.1:8771` substitution was performed, no customer data (`proj-5c839a280506`) was touched, no credits were spent, and no secrets/tokens were printed or committed.
- All 4 locks were implemented and self-tested in an isolated sandbox directory: `experiments/schema13-system-audit/hau-ky-4locks-sandbox/`.
- Note: `php` CLI is not installed on `vernon-MS-7E24` (`php: command not found`), so `gateway_4locks_patch.php` is provided as a standalone static delta for Trio review/deployment; the full Python 4-lock harness + real `ffmpeg` `render_preview_export` executed live.

## 2. Sandbox Files Added (Zero Changes to `src/`, `tests/`, `dist/`, `.ts`)
- `experiments/schema13-system-audit/hau-ky-4locks-sandbox/gateway_4locks_patch.php` — PHP delta for Hostinger gateway (`HAU_KY_ALLOWED_PROJECTS`, `assert_zero_credit`, `assert_video_qc_pass`).
- `experiments/schema13-system-audit/hau-ky-4locks-sandbox/hau_ky_4locks_sandbox.py` — enforces all 4 locks across `propose -> approve -> render -> QC -> complete -> status`.
- `experiments/schema13-system-audit/hau-ky-4locks-sandbox/test_4locks_sandbox.py` — 5 self-tests covering negative cases + 1 real isolated 0-credit `ffmpeg` render + replay/idempotency.

## 3. 4-Lock Self-Test Proof (`python3 -B test_4locks_sandbox.py` -> `EXIT_CODE=0`, `5/5 ok` in `2.692s`)
1. **Lock #1 (Allowlist fake project ONLY):** `test_01_allowlist_blocks_customer_and_unlisted` — `proj-5c839a280506` and `proj-unlisted-999` both rejected with `PROJECT_NOT_ALLOWLISTED`, `render_count == 0`.
2. **Lock #2 (Hard-locked `credit === 0`):** `test_02_nonzero_credit_blocked` — `1`, `-1`, `0.0`, `True`, `"0"` all rejected with `CREDIT_NOT_ALLOWED`, `render_count == 0`.
3. **Lock #3 (Video QC PASS gate before `/complete`):** `test_03_qc_gate_blocks_missing_or_failed_qc` — missing QC, `pass: false`, `same_plan_hash: false`, `frame_diff: 1`, `ssim: None`, and malformed artifact SHA256 all rejected with HTTP `422`.
4. **Lock #4 (Separate `approve` principal + binding + single-use + TTL):** `test_04_separation_of_duties_and_approval_bindings` — `propose`/`read`/`factory` tokens cannot approve (`FORBIDDEN_SCOPE`); same principal holding `propose`+`approve` blocked (`SEPARATION_OF_DUTIES`); expired TTL (`APPROVAL_INVALID`) and wrong revision (`APPROVAL_MISMATCH`) blocked; `render_count == 0`.

## 4. Isolated Real 0-Credit Render + Duplicate/Replay Proof (`test_05_single_real_0credit_render_qc_receipt_and_replay`)
Executed real `render_preview_export` from `/home/vernon/glow-hau-ky-fix4-20261218/work/app/render_engine.py` on a copied `samples/sample-talk.mp4` inside an ephemeral `/tmp/hk-4locks-*` directory (zero writes to live `g1-data`):
- **Job ID:** `JOB-b3d04d065c80b565`
- **Cost:** `credit: 0`
- **Render count:** **`1`** (before AND after duplicate/replay send AND after reuse attack)
- **Video QC PASS:** `{"pass": true, "same_plan_hash": true, "frame_diff": 0, "ssim": 0.999203}`
- **Artifacts:**
  - `preview_sha256`: `87c65a50ee4a7dc9b50f0c1831beb7c07b23e18e103cd49fd6aa9e41faef557a`
  - `export_sha256`: `8978ce306247321d08189f51132ec05c1861ad026c286e69e1bf78362236984b`
- **Receipt SHA-256 (verified via `/status` decode):** `f1131c7dfd67ed5d2978c96aac9162cdc3125526849977ac07c9766c763fb27b`
- **Duplicate/replay send (same `idempotency_key` + original approval):** `replayed: true`, `replay_same_job_id: true`, `replay_same_receipt_sha: true`, `render_count: 1`.
- **Reused approval token with different `idempotency_key`:** rejected with `APPROVAL_INVALID`, `render_count: 1`.

## 5. Exact Blocker for Live External Hostinger E2E
Before running the 1 fake 0-credit render job **through the live external Hostinger gateway**, Bòo/Trio must authorize deploying:
1. `gateway_4locks_patch.php` checks into the live Hostinger gateway (`php -l` verified on Hostinger PHP 8.3).
2. A separate live `approve`-scoped token in `~/.glow-hau-ky-mcp-tokens` (distinct from `propose`, `read`, `factory`).
3. Wiring `render_preview_export` + QC verification into the live `poller_hau_ky.py` / `mcp_server.py` `HAU_KY_FACTORY_SUBMIT` execution path.

## 6. External Hostinger Candidate-Route Deployment Check (2026-12-21, Base `649ecedf425c083c375769a50705caefe40c93e6`)

- **Distinction (explicit):** Earlier job `JOB-b3d04d065c80b565` (Section 4 above) was an **isolated local `/tmp/` self-test job — NOT an external Hostinger gateway job**.
- **External-gateway deployment verdict:** **`SAFE HOLD — HOSTINGER SSH TARGET / REMOTE PATH MISSING (STEP 1 BLOCKED)`**
- **Exact measured evidence on `vernon-MS-7E24`:**
  - SSH key files present: `~/.ssh/hostinger_glow` (`411` bytes, contents redacted), `~/.ssh/hostinger_glow.pub` (`glow-hostinger-linux`).
  - `known_hosts` contains `[195.35.62.38]:65002` and `[45.130.228.180]:65002`.
  - **Missing:** `~/.ssh/config` does not exist (`No such file or directory`), and no SSH username, remote Hostinger document-root path, or deploy script exists in `/home/vernon/glow/hostinger-gateway/` or `/home/vernon/glow/step5-f123-20261218/`.
  - **Local PHP CLI:** `php: command not found` on `vernon-MS-7E24`, so PHP 8.3 `php -l` syntax verification cannot run locally prior to upload.
- **Atomic safety hold:** Because Step 1 (Hostinger backup + `php -l` + isolated candidate route deploy) cannot be executed without the exact SSH target/remote path, Steps 2 (live `~/.glow-hau-ky-mcp-tokens`) and 3 (live `poller_hau_ky.py`/`mcp_server.py`) were **NOT** partially mutated, and **0 new external-gateway render jobs were submitted** (no direct `127.0.0.1:8771` substitution, `proj-5c839a280506` untouched, `0` credits spent, `0` secrets leaked).
- **Exact input needed from Bòo / Kit to resume immediately:**
  1. Exact Hostinger SSH target (`<user>@<host> -p 65002`) matching `~/.ssh/hostinger_glow`.
  2. Exact remote path for the isolated candidate gateway route on Hostinger (e.g., `.../public_html/glow-gateway-sandbox/` or exact path of `glow-gateway/`).
- **Audit Note:** **No self-scoring** (`SELF_REVIEW != INDEPENDENT_AUDIT`). Ready for Hya verification via Kit.


---

## 9. Live External 4-Lock Isolated Route Deployment & Single E2E Verification (2026-12-21)

> **Self-review note**: `SELF_REVIEW != INDEPENDENT_AUDIT`. NO self-scoring — awaiting independent verification and scoring by Hya via Kit.

### 9.1 Explicit Distinction of Jobs (Never Conflated)
- **`JOB-b3d04d065c80b565`** (commit `649ecedf425c083c375769a50705caefe40c93e6`): Isolated local `/tmp/` self-test job — **NOT** an external-gateway job.
- **`JOB-b2f017dda828c257`** (commit `44519eb717bb7a185b2a5181a6cfb07da66f9824`): Single synthetic 0-credit external-gateway **`HAU_KY_PROPOSE`** job on the existing live route `/glow-gateway/` (cron `poller_hau_ky.log` L3105 `COMPLETED`, receipt SHA-256 `189b258a49d048f1d3a78d0476a8c20589ee8b2660a46bdec4c33faa4c53163a`).
- **`JOB-5812f83b45b13c42`** (this run, **NEW**): **EXACTLY ONE** synthetic 0-credit **`HAU_KY_FACTORY_RENDER`** job submitted through the **external Hostinger 4-lock isolated route** `https://peachpuff-frog-205135.hostingersite.com/glow-gateway-4locks/`.

### 9.2 Existing Live Route Status (`/glow-gateway/` — Untouched)
- `GET https://peachpuff-frog-205135.hostingersite.com/glow-gateway/health` → `HTTP 200`, `mode: HOSTINGER_DURABLE_DRY_RUN`, `credit: 0`, `pollers.hau-ky: {age_sec: 47, alive: true, hau_ky_ok: true, green: true}`.
- `/home/vernon/glow/hostinger-gateway/poller_hau_ky.log` tail: continuous `[["heartbeat", 200, true]]`.
- Live `/public_html/glow-gateway/index.php` (`15644` bytes) and `.htaccess` (`139` bytes) were **NOT overwritten**.

### 9.3 Hostinger Deployment, Backup, Rollback & PHP 8.3 Lint
- **SSH target (verified from 4 corroborating read-only traces)**: `u657408691@195.35.62.38 -p 65002 -i ~/.ssh/hostinger_glow` (remote host `sg-nme-web545.main-hosting.eu`). Note: `45.130.228.180:65002` rejected `hostinger_glow` (`Permission denied`).
- **Backup path (created before deploy)**: `$HOME/backups/glow-gateway-20261221/` (`index.php` `15644` bytes, `.htaccess` `139` bytes).
- **Isolated candidate route deployed**: `/home/u657408691/domains/peachpuff-frog-205135.hostingersite.com/public_html/glow-gateway-4locks/` (state dir `$HOME/.glow-gateway-4locks-state`, reusing `$HOME/.glow-gateway-secret` read-only, zero secrets printed).
- **Rollback command**: `rm -rf $HOME/domains/peachpuff-frog-205135.hostingersite.com/public_html/glow-gateway-4locks $HOME/.glow-gateway-4locks-state` (live `/glow-gateway/` untouched).
- **Deployed `index.php` SHA-256**: `0bfb64c4fdb5a5eaa346f40a69bcacefef604a70badbcf830193cc96cd95999f`.
- **PHP lint on Hostinger**: `PHP 8.3.38 (cli) (built: Dec 15 2026 00:00:00) (NTS)` → `No syntax errors detected`.
- **Health check**: `GET /glow-gateway-4locks/health` → `HTTP 200`, `locks: {allowlist: true, zero_credit: true, qc_gate: true, separate_approve: true}`, `allowlist: ["proj-d8701b44ad06"]`, `credit: 0`.
- **Isolated 4-role local token file**: `~/.glow-hau-ky-mcp-tokens-4locks` (`chmod 0o600`, 4 distinct random tokens; zero values printed; live `~/.glow-hau-ky-mcp-tokens` untouched).

### 9.4 Mandatory Pre-Run Block Checks (0 Renders Produced)
| Check | Target | Result |
|---|---|---|
| Customer project blocked | `proj-5c839a280506` via `POST /submit` | `HTTP 403 PROJECT_NOT_ALLOWLISTED` |
| Unlisted project blocked | `proj-unlisted-999` via `POST /submit` | `HTTP 403 PROJECT_NOT_ALLOWLISTED` |
| Non-zero credit blocked | `credit_ceiling: 1` via `POST /submit` | `HTTP 403 CREDIT_NOT_ALLOWED` |
| Missing approval token | `HAU_KY_FACTORY_RENDER` without `approval_token` | `HTTP 403 APPROVAL_REQUIRED` |
| Proposer self-approval | Local separation-of-duties guard | Blocked (`SEPARATION_OF_DUTIES`, `0` renders) |
| Bad QC on `/complete` | Failing QC payload on claimed `JOB-5812f83b45b13c42` | `HTTP 422 QC_GATE_FAILED`, status stayed `CLAIMED` |

### 9.5 Single End-to-End External 4-Lock Render Job (`JOB-5812f83b45b13c42`)
- **`idempotency_key`**: `hk4l-ext-e2e-20261221135327`
- **Hop 1 (`POST /glow-gateway-4locks/submit`)**: `HTTP 200`, `job_id: JOB-5812f83b45b13c42`, `status: PENDING`, `receipt_seq: 1`, `receipt_hash: 5b1519d60c17526f05fdfeda402ec7a1f5e145178305809390ad542ff7e24dd6`, `duplicate: false`, `credit: 0`.
- **Hop 2 (`POST /glow-gateway-4locks/poll`)**: `HTTP 200`, claimed `JOB-5812f83b45b13c42` (`HAU_KY_FACTORY_RENDER`, `receipt_seq: 1`).
- **Hop 3 (Local `render_preview_export` in isolated `/tmp/hk4l_render_out`)**: `render_count = 1`, `plan_hash: a954ae75f125d6da5d8e5c6c5e3c444d6a22578fe3a8faf282efbd76124cfab7`, **QC PASS** (`pass: true`, `same_plan_hash: true`, `preview_frames: 510`, `export_frames: 510`, `frame_diff: 0`, `duration_diff_s: 0.0`, `duration_diff_frames: 0.0`, `ssim: 0.999203`).
  - `preview.mp4`: `256137` bytes, SHA-256 `87c65a50ee4a7dc9b50f0c1831beb7c07b23e18e103cd49fd6aa9e41faef557a`
  - `export.mp4`: `279998` bytes, SHA-256 `8978ce306247321d08189f51132ec05c1861ad026c286e69e1bf78362236984b`
- **Hop 4 (`POST /glow-gateway-4locks/complete`)**: `HTTP 200`, `status: COMPLETED`, `duplicate: false`, `credit: 0`, `receipt_sha256: c7fa6f89747249c86222c9ce0393a62d778c5d9726d990a0e0ac7b476600332c` (`622` bytes).
- **Hop 5 (Sender `POST /glow-gateway-4locks/status`)**: `HTTP 200`, `status: COMPLETED`, `completed_at: 2026-12-21T13:53:31+00:00`, `credit: 0`, `qc_pass: true`, `file_sha256_match: true`.
- **Hop 6 (Duplicate/replay `POST /glow-gateway-4locks/submit`)**: `HTTP 200`, `duplicate: true`, `job_id: JOB-5812f83b45b13c42`, `status: COMPLETED`, `receipt_hash_match: true`, `receipt_sha256_match: true`, **`render_count_after_replay: 1`**.

### 9.6 Safety Invariants Preserved
- `proj-5c839a280506` (customer project): untouched (blocked `403` at gateway).
- Live `/glow-gateway/` route: untouched.
- Live `main` branch: `df3ae5fb56abffff904aff95c2a113090a8d573f` (untouched).
- Secrets/tokens: zero leaked.
- Render credits spent: `0`.
- **Scope caveat**: The 4-lock gateway is proven on the isolated external route `/glow-gateway-4locks/`; promoting those 4 locks into the existing live `/glow-gateway/` route and wiring `poller_hau_ky.py` to it remains a separate explicit decision for Bòo/Hya.


---

## 10. Read-Only Hold Evidence Addendum for Hya Re-Audit (2026-12-21)

> **Status**: `HOLD — chờ Hya kiểm lại` (`SELF_REVIEW != INDEPENDENT_AUDIT`, no self-scoring).
> **Strict read-only**: Zero re-renders, zero new jobs, zero duplicate/rejected calls re-sent. Extracted directly from Hostinger `$HOME/.glow-gateway-4locks-state/state.json` (`2277` bytes, `seq: 1`, `total_jobs: 1`).

- **Raw receipt file (byte-for-byte, secret-clean, `622` bytes, UTF-8)**: `experiments/schema13-system-audit/evidence/receipt-JOB-5812f83b45b13c42.json`
  - Verified SHA-256: `c7fa6f89747249c86222c9ce0393a62d778c5d9726d990a0e0ac7b476600332c` (matches expected `c7fa6f89747249c86222c9ce0393a62d778c5d9726d990a0e0ac7b476600332c`).
  - Independent re-hash command: `sha256sum experiments/schema13-system-audit/evidence/receipt-JOB-5812f83b45b13c42.json`.
- **Redacted state, chronological trace, 3-actor gap & 7-case counter table**: `experiments/schema13-system-audit/evidence/JOB-5812f83b45b13c42-redacted-state-and-log.md` (SHA-256: `6712ca10f8ecf72f851397025a7f1492f41ecb8446c2239902d74588776a5e58`).
- **Direct Hostinger state timestamps (UTC)**: `created_at: 2026-12-21T13:53:27+00:00`, `claimed_at: 2026-12-21T13:53:27+00:00`, `completed_at: 2026-12-21T13:53:31+00:00`. Hostinger HTTP access log dirs (`$HOME/logs`, `$HOME/domains/peachpuff-frog-205135.hostingersite.com/logs`) do not exist (`NO_DIR`).
- **Honest 3-actor gap**: `proposer` and `approver` principal IDs are `missing/not recorded at runtime` on the gateway server (server validates shared HMAC + `approval_token` length `8..200` only; `approver != proposer` was enforced only in client driver). `worker/poller` sent `poller_id: vernon-ms-7e24-4locks-e2e` on `/poll`, not persisted in `state.json`.


---

## 11. Server-Side Principal Separation & Strict Approval Binding (`sandbox` v2, 2026-12-21)

> **Status**: `HOLD — chờ Hya kiểm lại` (`SELF_REVIEW != INDEPENDENT_AUDIT`, no self-scoring).

- **Source file committed**: `experiments/schema13-system-audit/hau-ky-4locks-sandbox/gateway_4locks_principal_sep.php` (SHA-256: `f75476f807aba6d4a504ce588cffe1b10269fff31070b21c44ac2d5ef78c36c9`, byte-identical to deployed `/glow-gateway-4locks/index.php`).
- **Staging proof file**: `experiments/schema13-system-audit/evidence/principal-separation-staging-proof.md` (SHA-256: `0b9121a25df25ef50fd886038be7dcc737f36beba08024da3a7942c844953434`).
- **Backup & rollback**: `$HOME/backups/glow-gateway-4locks-pre-psep-20261221/` (`state.json` SHA-256 `9f337662a891c0cc11b29f5df0d98e0c4895c998f7fed336df32cde5fdbb2474`).
- **PHP 8.3.38 lint**: `No syntax errors detected`.
- **Staging verification (isolated `php-cgi`, `RENDER_DISABLED=1`, `render_invocations=0`)**: **10/10 passed** — 1 allow case (`hk-proposer-01` != `hk-approver-01` != `hk-worker-01`, `JOB-7d4c75028b0ab77e`, `APR-cc0a6ba4eb1e85f6`, `used: true`) + 9 reject cases (missing credential `401`, wrong scope `403`, client ID mismatch `403`, `proposer==approver` `403`, wrong `plan_hash` `403`, expired approval `403`, reused approval `403`, `proposer==worker` `403`, `approver==worker` `403`). Secret check: `CLEAN_ZERO_TOKENS_ZERO_HASHES_ZERO_SECRETS`.
- **Post-test reconciliation**: `$HOME/.glow-gateway-4locks-state/state.json` SHA-256 unchanged (`9f337662a891c0cc11b29f5df0d98e0c4895c998f7fed336df32cde5fdbb2474`), `JOB-5812f83b45b13c42` receipt SHA-256 unchanged (`c7fa6f89747249c86222c9ce0393a62d778c5d9726d990a0e0ac7b476600332c`), live `/glow-gateway/` untouched (`HTTP 200`, `age_sec=40`), `main` untouched (`df3ae5fb56abffff904aff95c2a113090a8d573f`).


---

## 12. V2.1 Sender-Bound `/status`, Replay Isolation & Full Staging Chain (2026-12-21)

> **Status**: `HOLD — chờ Hya kiểm lại` (`SELF_REVIEW != INDEPENDENT_AUDIT`, no self-scoring).

- **Updated PHP source**: `experiments/schema13-system-audit/hau-ky-4locks-sandbox/gateway_4locks_principal_sep.php` (SHA-256: `a7fe3fdcfa495b811058dd8f6c65d6a422b4f4a09592806a6779ca19d775fe15`, byte-identical to deployed `/glow-gateway-4locks/index.php`).
- **Evidence report**: `experiments/schema13-system-audit/evidence/v2-chain-and-status-auth-proof.md` (SHA-256: `f2c66d0c12ca9d0ee8e29edd2601f631990c6fe1319b8db75beca17b9548f045`).
- **Staging receipt JSON (secret-clean, `548` B)**: `experiments/schema13-system-audit/evidence/staging-v2-receipt-JOB-7ca6c0fe84bd6b29.json` (SHA-256: `c923e60a7dc75b14ed67b68010275b463179d8b206cd51e9f1dd78b22f21c122`).
- **Backup & rollback**: `$HOME/backups/glow-gateway-4locks-pre-v21-20261221/` (`index.php` SHA-256 `f75476f807aba6d4a504ce588cffe1b10269fff31070b21c44ac2d5ef78c36c9`, `state.json` `9f337662a891c0cc11b29f5df0d98e0c4895c998f7fed336df32cde5fdbb2474`).
- **Staging verification**: **14/14 steps passed** (`RENDER_DISABLED=1`, `render_invocations=0`, `CLEAN_ZERO_TOKENS_ZERO_HASHES_ZERO_SECRETS`) — full chain `approve → submit → poll → QC fail (422) → complete stub QC pass → status owner (200) → 5 status rejects (zero leak) → owner replay (200 duplicate=true) → other proposer replay (403 IDEMPOTENCY_OWNER_MISMATCH) → tampered replay (409 IDEMPOTENCY_CONFLICT)`.
- **Post-test reconciliation**: `JOB-5812f83b45b13c42` state (`9f337662a891c0cc11b29f5df0d98e0c4895c998f7fed336df32cde5fdbb2474`), receipt (`c7fa6f89747249c86222c9ce0393a62d778c5d9726d990a0e0ac7b476600332c`), and `TOTAL_JOBS: 1` untouched; live `/glow-gateway/` untouched (`HTTP 200`, `age_sec=52`); `main` untouched (`df3ae5fb56abffff904aff95c2a113090a8d573f`).
