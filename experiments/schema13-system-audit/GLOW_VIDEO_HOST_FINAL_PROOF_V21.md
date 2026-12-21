# GLOW Video Host — Final Proof Package (V2.1 Isolated Route & Post-Backup Recovery)

- **Status**: **`HOLD — chờ Hya kiểm chứng`** (no self-scoring; live `/glow-gateway/` NOT switched)
- **Repository / Branch / Base**: `digitaltavi-source/GLOW-WEB-HOST` / `sandbox` / `715a6e1bb03810d46bb1af283fbfa79cbba3e60d`
- **`main` untouched**: `df3ae5fb56abffff904aff95c2a113090a8d573f`
- **Measured at (UTC)**: `2026-12-21T15:32:54.588+00:00`
- **Runtime**: Hostinger `u657408691@195.35.62.38:65002`, `PHP 8.3.38 (cli)` / `/usr/bin/php-cgi`, `GLOW_GATEWAY_4LOCKS_RENDER_DISABLED=1`, **`render_invocations = 0`**, **`credit = 0`**
- **Security redaction**: Zero raw tokens, zero per-token hashes, zero secrets, zero customer IDs/names in this report or in staging/live state output.

---

## Integrity Pre-/Post-Check

| Artifact | Pre-run | Post-run | Status |
|---|---|---|---|
| Isolated `/glow-gateway-4locks/` `state.json` SHA-256 | `9f337662a891c0cc11b29f5df0d98e0c4895c998f7fed336df32cde5fdbb2474` | `9f337662a891c0cc11b29f5df0d98e0c4895c998f7fed336df32cde5fdbb2474` | Byte-identical (`true`) |
| Historical `JOB-5812f83b45b13c42` receipt SHA-256 | `c7fa6f89747249c86222c9ce0393a62d778c5d9726d990a0e0ac7b476600332c` | Untouched (checked on staged copy only) | Intact |
| Live `/glow-gateway/` canonical `(seq, last_hash, jobs)` SHA-256 | `03e40639fc5de3ec4c69afb4b34ca892d11105c718c3d0fd65d5703acea7893d` (`seq=13`, `total_jobs=13`) | `03e40639fc5de3ec4c69afb4b34ca892d11105c718c3d0fd65d5703acea7893d` (`seq=13`, `total_jobs=13`) | Invariant (`true`) |
| Live `/glow-gateway/` full-file SHA-256 (includes cron `pollers` heartbeat) | `058825b27be723a32a44c068699e9712c4cba5c4cf49f6a26035998f7e38bb2c` | `058825b27be723a32a44c068699e9712c4cba5c4cf49f6a26035998f7e38bb2c` | Unchanged during run |
| Ephemeral staging dirs | Created under `/tmp/glow_v21_proof_*` | Removed (`staging_cleaned: true`) | Clean |

> **Note on live full-file SHA-256**: The live cron poller writes a heartbeat timestamp into the top-level `pollers` object in `$HOME/.glow-gateway-state/state.json` every minute at `:01s` (e.g., `15:29:01Z` `b4178665…`, `15:30:01Z` `0116cf48…`, `15:32:54Z` `058825b2…`). The file size (`14726` B), `seq` (`13`), `total_jobs` (`13`), and canonical `(seq, last_hash, jobs)` SHA-256 remain invariant.

---

## Item 1 — Pinned Identities on Isolated V2.1 & 3-Role Verification

### 1.1 Pinned File Metadata & SHA-256s (No Secret Values / No Token Hashes)

