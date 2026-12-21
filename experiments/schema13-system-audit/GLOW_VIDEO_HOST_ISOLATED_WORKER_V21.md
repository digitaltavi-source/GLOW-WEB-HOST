# GLOW Video Host — Unified Isolated One-Shot Worker (V2.1, Real Render Path)

- **Status**: **`HOLD duyệt dựng — chờ Hya kiểm chứng`** (no self-scoring; `render_invocations = 0`, `credit = 0`; live `/glow-gateway/` & live `poller_hau_ky.py` untouched)
- **Base commit (`sandbox`)**: `f503cb64102acc1090782a8902dc9369b84394ca`
- **`main` untouched**: `df3ae5fb56abffff904aff95c2a113090a8d573f`
- **Dependencies**: Python stdlib only (`argparse`, `base64`, `datetime`, `fcntl`, `hashlib`, `hmac`, `json`, `os`, `stat`, `subprocess`, `sys`, `time`, `urllib.error`, `urllib.request`); local interpreter `Python 3.14.4` (`/usr/bin/python3`).

## 1. CLI Diff (Exact Same Pinned Worker & Config)

- **Preflight (executed)**: `python3 isolated_oneshot_worker_v21.py --mode preflight-no-render --config isolated_worker_config_v21.json --job-id JOB-d8e6ab7e8b75591f`
- **Approved render (NOT executed)**: `python3 isolated_oneshot_worker_v21.py --mode render-once --config isolated_worker_config_v21.json --job-id <APPROVED_JOB_ID>`
- **Differences**: **EXACTLY 2 CLI arguments** — `--mode` (`preflight-no-render` vs `render-once`) and `--job-id`.

## 2. Pinned SHA-256s (Zero Drift)

| Artifact | SHA-256 |
|---|---|
| `isolated_oneshot_worker_v21.py` (contains real `render_preview_export` + QC gate + `/complete` + `recover_verify_code_path`) | `59eb209b3ee4c2576a1ee79a213d34ff6ddda4bca69884c171357ae29a6c9d6d` |
| `isolated_worker_config_v21.json` | `ba45128881b3c26a8d5b4d6cc6b565c865a470d0f0ebe3671b86313fb38e0304` |
| Hostinger `/glow-gateway-4locks/index.php` | `a7fe3fdcfa495b811058dd8f6c65d6a422b4f4a09592806a6779ca19d775fe15` (`MATCH`) |
| Hostinger `$HOME/.glow-gateway-4locks-principals.json` (`0o600`) | `e3ae6d04664440c4bb9ec0ffdfc0b296f9cd0fa141c7889f296bd17a5c2c002a` (`MATCH`) |
| Hostinger `$HOME/.glow-gateway-4locks-state/state.json` (`0o600`) | `9f337662a891c0cc11b29f5df0d98e0c4895c998f7fed336df32cde5fdbb2474` (`MATCH`) |
| Live `/home/vernon/glow/hostinger-gateway/poller_hau_ky.py` (BEFORE == AFTER) | `d5097b6994750cc2660d36ed0a2f2b0616a9c85bf35b03919d0c392591557ee3` (`byte-identical`) |

## 3. Section 2 — Real `--mode preflight-no-render` Proof on Hostinger V2.1 Staging

- Permitted job **`JOB-d8e6ab7e8b75591f`** (`proj-d8701b44ad06`, `credit = 0`): real `poll/claim` → logged `JOB_CLAIMED_VERIFIED` + **`STOPPED_BEFORE_RENDER_PREFLIGHT`** (`post_preflight_job_state = CLAIMED_HELD_NO_RENDER`, **`render_invocations = 0`**, `journal_seq = 2`, `journal_last_hash = 0e0698a9fd14916ae4f897b7a8142e4ec998abe2429a638df5be7237aa732d91`).
- Anti-overlap: concurrent `flock` → **`exit 11` (`CONCURRENT_LOCK_HELD`, `claims = 0`)**; sequential 2nd run → **`exit 12` (`ONESHOT_ALREADY_CONSUMED`, `claims = 0`)**.
- Rejection matrix: 2nd synthetic `job_id` → `22`, live route → `21`, `credit > 0` → `24`, bad credential → `26` (`401 PRINCIPAL_AUTH_INVALID`), wrong scope (`proposer`) → `26` (`403 PRINCIPAL_ID_MISMATCH`), bad cred perm `0o644` → `25`, unlisted project → `403 PROJECT_NOT_ALLOWLISTED`, mismatched client ID → `403 PRINCIPAL_ID_MISMATCH`.
- Journal verification: clean → **`exit 0`** (`entries = 2`); 1-byte tamper → **`exit 31`** (`JOURNAL_CHAIN_BROKEN at seq=1`).
- Live `/glow-gateway/` before/after unchanged: `seq = 13`, `13` jobs (`11 COMPLETED`, `2 DEAD`), canonical SHA-256 `03e40639fc5de3ec4c69afb4b34ca892d11105c718c3d0fd65d5703acea7893d`.

## 4. Section 3 — Receipt Recovery via Worker's OWN Code Path (`recover_verify_code_path`)

- **Prepared inputs (isolated copy)**: `T0` snapshot SHA-256 `3fe08cedc1c3e58eefd833f2bfd7f1174cbaa63c88af3cc210463d86e9eacbdb` + hash-chained post-`T0` WAL SHA-256 `6f9e1f361d188aac0e79e14811da831782307d12ecebe07797a4d9bbedc48a14` (`JOB-f32a7ee340f6cfd3`, `receipt_seq = 2`, `receipt_hash = 7bc178f69b622318d7f9284281088d8f766b4780b839335f4e9cb9ade0b39e0f`).
- **Executed by pinned worker itself**: `wal_last_hash = af5d299b09bc3843f4bfe822c1682821f1e4cd517ec719c26cf738c837198f75`, `recovered_state_sha256 = 98577f866cdae8bcff6caa1f7c1d1251effdcfcff565e1a9e1be3a11c3b706fd`, owner `/status = 200 COMPLETED` (`receipt_exact_match = true`), non-owner `/status = 403 STATUS_ACCESS_DENIED`, post-recovery `/poll = 200 null`, replay `/submit = 200 duplicate: true`, `duplicate_receipt_count = 0`, `render_invocations = 0`.
- **Measured RTO / RPO**: RTO to `/health` 200 = **`151.13 ms`** | RTO to owner `/status` 200 = **`294.64 ms`** | Observed RPO = **`0`**.
