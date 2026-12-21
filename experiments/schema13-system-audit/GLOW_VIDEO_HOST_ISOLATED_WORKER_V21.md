# GLOW Video Host — Isolated One-Shot Preflight Worker (V2.1)

- **Status**: **`HOLD duyệt dựng — chờ Hya kiểm chứng`** (no self-scoring; live `/glow-gateway/` & live `poller_hau_ky.py` untouched)
- **Base commit (`sandbox`)**: `3508cfab8d5a93bdf1ffdc48ce681301908b0879`
- **`main` untouched**: `df3ae5fb56abffff904aff95c2a113090a8d573f`
- **Hard limits**: `render_invocations = 0`, `credit = 0`, `RENDER_ENABLED = False` hardcoded unconditionally, zero secrets / zero per-token hashes / zero customer data.

## 1. Pinned Artifacts & Live `poller_hau_ky.py` Integrity

| Artifact | SHA-256 | Notes |
|---|---|---|
| `isolated_oneshot_worker_v21.py` | `04e79edd3371d4e4749ef79e7ea7a251a26dc432bbddbf36ba8422e0ff74967e` | `Python 3.14.4` (`/usr/bin/python3`), `RENDER_ENABLED = False` |
| `isolated_worker_config_v21.json` | `06d724298cbbe7c846ef5c792fb79ed0f42790952dfd1ae62e98fe33baae5fbe` | Sole route `/glow-gateway-4locks/`, `JOB-edf4b272bb4f19f8`, `proj-d8701b44ad06`, `credit_ceiling=0`, `hk-worker-01` |
| `preflight_oneshot_receipt_v21.json` | Recorded in commit & summary | Full structured proof receipt |
| `sample_hash_chained_journal_v21.jsonl` | `d14590637cee1d6186935e4c360e9d4b323dc1217353250147357ea39dc9263c` | Redacted 3-entry append-only hash-chained journal |
| Live `poller_hau_ky.py` (BEFORE → AFTER) | `d5097b6994750cc2660d36ed0a2f2b0616a9c85bf35b03919d0c392591557ee3` → identical | Byte-identical (`live_poller_byte_identical = true`) |

- **Env var NAMES only**: `GLOW_GATEWAY_4LOCKS_PRINCIPALS_FILE`, `GLOW_GATEWAY_4LOCKS_RENDER_DISABLED`, `GLOW_GATEWAY_4LOCKS_STATE_DIR`, `GLOW_ISO_WORKER_CRED_FILE`.
- **Static scan**: ZERO hits for live storage/queue/secret markers (`.glow-gateway-state`, `poller_hau_ky.py`, `mcp-queue-v2`, `mcp-queue-sop`, `mcp-queue-v3b`, `GLOW_GATEWAY_SECRET_FILE`) in config or worker outside explicit `DENY_PATH_MARKERS`.

## 2. Anti-Overlap (`flock`), One-Shot Marker & Rejection Matrix

- **Concurrent invocation**: holder exits `0` (`DRY_RUN_ACCEPTED_NO_RENDER`, `claims = 0`); concurrent process exits **`11` (`CONCURRENT_LOCK_HELD`, `claims = 0`)**.
- **Sequential second invocation**: exits **`12` (`ONESHOT_ALREADY_CONSUMED`, `claims = 0`)** via atomic `fsync` marker (`0o600`).
- **Pre-claim gate matrix**: wrong route `/glow-gateway/` → `21`, 2nd synthetic `job_id` → `22`, live-like `job_id` → `22`, unlisted project → `23`, non-zero credit → `24`, bad credential perm `0o644` → `25`.
- **Hostinger V2.1 server auth matrix (`/glow-gateway-4locks/poll`)**: bad token → `401 PRINCIPAL_AUTH_INVALID`, wrong scope (`proposer`) → `403 PRINCIPAL_SCOPE_DENIED`, mismatched client ID → `403 PRINCIPAL_ID_MISMATCH`, valid worker empty poll → `200`.
- **Live `/glow-gateway/` before/after**: `seq = 13`, `13` jobs (`11 COMPLETED`, `2 DEAD`), canonical SHA-256 `03e40639fc5de3ec4c69afb4b34ca892d11105c718c3d0fd65d5703acea7893d` (unchanged); isolated `state.json` unchanged; Hostinger staging cleaned.

## 3. Append-Only Hash-Chained Journal & Tamper Detection

- Resume append continued cleanly at `seq = 3` (`prev_hash = 3faa91308fc5de740d749d3dccd8077743ba91e7f9bd9af60849eefb0219bb3b`, `hash = 118edb27af2204b601acc7ae8c52b3df1c21774c24970922e7675b23536b691d`).
- Re-running resume skipped duplicate (`skipped_duplicate = true`, `seq = 3`, zero duplicates).
- Clean `--verify-journal`: exit **`0`** (`ok = true`, `entries = 3`).
- After flipping **1 single byte** in a copy (`PREFLIGHT_STARTED` → `XREFLIGHT_STARTED`): exit **`31`** (`ok = false`, `JOURNAL_CHAIN_BROKEN at seq=1`).
