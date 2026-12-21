# GLOW Video Host — Layer 1 (Canonical Map) & Layer 2 (Reconciliation & Recovery Drills)

> **Status**: **`HOLD chuyển live — chờ Hya kiểm chứng`** (`SELF_REVIEW != INDEPENDENT_AUDIT`, no self-scoring).
> **Timestamp**: `2026-12-21T15:16Z` (UTC).
> **Safety**: Strictly read-only on all live routes/state/services. All drills executed on **ephemeral isolated staging copies** (`RENDER_DISABLED=1`, zero renders, zero credits, zero customer IDs/names, zero secret values — env var **NAMES** only). All staging dirs deleted immediately afterward.

---

## Layer 1 — Canonical Deployment Map & SHA-256 Verification

### 1.1 Canonical Component & Path Map
| Component | Canonical Path / URL | Branch / SHA | Running / State |
|---|---|---|---|
| `GLOW-VIDEO-HOST` repo | `/home/vernon/GLOW_MAIN/platform/GLOW-VIDEO-HOST` | `main` `8da6789dcaa1e42ba44e46536fd2c42e3b6d3b87` (`origin/sandbox` `eab19865648f1f9812651d5edd341594c4d500a7`) | Public docs/sanitized host repo (no running runtime daemon observed on `vernon-MS-7E24`) |
| `GLOW-WEB-HOST` (GitHub `sandbox`) | `digitaltavi-source/GLOW-WEB-HOST` | `sandbox` `01af5b184487c8418e7efc314d78936321716a38` (`main` untouched `df3ae5fb…`) | Holds V2.1 `/glow-gateway-4locks/` source & audit trail |
| `GLOW-WEB-HOST` (local checkout) | `/glow/platform/GLOW-WEB-HOST` | `sandbox` `7df569a3421717895382426f86a0ed38a37bfae8` | **DRIFT**: behind GitHub `sandbox` (unpulled local checkout) |
| Hostinger live `/glow-gateway/` | `https://peachpuff-frog-205135.hostingersite.com/glow-gateway/` (`u657408691@195.35.62.38:65002`) | `index.php` `920793c370dd0948245bde33873db4574da64904e42dfad43646997ad4331b56` (`15644` B, `0o644`) | **LIVE** — matches local `index-hau-ky-candidate.php`, **NOT** `hostinger-gateway/index.php` (`6f343df9…`) |
| Hostinger isolated `/glow-gateway-4locks/` | `https://peachpuff-frog-205135.hostingersite.com/glow-gateway-4locks/` | `index.php` `a7fe3fdcfa495b811058dd8f6c65d6a422b4f4a09592806a6779ca19d775fe15` (`26269` B, `0o644`) | **ISOLATED** — matches `GLOW-WEB-HOST` `sandbox` `gateway_4locks_principal_sep.php`; `principals_configured: false` (fail-closed) |
| Local pollers | `/home/vernon/glow/hostinger-gateway/{poller.py,poller_hau_ky.py}` | Cron `* * * * *` | **LIVE** — polls legacy `/glow-gateway/` only; **NO `flock` lock** |
| Local Hậu Kỳ | `127.0.0.1:8771` (`pid=572425`, `/home/vernon/glow-hau-ky-fix4-20261218/work`) | `python3 -B app/g1_app.py` | **LIVE** (manual start, no systemd unit) |
| `/mcp-v2` | Defined in `/glow/platform/GLOW-WEB-HOST/src/server.ts` | `authV2` middleware | **UNWIRED** (no listening local Node process) |
| `queue_watcher.py` | `/home/vernon/glow/queue_watcher.py` | Cron `*/2 * * * *`, `flock` enabled | **LIVE** — watches `v2`, `v3`, `auto`, `web` (**misses `sop`, `v3b`**) |

### 1.2 Environment Variable **NAMES** Only (Zero Values)
- `poller.py`: `GLOW_GATEWAY_BASE`, `GLOW_GATEWAY_SECRET_FILE`.
- `poller_hau_ky.py`: `GLOW_G1_DATA`, `GLOW_GATEWAY_BASE`, `GLOW_GATEWAY_SECRET_FILE`, `GLOW_HAU_KY_DIR`, `GLOW_HAU_KY_MCP_CMD`, `GLOW_HAU_KY_TOKENS_FILE`, `GLOW_HAU_KY_URL`, `GLOW_POLLER_ID`.

### 1.3 Admin Read-Only Check (Honest Gap)
- **Finding**: `/glow-gateway-4locks/` has **NO separate admin read-only endpoint** and **`principals_configured: false`** (`META_MISSING: .glow-gateway-4locks-principals.json`) on the live isolated route (fail-closed `503 PRINCIPALS_NOT_CONFIGURED`).
- Public `GET /glow-gateway-4locks/health` returns `HTTP 200` (metadata only, zero secrets/customer data). Owner-scoped `POST /status` rejects missing/unauthorized credentials (`401`/`403`, zero leak) as verified in commit `3290eeb9`.

---

## Layer 2 — Reconciliation & Recovery Drills (Isolated Staging Copies)