| File | Location Class | Size (B) | Mode | mtime (UTC) | File SHA-256 |
|---|---|---:|---|---|---|
| `/glow-gateway-4locks/index.php` | `webroot` | `26269` | `0o644` | `2026-12-21T14:28:18.844+00:00` | `a7fe3fdcfa495b811058dd8f6c65d6a422b4f4a09592806a6779ca19d775fe15` |
| `/glow-gateway-4locks/.htaccess` | `webroot` | `139` | `0o644` | `2026-12-21T13:52:36.752+00:00` | `ef70a5635019bd745ac0d1fd402a9cf13ef5264cc250a8dcc88b5be79aa153b8` |
| `$HOME/.glow-gateway-4locks-principals.json` | `outside_webroot` | `987` | `0o600` | `2026-12-21T15:31:28.876+00:00` | `e3ae6d04664440c4bb9ec0ffdfc0b296f9cd0fa141c7889f296bd17a5c2c002a` |
| `$HOME/.glow-gateway-4locks-state/state.json` | `outside_webroot` | `2277` | `0o600` | `2026-12-21T13:53:31.138+00:00` | `9f337662a891c0cc11b29f5df0d98e0c4895c998f7fed336df32cde5fdbb2474` |

- **Rollback command** for provisioned isolated principals file (did not exist prior to this run):
  `rm -f $HOME/.glow-gateway-4locks-principals.json`
- **Backup dirs present on Hostinger**: `$HOME/backups/glow-gateway-20261221/`, `$HOME/backups/glow-gateway-4locks-pre-psep-20261221/`, `$HOME/backups/glow-gateway-4locks-pre-v21-20261221/`.

### 1.2 Separated Role Table (Isolated V2.1 Only)

| Principal ID | Role | Allowed Scopes | Notes |
|---|---|---|---|
| `hk-proposer-01` | `proposer` | `propose`, `submit` | Owner proposer in staging proof; reads only own `/status` receipts |
| `hk-proposer-02` | `proposer` | `propose`, `submit` | Separate proposer used for negative cross-owner `/status` test |
| `hk-approver-01` | `approver` | `approve` | Cannot call `/submit`, `/poll`, `/complete`, or `/status` |
| `hk-worker-01` | `worker` | `worker` | Bound only to isolated staging; cannot call `/approve`, `/submit`, or `/status` |

### 1.3 Staging Execution & Read-Only 3-Role Matrix (`RENDER_DISABLED=1`, `render_invocations = 0`)

- **`GET /health`**: `HTTP 200`, `mode: HOSTINGER_4LOCKS_PRINCIPAL_SEP_V2_1`, `render_disabled: true`, `principals_configured: true`.
- **Empty isolated `POST /poll` (`hk-worker-01`)**: `HTTP 200`, `job: null` (`NO_JOB`).
- **Synthetic full chain** (`JOB-0bc5b77b5883deeb`, `APR-71221f34faf4cd1d`, `proj-d8701b44ad06`, `credit=0`, stub QC pass `510/510`, `frame_diff=0`, `ssim=0.9992`, `render_invocations=0`):
  - `POST /approve` → `200`
  - `POST /submit` → `200`
  - `POST /poll` → `200` (`poll_job_match: true`)
  - `POST /complete` → `200` (`job_status: COMPLETED`, `receipt_seq: 1`, `receipt_hash: d6f3154e359fb2ae0fccc16e1ac6667800d6775902b293e29bb12223f7f6b40e`)

| Test Case (`POST /status`) | HTTP | `ok` | Error | Receipt Returned / Leak? |
|---|---:|---|---|---|
| Owner `hk-proposer-01` | `200` | `true` | `null` | `true` (`status: COMPLETED`) |
| Other proposer `hk-proposer-02` | `403` | `false` | `STATUS_ACCESS_DENIED` | `false` |
| Approver `hk-approver-01` (wrong scope) | `403` | `false` | `PRINCIPAL_SCOPE_DENIED` | `false` |
| Worker `hk-worker-01` (wrong scope) | `403` | `false` | `PRINCIPAL_SCOPE_DENIED` | `false` |
| Missing `X-Glow-Principal-Token` | `401` | `false` | `PRINCIPAL_AUTH_REQUIRED` | `false` |
| Client ID mismatch (`hk-proposer-01` token claiming `hk-proposer-02`) | `403` | `false` | `PRINCIPAL_ID_MISMATCH` | `false` |
| **Historical `JOB-5812f83b45b13c42`** (staged copy, no `proposer_id`) | **`403`** | `false` | **`STATUS_ACCESS_DENIED`** | **`false` (fail-closed, no retroactive owner)** |

