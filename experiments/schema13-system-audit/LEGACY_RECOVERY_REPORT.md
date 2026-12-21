# Legacy Hậu Kỳ Recovery & Queue Reconciliation Report

- **Date (UTC):** 2026-12-21
- **Host:** `vernon-MS-7E24` (`Linux 7.0.0-48-generic #48-Ubuntu`)
- **Repo / Branch:** `digitaltavi-source/GLOW-WEB-HOST` `sandbox` (base `5a840398549d6f67db0dbaac7c492ae72272571b`)
- **Protected Branch:** `main` untouched at `df3ae5fb56abffff904aff95c2a113090a8d573f`
- **Scope:** Operational recovery and read-only reconciliation only. Zero code changes (`src/`, `tests/`, `dist/`, `.py`, `.ts` untouched), zero real customer data touched, zero credits spent.
- **Audit Note:** **No self-scoring** (`SELF_REVIEW != INDEPENDENT_AUDIT`). Ready for Hya verification via Kit.

## 1. Root Cause & Restoration of Hậu Kỳ (`127.0.0.1:8771`)

### Root Cause
- The legacy Hậu Kỳ service is `/home/vernon/glow-hau-ky-fix4-20261218/work/app/g1_app.py` (invoked by `chay.sh` via `exec python3 -B app/g1_app.py`, previously PID `582669` on Dec 18 13:23).
- No systemd user unit exists for port `8771` in `~/.config/systemd/user/` (only `antigravity-cdp.service`, `glow-3d-studio-gateway.service`, `glow-auto.service`, `glow-fcitx5-wake-heal.service`, `glow-llama-swap.service`, `glow-orphan-reaper.service`, `glow-pc-guardian-bridge.service`, `glow-usb-automount.service`, `glow-workstation-doctor.service`, `glow-workstation-portal.service`).
- Host last booted at `2026-12-20 21:42:49` (`uptime -s`). Because the service was started manually without a systemd unit, it did not restart after reboot.

### Restoration Action & Verification
- Started the exact existing command from `/home/vernon/glow-hau-ky-fix4-20261218/work` (no new scripts, no code edits):
  `nohup setsid python3 -B app/g1_app.py > /tmp/g1_app_8771.log 2>&1 < /dev/null &`
- **Listening socket (`ss -tlnp`):** `LISTEN 0 5 127.0.0.1:8771 0.0.0.0:* users:(("python3",pid=572425,fd=3))`
- **Backend HTTP check:**
  - `GET http://127.0.0.1:8771/` -> `http_code=200`, `time_total=0.000627s`, `size=27432`, title `GLOW Hậu Kỳ G2 — Lõi hợp nhất`
  - `GET http://127.0.0.1:8771/api/projects` (no token) -> `http_code=403`, `BAD_TOKEN` (`0.000633s`, fail-closed)
  - `GET http://127.0.0.1:8771/api/mcp/status` (no token) -> `http_code=403`, `BAD_TOKEN` (`0.000592s`, fail-closed)
- **Hostinger Gateway health:** `GET https://peachpuff-frog-205135.hostingersite.com/glow-gateway/health` -> `http_code=200`, `time_total=0.368871s`:
  `{"ok":true,"contract_version":"glow-staging-1.0.0","factories":["v2","v3","hau-ky"],"mode":"HOSTINGER_DURABLE_DRY_RUN","credit":0,"secret_configured":true,"state_writable":true,"pollers":{"hau-ky":{"age_sec":13,"alive":true,"hau_ky_ok":true,"green":true}}}`
- **Poller cycle (`poller_hau_ky.py --once` + cron):**
  - Manual cycle: `[["heartbeat", 200, true]]` (NO `hau_ky_down_skip_poll`)
  - Subsequent automatic cron entry in `/home/vernon/glow/hostinger-gateway/poller_hau_ky.log`: `[["heartbeat", 200, true]]`

## 2. Stuck `mcp-queue-v2` Job Reconciliation (Read-Only HOLD)

- **Job ID:** `JOB-V2-2026-12-13-W2-09B-B3-PHA-B-UNLOCK`
- **Title:** `B3 PHA B sua code that - Kit audit duyet cong Pha A`
- **Status:** `claimed` (created `2026-12-13T08:42:24Z`, claimed `2026-12-13T08:50:47Z`, `result: null`)
- **Quarantine & Disposition (verified in `/home/vernon/glow/mcp-queue-v2/jobs.json`):**
  - `disposition`: `BLOCKED_REQUIRES_RECONCILIATION`
  - `quarantine`: `true` (`quarantine_at: 2026-12-14T05:49:49Z`, `quarantine_reaffirmed_at: 2026-12-14T14:25:55Z`)
  - `disposition_by`: `kit-quarantine3-disposition-2026-12-14`
  - `fencing_token`: `5` (bumped `4 -> 5`)
  - `disposition_owner`: `Kit (dieu phoi V2); patch-holder confirmation via main session / Builder GPT Project V2 channel`