### 2.1 Reconciliation of the 2 `DEAD` Jobs on Legacy `/glow-gateway/` (Zero Customer IDs)
| `receipt_seq` | Factory | Step | Status | Attempts | `created_at` (UTC) | `claimed_at` (UTC) | `has_result` | Inferred Root Cause (Confidence) |
|---:|---|---|---|---:|---|---|---|---|
| `11` | `hau-ky` | `HAU_KY_GET_PROJECT` | `DEAD` | `5` | `2026-12-18T13:24:36+00:00` | `2026-12-18T13:35:02+00:00` | `false` | 5× 120s lease expiry without `/complete` while Hậu Kỳ `127.0.0.1:8771` was unreachable/offline or errored (high confidence) |
| `12` | `hau-ky` | `HAU_KY_PROPOSE` | `DEAD` | `5` | `2026-12-18T13:30:33+00:00` | `2026-12-18T13:42:01+00:00` | `false` | Same 5× 120s lease expiry window without `/complete` (high confidence) |

- **Remediation recommendation (NOT executed)**: leave both historical `DEAD` records intact for audit; reconcile/archive only under explicit owner approval. Do **not** auto-retry blindly.

### 2.2 Reconciliation of the 2 Unwatched Queues (`mcp-queue-sop`, `mcp-queue-v3b`)
| Queue Path | JSON Files | By Status | Oldest `mtime` (UTC) | Age (days) | Watched by `queue_watcher.py`? |
|---|---:|---|---|---:|---|
| `/home/vernon/glow/mcp-queue-sop` | `1` | `{'UNKNOWN': 1}` | `2026-12-06T15:45:20Z` | **`15.0`** | **NO** (absent from `QUEUES` dict) |
| `/home/vernon/glow/mcp-queue-v3b` | `1` | `{'UNKNOWN': 1}` | `2026-12-08T07:59:53Z` | **`13.3`** | **NO** (absent from `QUEUES` dict) |
| `/home/vernon/glow/mcp-queue-auto` | `1` | `{'UNKNOWN': 1}` | `2026-12-14T05:49:42Z` | `7.4` | Yes |
| `/home/vernon/glow/mcp-queue-v2` | `3` | `{'UNKNOWN': 1, 'pending': 2}` | `2026-12-05T02:45:38Z` | `16.5` | Yes |
| `/home/vernon/glow/mcp-queue-v3` | `1` | `{'UNKNOWN': 1}` | `2026-12-16T04:06:01Z` | `5.5` | Yes |
| `/home/vernon/glow/mcp-queue-web` | `1` | `{'UNKNOWN': 1}` | `2026-12-14T14:25:50Z` | `7.0` | Yes |

### 2.3 Single-Writer Proof (Isolated Staging Copy, 2 Concurrent Workers)
- **Result**: **`PASS`** (`flock(LOCK_EX)` on `$STATE_DIR/lock`)
- Racing workers: `hk-worker-01` vs `hk-worker-02` on 1 `PENDING` synthetic job
- `winners`: `["hk-worker-02"]`, `got_null`: `["hk-worker-01"]`, `total_jobs: 1`, `receipt_seqs: [1]` (zero duplicates)
- **Real-world gap note**: PHP gateway state writes are single-writer protected via `flock(LOCK_EX)`, **but** `poller.py` and `poller_hau_ky.py` themselves have no `flock` cron lock.

### 2.4 Restart Recovery Drill (Isolated Staging Copy)
- **Result**: **`PASS`**
- Mid-claim snapshot size: `2527` bytes
- Second worker poll after simulated crash (`hk-worker-02`): `job: null` (no double claim)
- Original worker resume `/complete`: `HTTP 200`, `job1_receipt_sha256_preserved: true`
- Subsequent synthetic job: `receipt_seqs: [1, 2]` (strictly monotonic)

### 2.5 Rollback Drill (Isolated Staging Copy from Real `pre-v21` Backup)
- **Result**: **`PASS`**
- Source backup: `$HOME/backups/glow-gateway-4locks-pre-v21-20261221/state/state.json`
- `backup_sha256` == `restored_sha256`: **`9f337662a891c0cc11b29f5df0d98e0c4895c998f7fed336df32cde5fdbb2474`**
- `live_state_sha256_diff_bytes`: **`0`** (`observed_rpo_jobs: 0`)
- **`restore_duration_ms`**: **`0.223` ms**
- `restored_total_jobs: 1`, `restored_receipt_seqs: [1]`, `restored_job_id: JOB-5812f83b45b13c42`, `restored_receipt_sha256: c7fa6f89747249c86222c9ce0393a62d778c5d9726d990a0e0ac7b476600332c`

### 2.6 Disk Usage & Dry-Run Alert Check (`vernon-MS-7E24`)
- Root `/` (`shutil.disk_usage("/")`): **`83.0%` used** (`24.6 GB` free / `207.2 GB` total; `df -h` shows `88%` including ext4 reserved blocks).
- Observed cron log growth: `~0.4 MB/day` (`queue_watcher.cron.log` `2.3M`, `queue_watcher.log` `2.3M`, `poller_hau_ky.log` `197K`, `poller.log` `30K`) → disk pressure is from non-log data (renders/venvs/models/caches), NOT cron logs.
- **Dry-run alert check** (no real alert sent): `threshold=80%` → **`would_fire=True`**; `85%` → `False`; `90%` → `False`.
- **Gap**: No automated disk-usage alert script found in `/home/vernon/glow/bin` or `sandbox-governance`.
