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


## Invariant #1 & #2 Root-Cause Fix (base `d511826fbe2f421402d81b409a50538c49b15aa2`)

### Scope
- Modified: `src/system-audit.ts`, `tests/system-audit.test.ts`, `experiments/schema13-system-audit/REPORT.md`, `LOGBOOK.md`.
- Untouched: `src/server.ts`, `main` (`df3ae5fb56abffff904aff95c2a113090a8d573f`), local `/glow/platform/GLOW-WEB-HOST`.
- Zero live production calls, zero customer data, zero credit spend.

### Root-Cause Fixes
1. **Invariant #1 — Ambiguous crash/lost-response window between writer effect and receipt commit (`src/system-audit.ts`)**:
   - Extended `StoredJob.state` with `'pending_reconcile'` plus optional `pending_reason` and `updated_at`.
   - Inside `store.withLock(...)`, **before** invoking `write(...)`, persist an atomic durable `state: 'in_flight'` intent record (`jobs[jobId]`, `idem_keys[idempotencyKey]`, `business_keys[businessKey]`) to disk via `atomicWriteJson` (`.partial` → `fsync` → `rename` → dir `fsync`).
   - Wrap `write(...)` and final receipt `commit(next)` in `try/catch`: on any post-intent writer error, timeout, lost response, or receipt commit failure, **never** roll back to missing; atomically transition to `state: 'pending_reconcile'` and throw `RECONCILIATION_REQUIRED`.
   - On resend/restart (same `idempotency_key` OR different `idempotency_key` matching `business_key`), any non-`'delivered'` state (`in_flight`, `pending_reconcile`, or unknown) throws `RECONCILIATION_REQUIRED` with **0 duplicate writes**.
2. **Invariant #2 — Re-check approval expiration AT the write point inside the lock (`src/system-audit.ts`)**:
   - Inside `store.withLock(...)`, immediately **after** checking existing durable records (so replay/lookup of already-committed receipts still succeeds after expiry) and immediately **before** persisting the `in_flight` intent and invoking `write(...)`, re-read `const nowAtWritePoint = nowFn()`.
   - Re-verify `evidenceAdmissionActor(auth, nowAtWritePoint)` and `verifySystemAuditApproval({ ..., nowSec: nowAtWritePoint })` (scope, actor, operation, `snapshot_hash`, strict integer `budget_cap === 0`, and `expires_at > nowAtWritePoint`).
   - If expired while waiting on the lock: throw `APPROVAL_EXPIRED` with **0 effects, 0 writes, 0 receipts, and no `in_flight` record left behind**.
   - `created_at`, `updated_at`, and `committed_at` use `nowAtWritePoint`.

### Measured Build & Test Results (`vernon-MS-7E24`, `Linux 7.0.0-48-generic`, `Node v24.22.3`, `npm 11.19.1`)
- Note: initial `npm run build` exited `2` due to 3 `TS2532` strict-index checks (`preJobs[0].state` / `jobsAfterFail[0].state`) in `tests/system-audit.test.ts`; fixed with non-null assertions immediately after `assert.equal(..., 1)`.
- `npm run build`: **EXIT_BUILD=0** (`PUBLIC_DIST_CLEAN=PASS`, `PUBLIC_DIST_TEST_PARITY=PASS`, `PUBLIC_SOURCE_TEST_FILE_COUNT=31`).
- `node --test dist/tests/system-audit.test.js`: **12/12 PASS** (`0` fail, `250.396682ms`, **EXIT_SYSTEM_AUDIT_TEST=0**).
- `node --test dist/tests/*.test.js`: **157/157 PASS** (`0` fail, `887.25175ms`, **EXIT_FULL_TEST=0**).

### Verified File SHA256s
- `src/system-audit.ts`: `2098f2ed2908e9bc2f21594df88cb6a1790e5ef180a7d684d2ef5cdcb3b874ce`
- `tests/system-audit.test.ts`: `a5474e7a3d3b9d664af95a44c457a2abb2f7602f9a0415da51199a4bbe369b6d`

### Audit Status
- **NO self-scoring** (`SELF_REVIEW != INDEPENDENT_AUDIT`). Ready for Hya re-audit via Kit.


## 3rd-Round Root-Cause Kaizen (base `00b77031bea520b0f90fc76b736cae71cc7012d9`)

### Scope
- Modified: `src/system-audit.ts`, `tests/system-audit.test.ts`, `experiments/schema13-system-audit/REPORT.md`, `LOGBOOK.md`.
- Untouched: `src/server.ts`, `main` (`df3ae5fb56abffff904aff95c2a113090a8d573f`), local `/glow/platform/GLOW-WEB-HOST`.
- Zero live production calls, zero customer data, zero credit spend.