- **Live `/glow-gateway/` rejected probe** (prior verified read-only probe in same session):
  - `POST https://peachpuff-frog-205135.hostingersite.com/glow-gateway/poll` with invalid zeroed `X-Glow-Signature`, `poller_id: hk-worker-01-isolated`
  - Response: **`HTTP 401 {"ok":false,"error":"BAD_SIGNATURE"}`** (rejected **before** claim)
  - Live `$HOME/.glow-gateway-state/state.json` SHA-256 unchanged before/after probe: `b4178665dde095aef96cdfc0dd658984cffe6efccd96deb5c4bc3c8e1ae2be1b` (`SEQ: 13`, `TOTAL: 13`).

> **Contract observation**: `POST /complete` on V2.1 strictly enforces `check_fields($body, ['factory','job_id','result'])` (rejecting top-level `worker_id` with `HTTP 400 EXTRA_FIELD`, because `worker_id` is authenticated strictly from the principal token).

---

## Item 2 — Post-Backup Receipt Recovery (`T0` + WAL/Journal) & Measured RTO/RPO

Executed in isolated ephemeral staging (`RENDER_DISABLED=1`, `render_invocations = 0`, stub QC pass):

| Metric | Value |
|---|---|
| Pre-`T0` seeded job | `JOB-3a14d12443969d5b` (`COMPLETED`) |
| Snapshot `T0` timestamp (UTC) | `2026-12-21T15:32:57.127+00:00` |
| Snapshot `T0` SHA-256 | `b1dc83ae4bcfdda4a98e36123965eeef24be1b617d300d36ef5398ac4e88aef2` (`1` job) |
| Post-`T0` completed job | `JOB-58e64cdf2f842248` (`COMPLETED`) |
| Post-`T0` `receipt_seq` (before → after) | `2` → `2` (unchanged) |
| Post-`T0` `receipt_hash` (before → after) | `ad6f6335b79aba59179b5efe54890f59f2acb16e485cd2a6f55b78ab12329b88` → exact match |
| `recovery_start` (UTC) | `2026-12-21T15:32:57.680+00:00` |
| `health_200_at` (UTC) | `2026-12-21T15:32:57.812+00:00` |
| `owner_status_200_at` (UTC) | `2026-12-21T15:32:57.947+00:00` |
| **Measured RTO (`recovery_start` → `GET /health` 200)** | **`131.35 ms`** |
| **Measured RTO (`recovery_start` → owner `POST /status` 200)** | **`266.30 ms`** |
| **Observed RPO (lost post-`T0` receipts)** | **`0`** |
| Post-recovery `POST /poll` (`hk-worker-01`) | `HTTP 200`, `job: null` (did NOT reclaim) |
| Replay `POST /submit` (`hk-proposer-01`, same payload + idempotency key) | `HTTP 200`, `duplicate: true`, `job_id: JOB-58e64cdf2f842248`, `status: COMPLETED`, `receipt_seq: 2`, exact same `receipt_hash` |
| Total jobs / duplicate receipts after recovery | `2` / `0` |

---

## Reconciliation Owners Table & Live `DEAD` Discrepancy Resolution

Direct read-only inspection of live `$HOME/.glow-gateway-state/state.json` (`seq=13`, `13` total jobs: `11 COMPLETED`, `2 DEAD`; zero customer IDs/names) resolves the prior description discrepancy:

