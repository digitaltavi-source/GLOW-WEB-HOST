# V2.1 Complete Staging Chain & Sender-Bound `/status` Proof

> **Status**: `HOLD — chờ Hya kiểm lại` (`SELF_REVIEW != INDEPENDENT_AUDIT`, no self-scoring).
> **Scope**: Isolated candidate route `/glow-gateway-4locks/` ONLY (live `/glow-gateway/` untouched, real poller untouched, `main` untouched at `df3ae5fb56abffff904aff95c2a113090a8d573f`).
> **Render safety**: Executed via Hostinger `/usr/bin/php-cgi` (PHP 8.3.38) against exact deployed `index.php` (`a7fe3fdcfa495b811058dd8f6c65d6a422b4f4a09592806a6779ca19d775fe15`) on an ephemeral staging dir with `GLOW_GATEWAY_4LOCKS_RENDER_DISABLED=1`. **`render_invocations = 0`**.

## 1. Backup, PHP 8.3 Lint & Rollback
- **Backup path (before deploy)**: `$HOME/backups/glow-gateway-4locks-pre-v21-20261221/` (`index.php` SHA-256 `f75476f807aba6d4a504ce588cffe1b10269fff31070b21c44ac2d5ef78c36c9`, `.htaccess` `139` B, `state/state.json` SHA-256 `9f337662a891c0cc11b29f5df0d98e0c4895c998f7fed336df32cde5fdbb2474`).
- **Rollback**: `cp -p $HOME/backups/glow-gateway-4locks-pre-v21-20261221/index.php $HOME/domains/peachpuff-frog-205135.hostingersite.com/public_html/glow-gateway-4locks/index.php`
- **PHP lint**: `PHP 8.3.38 (cli)` → `No syntax errors detected`.
- **Health check**: `GET /glow-gateway-4locks/health` → `HTTP 200`, `mode: HOSTINGER_4LOCKS_PRINCIPAL_SEP_V2_1`, `locks.sender_bound_status: true`, `locks.replay_owner_isolation: true`.

## 2. Full 14-Step V2.1 Staging Chain (`JOB-7ca6c0fe84bd6b29`, `render_invocations = 0`)
| Step | HTTP | Error / Outcome | Jobs | Render Δ | Notes |
|---|---:|---|---|---|---|
| `1_approve` | `200` | `OK` | 0 → 0 (`Δ=0`) | `0` | `APR-a102bf8f83d3fc4f` (`hk-approver-01`) |
| `2_submit_owner` | `200` | `OK` | 0 → 1 (`Δ=1`) | `0` | `JOB-7ca6c0fe84bd6b29` seq `1` |
| `3_poll_worker` | `200` | `OK` | 1 → 1 (`Δ=0`) | `0` | `hk-proposer-01` ≠ `hk-approver-01` ≠ `hk-worker-01` |
| `4_complete_qc_fail` | `422` | `QC_GATE_FAILED` | 1 → 1 (`Δ=0`) | `0` | status `CLAIMED` |
| `5_complete_qc_pass_stub` | `200` | `COMPLETED` | 1 → 1 (`Δ=0`) | `0` | receipt `c923e60a7dc75b14…` (`548` B) |
| `6_status_owner_allow` | `200` | `OK` | 1 → 1 (`Δ=0`) | `0` | exact receipt returned |
| `7a_status_other_proposer` | `403` | `STATUS_ACCESS_DENIED` | 1 → 1 (`Δ=0`) | `0` | zero leak (`leaked_receipt=false`) |
| `7b_status_approver` | `403` | `PRINCIPAL_SCOPE_DENIED` | 1 → 1 (`Δ=0`) | `0` | zero leak (`leaked_receipt=false`) |
| `7c_status_worker` | `403` | `PRINCIPAL_SCOPE_DENIED` | 1 → 1 (`Δ=0`) | `0` | zero leak (`leaked_receipt=false`) |
| `7d_status_missing_cred` | `401` | `PRINCIPAL_AUTH_REQUIRED` | 1 → 1 (`Δ=0`) | `0` | zero leak (`leaked_receipt=false`) |
| `7e_status_id_mismatch` | `403` | `PRINCIPAL_ID_MISMATCH` | 1 → 1 (`Δ=0`) | `0` | zero leak (`leaked_receipt=false`) |
| `8a_replay_owner_exact` | `200` | `OK` | 1 → 1 (`Δ=0`) | `0` | `duplicate=true`, same hash/seq |
| `8b_replay_other_proposer_reject` | `403` | `IDEMPOTENCY_OWNER_MISMATCH` | 1 → 1 (`Δ=0`) | `0` | zero leak (`leaked_receipt=false`) |
| `8c_replay_owner_tampered_reject` | `409` | `IDEMPOTENCY_CONFLICT` | 1 → 1 (`Δ=0`) | `0` | zero leak (`leaked_receipt=false`) |

- **Audit log events recorded (`14`)**: `APPROVAL_ISSUED, JOB_SUBMITTED, JOB_CLAIMED, COMPLETE_REJECTED, JOB_COMPLETED, STATUS_READ, STATUS_ACCESS_DENIED, AUTH_REJECTED, AUTH_REJECTED, AUTH_REJECTED, AUTH_REJECTED, JOB_REPLAYED, REPLAY_REJECTED, REPLAY_REJECTED`
- **Secret check on staging `state.json`**: **`CLEAN_ZERO_TOKENS_ZERO_HASHES_ZERO_SECRETS`**

## 3. Staging Receipt (Byte-for-Byte, Secret-Clean)
- **File**: `experiments/schema13-system-audit/evidence/staging-v2-receipt-JOB-7ca6c0fe84bd6b29.json` (`548` B, UTF-8, synthetic/no-render)
- **Expected SHA-256**: `c923e60a7dc75b14ed67b68010275b463179d8b206cd51e9f1dd78b22f21c122`
- **Re-hash command**: `sha256sum experiments/schema13-system-audit/evidence/staging-v2-receipt-JOB-7ca6c0fe84bd6b29.json`

## 4. Post-Test Reconciliation
- `$HOME/.glow-gateway-4locks-state/state.json` SHA-256: **`9f337662a891c0cc11b29f5df0d98e0c4895c998f7fed336df32cde5fdbb2474`** (100% untouched).
- `TOTAL_JOBS: 1`, `JOB_ID: JOB-5812f83b45b13c42`, receipt SHA-256: **`c7fa6f89747249c86222c9ce0393a62d778c5d9726d990a0e0ac7b476600332c`** (100% untouched).
- Live `/glow-gateway/health`: `HTTP 200`, `poller hau-ky alive/green`, `age_sec: 52` (100% untouched).
- `main` branch: `df3ae5fb56abffff904aff95c2a113090a8d573f` (100% untouched).
