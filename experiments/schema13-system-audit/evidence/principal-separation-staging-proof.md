# Server-Side Principal Separation & Strict Approval Binding — Staging Proof

> **Status**: `HOLD — chờ Hya kiểm lại` (`SELF_REVIEW != INDEPENDENT_AUDIT`, no self-scoring).
> **Scope**: Isolated candidate route `/glow-gateway-4locks/` ONLY (live `/glow-gateway/` untouched, real poller untouched, `main` untouched at `df3ae5fb56abffff904aff95c2a113090a8d573f`).
> **Render safety**: Executed via Hostinger `/usr/bin/php-cgi` (PHP 8.3.38) against the **exact deployed `index.php`** (`f75476f807aba6d4a504ce588cffe1b10269fff31070b21c44ac2d5ef78c36c9`) using an ephemeral isolated staging dir + `GLOW_GATEWAY_4LOCKS_RENDER_DISABLED=1`. **`render_invocations = 0`**. Staging dir deleted immediately after verification.

## 1. Root-Cause Design (Zero Tokens / Secrets / Hashes in State or Audit Logs)
- Server-side principal registry outside webroot (`$HOME/.glow-gateway-4locks-principals.json`, `0o600`).
- `auth_principal()` derives `principal_id`, `role`, and `scopes` strictly from `X-Glow-Principal-Token` (compared via `hash_equals` on SHA-256 in memory); never trusts client-supplied IDs.
- Explicit client ID mismatch (`proposer_id`, `approver_id`, `worker_id`, `poller_id`) → `HTTP 403 PRINCIPAL_ID_MISMATCH`.
- `POST /approve` (`approve` scope only) issues a server-bound, single-use, TTL-limited approval record (`APR-...`) bound to `project_id`, `plan_hash`, `idempotency_key`, `credit_ceiling === 0`, `expires_at`, and `used: false`.
- Pairwise distinctness enforced server-side before job creation (`POST /submit`) and before claim (`POST /poll`): `proposer_id !== approver_id`, `proposer_id !== worker_id`, `approver_id !== worker_id`.
- Persists `proposer_id`/`role`/`scopes`/`auth_at`, `approver_id`/`role`/`auth_at`, `worker_id`/`role`/`scopes`/`auth_at`, `approval_id`, and redacted `audit_log` events.
- Secret check on staging `state.json`: **`CLEAN_ZERO_TOKENS_ZERO_HASHES_ZERO_SECRETS`**.

## 2. Backup, PHP 8.3 Lint & Deployment
- **Backup path (created before deploy)**: `$HOME/backups/glow-gateway-4locks-pre-psep-20261221/` (`index.php` SHA-256 `0bfb64c4fdb5a5eaa346f40a69bcacefef604a70badbcf830193cc96cd95999f`, `.htaccess` `139` B, `state/state.json` SHA-256 `9f337662a891c0cc11b29f5df0d98e0c4895c998f7fed336df32cde5fdbb2474`).
- **Rollback command**: `cp -p $HOME/backups/glow-gateway-4locks-pre-psep-20261221/index.php $HOME/domains/peachpuff-frog-205135.hostingersite.com/public_html/glow-gateway-4locks/index.php`
- **Hostinger PHP lint**: `PHP 8.3.38 (cli) (built: Dec 15 2026 00:00:00) (NTS)` → `No syntax errors detected`.
- **Deployed file**: `/home/u657408691/domains/peachpuff-frog-205135.hostingersite.com/public_html/glow-gateway-4locks/index.php` (SHA-256 `f75476f807aba6d4a504ce588cffe1b10269fff31070b21c44ac2d5ef78c36c9`).
- **Health check**: `GET /glow-gateway-4locks/health` → `HTTP 200`, `mode: HOSTINGER_4LOCKS_PRINCIPAL_SEP_V2`, `locks: {allowlist: true, zero_credit: true, qc_gate: true, separate_approve: true, server_principal_separation: true, strict_approval_binding: true}`.

## 3. Staging Verification Matrix (10/10 Passed, `render_invocations = 0`)
| Case | HTTP | Error / Result | Jobs Before | Jobs After | Jobs Delta | Render Delta |
|---|---:|---|---:|---:|---:|---:|
| `missing_credential` | `401` | `PRINCIPAL_AUTH_REQUIRED` | `0` | `0` | `0` | `0` |
| `wrong_scope_proposer_on_approve` | `403` | `PRINCIPAL_SCOPE_DENIED` | `0` | `0` | `0` | `0` |
| `client_id_mismatch` | `403` | `PRINCIPAL_ID_MISMATCH` | `0` | `0` | `0` | `0` |
| `proposer_eq_approver` | `403` | `SEPARATION_OF_DUTIES_PROPOSER_APPROVER` | `0` | `0` | `0` | `0` |
| `approval_wrong_plan_hash` | `403` | `APPROVAL_BINDING_MISMATCH` | `0` | `0` | `0` | `0` |
| `expired_approval` | `403` | `APPROVAL_EXPIRED` | `0` | `0` | `0` | `0` |
| **`allow_3_distinct_principals`** | **`200`** | **`CLAIMED` (`JOB-7d4c75028b0ab77e`, `APR-cc0a6ba4eb1e85f6`)** | **`0`** | **`1`** | **`+1`** | **`0`** |
| `reused_approval` | `403` | `APPROVAL_ALREADY_USED` | `1` | `1` | `0` | `0` |
| `proposer_eq_worker_on_poll` | `403` | `SEPARATION_OF_DUTIES_PROPOSER_WORKER` | `2` | `2` | `0` | `0` |
| `approver_eq_worker_on_poll` | `403` | `SEPARATION_OF_DUTIES_APPROVER_WORKER` | `3` | `3` | `0` | `0` |

## 4. Server-Authenticated 3-Principal Record (`JOB-7d4c75028b0ab77e`, Staging)
- `proposer_id`: `hk-proposer-01` (`role: proposer`, `scopes: ["propose","submit","read"]`, `proposer_auth_at: 2026-12-21T14:20:39+00:00`)
- `approver_id`: `hk-approver-01` (`role: approver`, `scopes: ["approve"]` bound via `POST /approve`, `approver_auth_at: 2026-12-21T14:20:39+00:00`, `approval_id: APR-cc0a6ba4eb1e85f6`, `approval_used: true`, `approval_used_by_job_id: JOB-7d4c75028b0ab77e`, `approval_expires_at: 2026-12-21T14:25:39+00:00`)
- `worker_id`: `hk-worker-01` (`role: worker`, `scopes: ["worker","read"]`, `worker_auth_at: 2026-12-21T14:20:39+00:00`)
- `render_disabled`: `true`

## 5. Post-Test Reconciliation (Zero Impact on Existing Evidence or Live Route)
- `$HOME/.glow-gateway-4locks-state/state.json` SHA-256: **`9f337662a891c0cc11b29f5df0d98e0c4895c998f7fed336df32cde5fdbb2474`** (identical to pre-deploy backup).
- `TOTAL_JOBS: 1`, `JOB_ID: JOB-5812f83b45b13c42`, receipt SHA-256: **`c7fa6f89747249c86222c9ce0393a62d778c5d9726d990a0e0ac7b476600332c`** (100% untouched).
- Live `/glow-gateway/health`: `HTTP 200`, `poller hau-ky alive/green`, `age_sec: 40` (100% untouched).
- `main` branch: `df3ae5fb56abffff904aff95c2a113090a8d573f` (100% untouched).