- **`seq 10`** (prior discrepancy clarification): `factory: "hau-ky"`, `step: "HAU_KY_GET_PROJECT"`, `status: "COMPLETED"`, `has_result: true`, `has_file: true`, `created_at: 2026-12-18T09:06:04+00:00`, `completed_at: 2026-12-18T09:07:02+00:00` — **NOT** `v2/WEB_TO_FACTORY` missing receipt.
- **`seq 11`** (`DEAD`): `factory: "hau-ky"`, `step: "HAU_KY_GET_PROJECT"`, `attempts: 5`, `created_at: 2026-12-18T13:24:36+00:00`, `claimed_at: 2026-12-18T13:35:02+00:00`, `completed_at: null`, `has_result: false`, `has_file: false` — **NOT** `HAU_KY_GET_STATUS` HTTP 401.
- **`seq 12`** (`DEAD`): `factory: "hau-ky"`, `step: "HAU_KY_PROPOSE"`, `attempts: 5`, `created_at: 2026-12-18T13:30:33+00:00`, `claimed_at: 2026-12-18T13:42:01+00:00`, `completed_at: null`, `has_result: false`, `has_file: false`.
- **`seq 13`** (`COMPLETED`): `factory: "hau-ky"`, `step: "HAU_KY_PROPOSE"`, `has_result: true`, `has_file: true`, `created_at: 2026-12-21T11:58:24+00:00`, `completed_at: 2026-12-21T11:59:02+00:00`.

| Item | Type | Exact State / Age | Owner | Next Action (Read-Only / No Auto-Replay) | Status | Proposed Target Date |
|---|---|---|---|---|---|---|
| Live `/glow-gateway/` `seq 11` | `DEAD` job | `hau-ky` / `HAU_KY_GET_PROJECT`, `attempts=5`, `2026-12-18T13:24Z`, `has_result=false` | `đề xuất chờ Bòo/Hya chốt` | Inspect historical Hậu Kỳ worker error cause; decide archive vs manual re-submit (do NOT auto-replay) | Open (`DEAD`) | `2026-12-23` (đề xuất) |
| Live `/glow-gateway/` `seq 12` | `DEAD` job | `hau-ky` / `HAU_KY_PROPOSE`, `attempts=5`, `2026-12-18T13:30Z`, `has_result=false` | `đề xuất chờ Bòo/Hya chốt` | Inspect historical Hậu Kỳ worker error cause; decide archive vs manual re-submit (do NOT auto-replay) | Open (`DEAD`) | `2026-12-23` (đề xuất) |
| `/home/vernon/glow/mcp-queue-sop` | Unwatched queue | `1` JSON file, oldest `2026-12-06T15:45:20Z` (`15.0d` old) | `đề xuất chờ Bòo/Hya chốt` | Decide retire/archive vs register in `queue_watcher.py` | Open (unwatched) | `2026-12-24` (đề xuất) |
| `/home/vernon/glow/mcp-queue-v3b` | Unwatched queue | `1` JSON file, oldest `2026-12-08T07:59:53Z` (`13.3d` old) | `đề xuất chờ Bòo/Hya chốt` | Decide retire/archive vs register in `queue_watcher.py` | Open (unwatched) | `2026-12-24` (đề xuất) |

---

## Explicit Boundaries Maintained

- Live `/glow-gateway/` untouched (no code/config/state edit, no route switch, no live claim/submit/complete).
- `DEAD` jobs (`seq 11`, `seq 12`) NOT replayed, NOT retried, NOT modified.
- `JOB-5812f83b45b13c42` live state & receipt byte-identical; fail-closed verified on staged copy only.
- Zero renders (`render_invocations = 0`), zero credits (`credit = 0`), zero customer data.
- `main` branch untouched at `df3ae5fb56abffff904aff95c2a113090a8d573f`.
- Status remains **`HOLD — chờ Hya kiểm chứng`**.

---

## No-Render Preflight Receipt Addendum (`HOLD duyệt dựng — chờ Hya kiểm chứng`)

