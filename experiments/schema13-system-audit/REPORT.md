# GLOW Web Host `/mcp-v2` — Schema 1.3 Real TS Wiring Report (`glow_report_system_audit`, P1-01 & P1-02)

**Status:** READY FOR HYA RE-AUDIT VIA KIT (**NO self-scoring**, per `SELF_REVIEW != INDEPENDENT_AUDIT`).

## 1. Scope & Branch Receipt
- **Repository:** `digitaltavi-source/GLOW-WEB-HOST` (`PUBLIC`)
- **Branch:** `refs/heads/sandbox`
- **Base commit (prior Hya audit):** `1b8bb5c5e01e8734058e1068da781ee0b4176621` (**CHANGES** — TECHNICAL 76, QUALITY 66; P1-01 & P1-02)
- **`main` branch:** untouched at `df3ae5fb56abffff904aff95c2a113090a8d573f`
- **Local `/glow/platform/GLOW-WEB-HOST`:** untouched (isolated `/tmp/` clone, cleaned up afterward).
- **Files modified in this commit (5 total):**
  1. `src/system-audit.ts`
  2. `src/server.ts` (minimal wiring for `SystemAuditToolInputSchema` and `lookupReceipt` in `glow_get_system_audit`)
  3. `tests/system-audit.test.ts`
  4. `experiments/schema13-system-audit/REPORT.md`
  5. `LOGBOOK.md`
- **Note on `HOST_EXPORT_PARITY_MANIFEST.json`:** left untouched on purpose because we did not mutate other host files or promote to `main`.

## 2. Root-Cause Fixes Implemented on the Real TypeScript MCP Path
### P1-01 — Durable Atomic Idempotency Lock + Receipt Store + Reconciliation Lookup
- Replaced `request_id: randomUUID()` in `src/system-audit.ts` (`createSystemAuditExecutor`) with a deterministic `job_id` + `request_id` bound to `idempotency_key` and canonical `payload_hash`.
- Wired atomic durable filesystem persistence (`SystemAuditReceiptStore`: `.partial` → `fsync` → `rename` → dir `fsync` + exclusive `store.json.lock`).
- Enforces 4 required core fields (`job_id`, `idempotency_key`, `snapshot_hash`, `receipt_ref`) separated from optional `connector_options` (`budget_cap: 0`, `budget_cap_reason`, `custody`, plus harmless `metadata` excluded from `payload_hash`).
- Same `idempotency_key` + same payload/effectful options → **1 backend write, 1 durable receipt** (`replayed: true`, same `job_id`/`request_id`/`receipt_ref`).
- Same `idempotency_key` + different payload or different effectful option → **`IDEMPOTENCY_CONFLICT`**, 0 writes, no overwrite.
- Different `idempotency_key` + same business identity → **`BUSINESS_KEY_CONFLICT`**, 0 writes, no double effect.
- Read-only reconciliation lookup (`reportSystemAudit.lookupReceipt` wired into `glow_get_system_audit`) supports lookup by `audit_id`, `receipt_ref`, `idempotency_key`, or `job_id` (owner-scoped to `actor.actor_id`) without creating or modifying any record.
- Honest receipt fields: `cost: 0`, `charges: 0`, `credits_used: 0`, `finding_verification: "REPORTER_SUPPLIED"`, `network_isolation: { status: "unmeasured", verified: false, measured_in_this_run: false }`.

### P1-02 — Authoritative, Scoped, Expiring Approval Enforcement
- Added `issueSystemAuditApproval` and `verifySystemAuditApproval` (HMAC-SHA256 with `crypto.timingSafeEqual` against server-side `trustedIssuers` registry — NO self-declared boolean!).
- Strictly binds and verifies before **any** new write or backend call:
  - trusted `issuer` (`APPROVAL_ISSUER_UNTRUSTED`) & valid signature (`APPROVAL_SIGNATURE_INVALID`)
  - exact `version === "1.3"` (`APPROVAL_VERSION_MISMATCH`)
  - exact `operation === "glow_report_system_audit"` (`APPROVAL_OPERATION_MISMATCH`)
  - exact `actor_id` (`${iss}#${sub}`) (`APPROVAL_ACTOR_MISMATCH`)
  - exact `snapshot_hash` (`APPROVAL_SNAPSHOT_MISMATCH`)
  - strict integer `budget_cap === 0` (`INVALID_BUDGET_CAP`)
  - strict expiration `expires_at > nowSec` (`APPROVAL_EXPIRED`)
- Any failure rejects with **0 writes** (0 jobs, 0 receipts, 0 backend calls).
- Replay and read/reconciliation lookup of an **already-committed** old receipt succeed **after** the original approval expires with **0 extra writes**.

## 3. Exact Build & Test Results (`vernon-MS-7E24`, Linux 7.0.0-48-generic, Node v24.22.3)
```bash
npm run build                                 # EXIT_BUILD=0 (PUBLIC_DIST_CLEAN=PASS, PUBLIC_DIST_TEST_PARITY=PASS, 31 test files)
node --test dist/tests/system-audit.test.js   # EXIT_SYSTEM_AUDIT_TEST=0 (8/8 PASS, 130.44ms)
node --test dist/tests/*.test.js              # EXIT_FULL_TEST=0 (153/153 PASS, 956.65ms)
```
- Verified write counts:
  - Valid approval + replay: `calls=1`, `jobs_count=1, idem_keys_count=1, business_keys_count=1, receipts_count=1, audits_count=1`.
  - Conflict cases (`IDEMPOTENCY_CONFLICT`, `BUSINESS_KEY_CONFLICT`): `calls=1`, `receipts_count=1`.
  - All 12 approval/budget rejection cases: `calls=0`, `0/0/0/0/0` on disk.
  - Post-expiry replay & lookup (`byRef`/`byIdem`/`byJob`/`byAudit`): `calls=1`, `1/1/1/1/1` on disk.

## 4. Handoff
- Ready for **Hya re-audit via Kit**. **No self-score assigned.**