- **Evidence of side effects outside queue (per `disposition_note`):**
  - `pre_edit_snapshot 2026-12-13T09:38:45Z`
  - `ap-patch/app05 v3.2 evidence newest 2026-12-13T16:44:13Z` in `w2-09b` tree
  - Worker/patch holder and current effect are `UNKNOWN` (`TIMEOUT != NO_EFFECT`).
- **Action taken:** **HOLD as `BLOCKED_REQUIRES_RECONCILIATION`**. Not resent, not re-run, not reset to pending, not overwritten, and not marked done/failed.

## 3. `queue_watcher.py` Queue Coverage

- `QUEUES` dict in `/home/vernon/glow/queue_watcher.py` (lines 63–71) watches 4 queues:
  - `v2`: `mcp-queue-v2` (pane `v2`, needles `["f57b4672", "builder v2"]`)
  - `v3`: `mcp-queue-v3` (pane `v3`, needles `["96694ddf", "builder v3", "buider v3"]`)
  - `auto`: `mcp-queue-auto` (pane `auto`, needles `["9b678a8e", "builder auto"]`)
  - `web`: `mcp-queue-web` (pane `web`, needles `["72e1e8cf", "builder web"]`)
- **Excluded queues (observed read-only; no edit to `queue_watcher.py`):**
  - `mcp-queue-sop`: `{"version": 1, "jobs": []}` (0 jobs).
  - `mcp-queue-v3b`: legacy Builder 2 queue (sample job `JOB-V3B-2026-12-08-G4`, 2/2 `done`, mtime `2026-12-08`).
  - No explicit exclusion comment for `sop` or `v3b` appears in `queue_watcher.py` lines 1–95 (status of formal retirement is unverified beyond observed inactivity).

## 4. Synthetic 0-Credit Hậu Kỳ E2E Job on Restored `127.0.0.1:8771`

- **Pre-existing project untouched:** `proj-5c839a280506` (`Buoc 5 Studio - nghiem thu dau song 18-12-2026`).
- **Synthetic project:** `proj-d8701b44ad06` (`SYNTHETIC-RECOVERY-TEST-0CREDIT`, initial `revision: 0`).
- **Input sample:** `/home/vernon/glow-hau-ky-fix4-20261218/work/samples/sample-talk.mp4` (`186,125` bytes, SHA256 `43481090e4b67246ebc357c4dedaf0552bacb5c06906de14e0c392c8cd4950c1`) -> `media-3daaccbc3fe6`, `17000 ms`, `revision: 1`.
- **Stage 1 — Intake / claimed marker:**
  - `POST /api/projects/proj-d8701b44ad06/render` (`expected_revision: 1`) -> `HTTP 202` `{"job_id": "render-2b207ef59751", "status": "running", "progress": 0.0}`
- **Stage 2 — Output artifacts & QC pass (`status: done`, `elapsed: 3.06s`, `error: null`):**
  - `preview.mp4`: `360x640`, `30 fps`, `h264`/`aac`, `17.0s`, `256,137` bytes, SHA256 `87c65a50ee4a7dc9b50f0c1831beb7c07b23e18e103cd49fd6aa9e41faef557a`
  - `export.mp4`: `720x1280`, `30 fps`, `h264`/`aac`, `17.0s`, `279,998` bytes, SHA256 `8978ce306247321d08189f51132ec05c1861ad026c286e69e1bf78362236984b`
  - Parity QC: `same_plan_hash: true`, `duration_diff_s: 0.0`, `preview_frames: 510`, `export_frames: 510`, `frame_diff: 0`, `ssim: 0.999203`, `pass: true`, `warnings: []`, `text_qc_warnings: []`
- **Stage 3 — Traceable receipt (`render-meta.json`):**
  - Path: `g1-data/renders/proj-d8701b44ad06/render-meta.json`
  - Size: `129` bytes, SHA256 `23481e709baef260ef510147af8c03c123647d89b2e9c7fccc0db9940652c06f`
  - Content: `{"revision": 1, "plan_hash": "a954ae75f125d6da5d8e5c6c5e3c444d6a22578fe3a8faf282efbd76124cfab7", "job_id": "render-2b207ef59751"}`

## 5. Operational Follow-Up Note (No Code Edited)
- Port `8771` still lacks a systemd user unit, so it will stop again on the next reboot unless Bòo approves adding a unit in a future step.
- Note `CSRF` protection on `127.0.0.1:8771` properly blocked missing `Origin` (`403 BAD_ORIGIN`).
