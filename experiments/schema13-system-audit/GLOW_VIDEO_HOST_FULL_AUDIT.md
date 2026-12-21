# GLOW Video Host — Comprehensive Read-Only System Audit

> **Audit timestamp**: `2026-12-21T15:05:22Z` (UTC)
> **Mode**: Strictly **READ-ONLY** — zero code/config/state edits, zero route switches, zero `submit`/`approve`/`claim`/`complete`/`poll`, zero renders, zero credits, zero restarts, zero cleanup of existing files, zero `main` merges.
> **Self-review note**: `SELF_REVIEW != INDEPENDENT_AUDIT`. **NO self-scoring**. Unmeasured items are explicitly marked `chưa đo (unmeasured)`. Customer data reported in aggregate counts/statuses only (zero customer IDs/names/payloads). All secrets/tokens/signatures redacted.

---

## Opening Direct Answers

### (a) Have we thoroughly inspected GLOW video host before this audit?
- **NO — not thoroughly end-to-end.** Before this audit, almost all recent hardening & E2E verification focused on **`GLOW-WEB-HOST` (`sandbox`)** and the isolated **`/glow-gateway-4locks/`** route — **NOT** **`GLOW-VIDEO-HOST`** itself:
  - **Thoroughly checked (prior + this audit)**: `GLOW-WEB-HOST` `sandbox` audit docs & `/glow-gateway-4locks/` V2.1 code/staging (`14/14` no-render chain, `JOB-5812f83b45b13c42` receipt SHA-256 verified), Hostinger `/glow-gateway/` health & aggregate state, local Hậu Kỳ `127.0.0.1:8771` running state.
  - **Checked only piece-by-piece**: `queue_watcher.py` (4/6 queues observed in cron log), `poller.py`/`poller_hau_ky.py` heartbeats, `/mcp-v2` source references inside `GLOW-WEB-HOST/src/server.ts`.
  - **Never measured / unverified**: full runtime/deploy audit of **`GLOW-VIDEO-HOST`**, real restore drill, reboot/power-loss recovery (especially Hậu Kỳ `127.0.0.1:8771`), load/latency, real customer E2E, paid credit path, alerting/monitoring, secret rotation, log rotation, and Hostinger CLI cron management.