- **Structured receipt**: `experiments/schema13-system-audit/evidence/preflight-no-render-receipt-v21.json`
- **Recovery harness (reproducible)**: `experiments/schema13-system-audit/evidence/recovery_t0_wal_harness.py` (SHA-256 `3e722839e1213079a3ceaf24d76e5b6fdbd5cf69a34cfce4d91156d5aba08855`)
- **Recovery redacted log (`FRESH_RERUN / lượt chạy lại`)**: `experiments/schema13-system-audit/evidence/recovery_t0_wal_log.txt` (SHA-256 `6ea190c9811adbbdf3545c6dbb11dc43d20a334856450ffd5f54c8a003a1d269`)
- **Exact historical `job_id` verification (commit `13568c0c4dfb2162d164d9e214d86c6b377503d5`, lines 88 & 98)**: **`JOB-58e64cdf2f842248`** (`receipt_seq = 2`, `receipt_hash = ad6f6335b79aba59179b5efe54890f59f2acb16e485cd2a6f55b78ab12329b88`). The variant `JOB-58e6e4cdf82f8422` in the review prompt contains an extra `e` and truncated/transposed suffix.
- **Hostinger pin cross-check (NO drift)**:
  - `/glow-gateway-4locks/index.php`: `a7fe3fdcfa495b811058dd8f6c65d6a422b4f4a09592806a6779ca19d775fe15` (`MATCH`)
  - `$HOME/.glow-gateway-4locks-principals.json` (`0o600`, outside webroot): `e3ae6d04664440c4bb9ec0ffdfc0b296f9cd0fa141c7889f296bd17a5c2c002a` (`MATCH`)
  - `$HOME/.glow-gateway-4locks-state/state.json` (`0o600`, outside webroot): `9f337662a891c0cc11b29f5df0d98e0c4895c998f7fed336df32cde5fdbb2474` (`MATCH`)
- **Local worker (`poller_hau_ky.py`) honest gaps (NO refactoring performed)**:
  - File: `/home/vernon/glow/hostinger-gateway/poller_hau_ky.py` (`9816` B, `0o664`, SHA-256 `d5097b6994750cc2660d36ed0a2f2b0616a9c85bf35b03919d0c392591557ee3`, `Python 3.14.4`).
  - Lacks `flock` duplicate-run lock (`has_flock_lock = false`).
  - Defaults reference live `/glow-gateway` instead of isolated `/glow-gateway-4locks/`.
  - Lacks hardcoded `proj-d8701b44ad06` / single-`job_id` allowlist pin and `X-Glow-Principal-Token` header support.
- **Section 2 isolated staging binding proof (`JOB-edf4b272bb4f19f8`, `render_invocations = 0`)**: exact permitted job accepted (`ACCEPT_DRY_RUN_NO_RENDER`), 2nd synthetic & live-like `job_id` rejected before claim (`REJECT_JOB_ID_NOT_PERMITTED`), unlisted project rejected by gateway (`403 PROJECT_NOT_ALLOWLISTED`) and gate (`REJECT_PROJECT_NOT_ALLOWLISTED`), live route rejected (`REJECT_ROUTE_NOT_ISOLATED`). Live `/glow-gateway/` rejected probe: `HTTP 401 BAD_SIGNATURE` before claim; canonical `(seq=13, total=13, canon_sha256=03e40639fc5de3ec4c69afb4b34ca892d11105c718c3d0fd65d5703acea7893d)` unchanged.
- **Section 4 fresh re-run (`lượt chạy lại`)**: `T0 = 19ff75499d711fafd3b6b7010b167162917ae7d858662d2acbdd3ac4fdf4c6e8`, `post_t0_job_id = JOB-5ae21acbda115c8a` (`receipt_seq = 2`, `receipt_hash = 4cc5d1ef36c9625d1c2e7e5dac985803f67c3fd3a3ccbb197287e8fa6eaa3ae6`), **RTO to `/health` 200 = `148.39 ms`**, **RTO to owner `/status` 200 = `292.40 ms`**, **RPO = `0`**, post-recovery `/poll = null`, replay `/submit` `duplicate = true`, `duplicate_receipt_count = 0`.