### Root-Cause Kaizen Fixes (Closing Both Defect Classes Completely)
1. **Gap #1 — Real OS `SIGKILL` crash after 1 writer effect & before receipt commit + stale lock recovery**:
   - `SystemAuditReceiptStore.withLock` now persists `{ pid: process.pid, created_at: Date.now() }` into `store.json.lock` (`fsync`), and on `EEXIST` inspects whether the lock owner PID is confirmed dead (`ESRCH` via `process.kill(pid, 0)`) to reclaim stale locks left behind by `SIGKILL` before retrying.
   - Added real subprocess `SIGKILL` test via `child_process.spawn` running `dist/src/system-audit.js`: child acquires lock, persists durable `in_flight` intent, writes real disk effect marker `effect.count = 1`, and executes `process.kill(process.pid, 'SIGKILL')` before `commit(receipt)`. Parent asserts `signal === 'SIGKILL'`, `effect.count === '1'`, `state === 'in_flight'`, `store.json.lock` present, then opens a fresh executor (recovering the stale lock) and resends with both the same and an alternate `idempotency_key`: both throw `RECONCILIATION_REQUIRED`, `restartCalls === 0`, `effect.count` remains `'1'`, disk `1/1/1/0/0`.
2. **Gap #2 — Canonical `assertAuthorizedAt()` guard before `in_flight` sync AND immediately after `in_flight` `fsync` (pre-effect) with clean rollback when 0 effect occurred**:
   - Extracted single canonical `assertAuthorizedAt()` inside `execute` evaluating fresh `nowFn()`, `evidenceAdmissionActor(auth, ts)`, and `verifySystemAuditApproval({ ..., nowSec: ts })`.
   - Called before persisting `in_flight` intent (0 disk writes on failure), **and called again immediately after `in_flight` `fsync` completes and right before entering `write(...)`**.
   - If the post-`in_flight`-sync / immediate pre-effect guard fails (guaranteed 0 writer effect occurred), atomically roll back `store.json` to pre-intent `state` (removing un-dispatched `job`, `idem_key`, and `business_key`) and throw `APPROVAL_EXPIRED`, leaving **`0/0/0/0/0`** on disk (no fake `in_flight` record).
   - Added optional backwards-compatible 4th argument `beforeEffectGuard?: () => void` to `Write` so writers can invoke the same guard right before their side-effect syscall.
   - Once `write(...)` is entered, **never** roll back on error/timeout/crash — always preserve `in_flight` / `pending_reconcile` for reconciliation.

### Measured Build & Test Results (`vernon-MS-7E24`, `Linux 7.0.0-48-generic`, `Node v24.22.3`, `npm 11.19.1`)
- `npm run build`: **EXIT_BUILD=0** (`PUBLIC_DIST_CLEAN=PASS`, `PUBLIC_DIST_TEST_PARITY=PASS`, `PUBLIC_SOURCE_TEST_FILE_COUNT=31`).
- `node --test dist/tests/system-audit.test.js`: **15/15 PASS** (`0` fail, `419.427487ms`, **EXIT_SYSTEM_AUDIT_TEST=0**).
- `node --test dist/tests/*.test.js`: **160/160 PASS** (`0` fail, `1005.192279ms`, **EXIT_FULL_TEST=0**).

### Verified File SHA256s
- `src/system-audit.ts`: `9caf267ab9584b3238b70c1b103fe0be5872415bc62b60d1aa3e2ac41a84e8ab`
- `tests/system-audit.test.ts`: `6d915a6f4735ed5edccc03ca7f84cabb86f7212101a8d4dc4e1acdac44ac1ee3`

### Audit Status
- **NO self-scoring** (`SELF_REVIEW != INDEPENDENT_AUDIT`). Ready for Hya re-audit via Kit.


## `MCP-V2-KAIZEN-02` — Single SQLite Source of Truth (base `f293b04a3cfb0cbad6c1a1a3520410fefbe42817`)

### Scope & Environment
- Node built-in `node:sqlite` (`DatabaseSync`, SQLite `3.54.1`) + native `@types/node/sqlite.d.ts` verified on `vernon-MS-7E24` (`Node v24.22.3`, `npm 11.19.1`). Zero external npm packages added.
- Modified: `src/system-audit.ts`, `tests/system-audit.test.ts`, `experiments/schema13-system-audit/REPORT.md`, `LOGBOOK.md`.
- Untouched: `src/server.ts`, `main` (`df3ae5fb56abffff904aff95c2a113090a8d573f`), local `/glow/platform/GLOW-WEB-HOST`.
- Zero live writes, zero providers, zero customer data, zero credits.