### (b) Exact Workspace & Component Map (Where We Are Working Right Now)
| Component / Path | Location / Branch / SHA | Status Tag |
|---|---|---|
| `/home/vernon/GLOW_MAIN/platform/GLOW-VIDEO-HOST` | `main` `8da6789dcaa1e42ba44e46536fd2c42e3b6d3b87` (matches GitHub `origin/main`) | **`CHƯA ĐO (unmeasured)`** (docs/source present; no live runtime audit done here) |
| `digitaltavi-source/GLOW-WEB-HOST` (`sandbox`) | GitHub `3290eeb90a5fc1192500832522d1b456cad6c8ae` (this audit's base) | **`CÔ LẬP (isolated)`** |
| `/glow/platform/GLOW-WEB-HOST` (local checkout) | `sandbox` `7df569a3421717895382426f86a0ed38a37bfae8` (diverged/behind GitHub `sandbox`) | **`CHƯA NỐI (unwired)`** |
| `digitaltavi-source/glow-hau-ky-mot-cham` | GitHub `main` `d91db7b7…` / `sandbox` `373c8a32…` | **`CHƯA ĐO (unmeasured)`** |
| Hostinger `/glow-gateway/` (`u657408691@195.35.62.38:65002`) | `index.php` SHA-256 `920793c3…` (`15644` B) | **`SỐNG (live)`** |
| Hostinger `/glow-gateway-4locks/` | `index.php` SHA-256 `a7fe3fdc…` (`26269` B, `principals_configured: false`) | **`CÔ LẬP (isolated)`** (fail-closed until principals provisioned) |
| Local `/home/vernon/glow/hostinger-gateway/` | `poller.py`, `poller_hau_ky.py` (cron `* * * * *`) | **`SỐNG (live)`** (polling legacy `/glow-gateway/` only) |
| Local Hậu Kỳ `127.0.0.1:8771` | `pid=572425` (`python3 -B app/g1_app.py`), `/home/vernon/glow-hau-ky-fix4-20261218/work` | **`SỐNG (live)`** (manual start, no systemd unit) |
| `/mcp-v2` | Defined in `/glow/platform/GLOW-WEB-HOST/src/server.ts` (`authV2`) | **`CHƯA NỐI (unwired)`** (not listening on localhost in `ss -tlnp`) |
| `queue_watcher.py` (`mcp-queue-*`) | Cron `*/2 * * * *`, `flock` enabled (`auto/v2/v3/web`) | **`SỐNG (live)`** |

---

## 1. Repositories, Branches & Deployed File SHA-256 Cross-Check
- **`GLOW-WEB-HOST`**:
  - GitHub `main`: `df3ae5fb56abffff904aff95c2a113090a8d573f` (untouched)
  - GitHub `sandbox`: `3290eeb90a5fc1192500832522d1b456cad6c8ae`
  - Local `/glow/platform/GLOW-WEB-HOST`: `sandbox` `7df569a3421717895382426f86a0ed38a37bfae8` (far behind GitHub `sandbox`; not pulled/edited in this audit).
- **`GLOW-VIDEO-HOST`**:
  - Local `/home/vernon/GLOW_MAIN/platform/GLOW-VIDEO-HOST`: `main` `8da6789dcaa1e42ba44e46536fd2c42e3b6d3b87` (matches GitHub `origin/main` `8da6789dcaa1e42ba44e46536fd2c42e3b6d3b87`; latest commit `docs(security): sanitize public host docs and remove proprietary factory architecture`).
  - GitHub `sandbox`: `eab19865648f1f9812651d5edd341594c4d500a7`.
- **`glow-hau-ky-mot-cham`**:
  - GitHub `main`: `d91db7b7cc28543f4878480ea8ad2f6ba65f3145`, `sandbox`: `373c8a32bc094b02b8da6bb0bcbd9dfac9bb6941` (contents not audited here).
- **Deployed Hostinger file SHA-256 vs local/repo**:
  - `/glow-gateway/index.php` (`15644` B, `0o644`): `920793c370dd0948245bde33873db4574da64904e42dfad43646997ad4331b56` — **matches `/home/vernon/glow/hostinger-gateway/index-hau-ky-candidate.php`**, **NOT** `/home/vernon/glow/hostinger-gateway/index.php` (`6f343df9c0f63ebdefabd00bbca31e0c41120cf6c6a3846d8f0c79499adac500`).
  - `/glow-gateway-4locks/index.php` (`26269` B, `0o644`): `a7fe3fdcfa495b811058dd8f6c65d6a422b4f4a09592806a6779ca19d775fe15` — **matches `GLOW-WEB-HOST` `sandbox` `experiments/schema13-system-audit/hau-ky-4locks-sandbox/gateway_4locks_principal_sep.php`**.
  - Both `.htaccess` files (`139` B, `0o644`): `ef70a5635019bd745ac0d1fd402a9cf13ef5264cc250a8dcc88b5be79aa153b8`.

## 2. Legacy Live Route `/glow-gateway/`
- `GET /glow-gateway/health` → `HTTP 200`: `mode: HOSTINGER_DURABLE_DRY_RUN`, `contract_version: glow-staging-1.0.0`, `factories: ["v2","v3","hau-ky"]`, `credit: 0`, `pollers.hau-ky: {age_sec: 36, alive: true, hau_ky_ok: true, green: true}`.
- **Aggregate state** (`$HOME/.glow-gateway-state/state.json`, `0o600`, `14726` B, `mtime=1797865502`): `seq=13`, **`total_jobs=13`**, **`by_status: {COMPLETED: 11, DEAD: 2}`**, `by_factory: {v3: 4, v2: 1, hau-ky: 8}`. (Zero customer IDs/names printed.)
- **Safety locks present**: HMAC `X-Glow-Signature`, `credit_ceiling === 0`, poison-job bound (`DEAD` after 5 expired leases).
- **Safety locks MISSING vs V2.1**: no project allowlist, no server-side 3-principal separation, no strict single-use approval binding, no sender-bound `/status`, no replay owner isolation, no QC PASS gate on `/complete`.

## 3. Isolated V2.1 Route `/glow-gateway-4locks/`
- `GET /glow-gateway-4locks/health` → `HTTP 200`: `mode: HOSTINGER_4LOCKS_PRINCIPAL_SEP_V2_1`, `credit: 0`, `allowlist: ["proj-d8701b44ad06"]`, `render_disabled: false`, `locks: {allowlist, zero_credit, qc_gate, separate_approve, server_principal_separation, strict_approval_binding, sender_bound_status, replay_owner_isolation}: true`.
- **Metadata only** (no secret values read):
  - `.glow-gateway-4locks-state/state.json`: `0o600`, `2277` B, `mtime=1797861211`, `seq=1`, `total_jobs=1`, `by_status: {COMPLETED: 1}`, `by_factory: {hau-ky: 1}`.
  - `JOB-5812f83b45b13c42` receipt SHA-256: **`c7fa6f89747249c86222c9ce0393a62d778c5d9726d990a0e0ac7b476600332c`** (intact).
  - `.glow-gateway-4locks-principals.json`: **`META_MISSING` (`principals_configured: false`)** — intentionally unprovisioned on live route (fail-closed `503 PRINCIPALS_NOT_CONFIGURED`).
  - `.glow-gateway-secret`: `0o600`, `65` B, `mtime=1797463256`.

## 4. `/mcp-v2`
- Defined in `/glow/platform/GLOW-WEB-HOST/src/server.ts` (lines 609, 1105, 1194) with `authV2` middleware (`canonical_ai_resource: "/mcp-v2"`).
- **Runtime status**: **`CHƯA NỐI (unwired)`** — no Node `/mcp-v2` server is listening on localhost in `ss -tlnp` on `vernon-MS-7E24`.
- Read-only tool enumeration / live auth probe: **`chưa đo (unmeasured)`** (server not running locally; mutating tools not invoked).

## 5. Hậu Kỳ Local Gateway (`127.0.0.1:8771`)
- Listening: `127.0.0.1:8771` (`pid=572425`, `python3 -B app/g1_app.py`, started `18:38`).
- `GET http://127.0.0.1:8771/` → `HTTP 200`.
- `GET http://127.0.0.1:8771/health` → `HTTP 403` (`{"error": {"code": "BAD_TOKEN", "message_vi": "Thiếu/sai token phiên."}}`) — session-token gated.
- Capabilities: `render_preview_export` + FFmpeg/SSIM QC verified in prior isolated run (`JOB-5812f83b45b13c42`).
- Aggregate queue/project counts inside `g1-data`: **`chưa đo (unmeasured)`** in this audit (token-gated endpoint; customer projects untouched).

## 6. Pollers, Watchers & Queues
- **Crontab on `vernon-MS-7E24`**:
  - `* * * * * /usr/bin/python3 /home/vernon/glow/hostinger-gateway/poller.py --once` (`poller.log`: `5233` lines, tail `[]`, **NO `flock` lock detected!**).
  - `* * * * * /usr/bin/python3 /home/vernon/glow/hostinger-gateway/poller_hau_ky.py --once` (`poller_hau_ky.log`: `3291` lines, tail `[["heartbeat", 200, true]]`, **NO `flock` lock detected!**).
  - `*/2 * * * * /usr/bin/python3 /home/vernon/glow/queue_watcher.py` (`queue_watcher.cron.log`: `40759` lines, **HAS `fcntl.flock(LOCK_EX | LOCK_NB)`** via `queue_watcher.lock`).
  - Latest `queue_watcher.cron.log` (`2026-12-21T15:06:01Z`): `auto: 4 jobs (0 pending)`, `v2: 25 jobs (0 pending)`, `v3: 33 jobs (0 pending)`, `web: 5 jobs (0 pending)`, `RUN END triggered=0`.
  - Latest matched error in `queue_watcher.cron.log`: `2026-12-17T14:08:01Z CDP UNREACHABLE http://127.0.0.1:9500: <urlopen error [Errno 111] Connection refused>`.
- **Log hygiene finding**: all 3 cron logs triggered `grep: binary file matches` and show **no log rotation** (`queue_watcher.cron.log` at `40,759` lines).
- **Stuck/DEAD jobs**: legacy Hostinger `/glow-gateway/` has **`2 DEAD` jobs** (inferred poison/expired lease per `attempts >= 5` rule in code; medium confidence — exact root cause & customer/synthetic status not inspected to avoid touching customer data).
- Other active MCP stdio processes: `pid=5561` & `pid=5565` (`/glow/factories/GLOW-VIDEO-FACTORY/GLOW_VIDEO_FACTORY_V2/runtime/mcp_stdio_server.py`).

## 7. Autostart & Reboot Survival
- **`systemctl --user`**: active services are `antigravity-cdp.service`, `glow-fcitx5-wake-heal.service`, `glow-pc-guardian-bridge.service`. **NO systemd unit for Hậu Kỳ `127.0.0.1:8771`** (manual start only — **will NOT survive reboot!**).
- **`~/.config/autostart`**: only `spice-vdagent.desktop`, `z-displaycal-apply-profiles.desktop`.
- **Hostinger `crontab -l`**: `bash: crontab: command not found` on SSH shell (managed via hPanel or disabled; unverified).
- Real reboot survival drill: **`no` / `chưa đo (unmeasured)`**.

## 8. Backup, Rollback & TLS / Disk
- **Hostinger backups (`$HOME/backups/`)**:
  - `glow-gateway-20261221` (`.htaccess` `139` B, `index.php` `15644` B)
  - `glow-gateway-4locks-pre-psep-20261221` (`index.php` `11938` B, `state/state.json` `2277` B)
  - `glow-gateway-4locks-pre-v21-20261221` (`index.php` `22537` B, `state/state.json` `2277` B)
- **Rollback**: documented `cp -p` per backup dir; **real restore drill rehearsed: `no`**.
- **Retention policy**: **`chưa đo (unmeasured)`** (ad-hoc manual backup dirs only).
- **TLS cert (`*.hostingersite.com`, Let's Encrypt `YE1`)**: valid `Nov 6 12:52:23 2026 GMT` → **`Feb 4 12:52:22 2027 GMT`**.
- **Disk usage**:
  - `vernon-MS-7E24` `/`: **`88%` used (`172G / 208G`, only `25G` available — HIGH risk)**.
  - Hostinger `/home/u657408691`: `73%` used (`5.1T / 7.0T`, `2.0T` available).

## 9. Unmeasured Items (Explicit Risk & Safe Next Checks — NOT Executed)
| Unmeasured Item | Risk | Proposed Safe Measurement Method |
|---|---|---|
| `GLOW-VIDEO-HOST` full runtime & deploy audit | High (repo exists on `main`, not audited end-to-end) | Dedicated read-only audit of `GLOW-VIDEO-HOST` + `glow-hau-ky-mot-cham` |
| Poller overlap under slow jobs (`poller.py`, `poller_hau_ky.py`) | High (no `flock` lock) | Add `fcntl.flock(LOCK_EX \| LOCK_NB)` + unit test |
| Real restore drill from Hostinger backups | High | Restore backup copy into isolated `/tmp/` staging dir & diff SHA-256 |
| Reboot / power-loss survival (`127.0.0.1:8771` has no systemd unit) | High | Create `systemd --user` service unit + controlled restart test |
| Load / latency / concurrency | Medium | Isolated synthetic benchmark on staging route (`RENDER_DISABLED=1`) |
| Alerting / monitoring / log rotation | Medium | Add logrotate + alert on `DEAD > 0`, heartbeat stale, or disk > 85% |
| Secret rotation cadence | Medium | Document & rehearse dual-secret rotation on isolated route |
| Real customer E2E & paid credit path | High (intentionally out of sandbox scope) | Separate owner-approved staging/canary plan |
| Hostinger hPanel cron / HTTP access log access | Low–Medium | Verify via Hostinger hPanel UI |
