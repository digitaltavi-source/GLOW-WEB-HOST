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