### Architectural Changes
1. **Removed PID-based lock reclamation completely**: deleted `store.json`, `store.json.lock`, `atomicWriteJson`, `fsyncDir`, `tryReclaimStaleLock`, and `process.kill(pid, 0)`.
2. **Single SQLite source of truth** (`system-audit.sqlite`, `WAL`, `synchronous=FULL`, `foreign_keys=ON`, `PRAGMA busy_timeout = 2000`):
   - Writes both `audit_records` AND `audit_receipts` inside **one `BEGIN IMMEDIATE` transaction** (write lock acquired before reading decision state).
   - Exceeding 2s busy wait returns **`BUSY`** with zero fallback write path.
   - Database-level `UNIQUE (actor_id, operation, idempotency_key)` and `UNIQUE (actor_id, operation, business_key)` on both tables.
3. **Unreadable / corrupt / inconsistent DB handling**:
   - Returns **`RECONCILIATION_REQUIRED`**; never auto-deletes locks, never auto-imports legacy JSON store, never calls an external writer.
4. **Store-level approval & clock enforcement AT the SQL `INSERT` statement**:
   - Production default uses SQLite native `unixepoch('now')` (optional `testNowSeconds` registers SQLite function `store_clock_now()` strictly for deterministic boundary tests).
   - `INSERT INTO audit_records ... SELECT ... WHERE <store_now> < ?` enforces strict inequality: **`store_now == expires_at` is EXPIRED (`0/0`)** with `ROLLBACK`.
   - Post-expiry `lookupReceipt` succeeds for matching `actor_id` (`0` writes) and throws `RECEIPT_FORBIDDEN` for wrong `actor_id` (`0` writes).

### Measured Build & Test Results (`vernon-MS-7E24`)
- `npm run build`: **EXIT_BUILD=0** (`PUBLIC_DIST_CLEAN=PASS`, `PUBLIC_DIST_TEST_PARITY=PASS`, `PUBLIC_SOURCE_TEST_FILE_COUNT=31`).
- `node --test dist/tests/system-audit.test.js`: **12/12 PASS** (`0` fail, `2881.028039ms`, **EXIT_SYSTEM_AUDIT_TEST=0**).
- `node --test dist/tests/*.test.js`: **157/157 PASS** (`0` fail, `3684.844224ms`, **EXIT_FULL_TEST=0**).
- Before/after durable SQLite row counts (`audit_rows/receipt_rows`):
  - `K02-01`: `0/0` → `1/1` (0 external writer calls)
  - `K02-02`: `0/0` → `1/1` (replay, `IDEMPOTENCY_CONFLICT`, `BUSINESS_KEY_CONFLICT`)
  - `K02-03`: 2-proc concurrent race `0/0` → `1/1` (identical receipt)
  - `K02-04`: `SIGKILL` before `COMMIT` `0/0` → `0/0`; 2-proc concurrent recovery → `1/1`
  - `K02-05`: `SIGKILL` after `COMMIT` before response `0/0` → `1/1`; resend → `1/1` (`replayed: true`)
  - `K02-06`: Lock wait >2s (`2083ms`) → `BUSY`, `0/0`
  - `K02-07`: Corrupt SQLite DB → `RECONCILIATION_REQUIRED`, `externalCalls=0`, legacy JSON & sentinel lock untouched
  - `K02-08`: Wait-expired (`0/0`), SQL-layer expired (`0/0`), exact `now == expires_at` (`0/0`), valid `now < expires_at` (`1/1`)
  - `K02-09`: 14 reject cases (missing, expired, `==`, untrusted issuer, bad sig, wrong scope/op/actor/hash, `budget_cap != 0`) → `0/0`
  - `K02-10`: Post-expiry lookup owner=OK, wrongOwner=`RECEIPT_FORBIDDEN`, `1/1`
  - `K02-11` / `K02-12`: Auth gates `0/0` + schema validation PASS

### Baseline Test Mapping (`15/15` → `12/12`, `160/160` → `157/157`)
- Removed 3 JSON/PID-lock-specific tests (`in_flight` lost-response, simulated SIGKILL leaving `in_flight` JSON, post-`in_flight` rollback) because `store.json` + PID locks are completely removed per `MCP-V2-KAIZEN-02`.
- Replaced with stronger SQLite `BEGIN IMMEDIATE` + real 2-process tests (`K02-03`, `K02-04`, `K02-05`, `K02-06`, `K02-07`, `K02-08`).

### Verified File SHA256s
- `src/system-audit.ts`: `5eaf0627517ed9bdcd6c8feb886c7445522aaa6eea208ec325c9be6fdbb99c1c`
- `tests/system-audit.test.ts`: `30b3bdd04455441763993c7d714312f20d9fe126634e6cee3392c4e8fba97f2b`

### Audit Status
- **NO self-scoring** (`SELF_REVIEW != INDEPENDENT_AUDIT`). Ready for Hya re-audit via Kit.
