# GLOW Web Host `/mcp-v2` — Schema 1.3 Pilot Report (`glow_report_system_audit`)

**Status:** READY FOR HYA CROSS-AUDIT VIA KIT (**NO self-scoring**, per `SELF_REVIEW != INDEPENDENT_AUDIT`).

## 1. `/mcp-v2` Measured Ownership & Branch State
- **Home GitHub repo:** `digitaltavi-source/GLOW-WEB-HOST` (`PUBLIC`)
- **Active branch:** `refs/heads/sandbox` (base commit `7df569a3421717895382426f86a0ed38a37bfae8`)
- **`main` branch:** untouched at `df3ae5fb56abffff904aff95c2a113090a8d573f`
- **Local repo `/glow/platform/GLOW-WEB-HOST`:** untouched (all work done in isolated `/tmp/` clone and cleaned up afterward)
- **Existing `src/`, `tests/`, `dist/`, `package.json`, `HOST_EXPORT_PARITY_MANIFEST.json`:** untouched 100% byte-for-byte
- **Local `/home/vernon/glow/mcp-queue-v2`:** separate stdlib stdio builder queue (`get_next_job`, `report_result`), NOT the `/mcp-v2` HTTP endpoint (left untouched).

## 2. All Existing `/mcp-v2` Write Tools (`readOnlyHint: false` in `src/server.ts`)
| Tool | `destructiveHint` | `openWorldHint` | Scope / Risk Summary |
| --- | --- | --- | --- |
| `glow_report_system_audit` **(SELECTED)** | `false` | `false` | Records reporter-supplied audit JSON only (`REPORTER_SUPPLIED`). Does not advance phases, issue GE receipts, close defects, fetch external URLs, or run builds/browsers. |
| `glow_get_factory_work` | `false` | `false` | Mutates/pulls bounded private work package state. |
| `glow_submit_capability_contributions` | `false` | `false` | Binds capability contributions to active mission/work state. |
| `glow_next_factory_control` | `false` | `false` | Broad multi-action router across Factory operations (higher blast radius). |
| `glow_register_factory_artifact` | `false` | `false` | Uploads raw H2 artifact bytes (`web.evidence.admit`). |
| `glow_register_factory_evidence` | `false` | `false` | Admits CAPABILITY/ASSURANCE evidence and issues server-issued GE (`web.evidence.admit`). |
| `glow_next_factory_accept_phase` | `false` | `false` | High-risk H1/H2/H3 phase approval (`web.accept`). |
| `glow_execute_bespoke_website` | `false` | `false` | Heavy V2 website build + binary bundles + Headless Chrome TQC. |
| `glow_register_factory_artifact_file` | `false` | **`true`** | Fetches external HTTPS files + uploads bytes (highest transport/network risk). |

### Selection Rationale
`glow_report_system_audit` is the **lowest-risk existing write tool** on `/mcp-v2` (`destructiveHint: false`, `openWorldHint: false`, purely reporter-supplied observation record). It also directly benefits from Schema 1.3 because upstream `src/system-audit.ts` (`createSystemAuditExecutor`) currently mints a fresh `request_id: randomUUID()` on every call with no atomic idempotency, durable receipt, or disk reconciliation.

## 3. Schema 1.3 Pilot Files & SHA256
- `experiments/schema13-system-audit/schema13_system_audit.py`: `30834064aba8e64d939c242f4c4ad51414fb2b00254f4f5e0ab2ae6f98293be3`
- `experiments/schema13-system-audit/test_schema13_system_audit.py`: `3d9c0c862a589b03a29a617ef86b9e6d075ab9d4f24959844fbdda359422f735`

## 4. Guarantees Implemented (0-Credit Isolated Python Stdlib)
- **4 required core fields** (`job_id`, `idempotency_key`, `snapshot_hash`, `receipt_ref`) separated from `connector_effectful` (`budget_cap`, `budget_cap_reason`, `custody`; fail-closed on unknown keys) and harmless `connector_metadata` (`client_note`, `trace_id`, `label`, `debug_tag`).
- **Strict `budget_cap == int(0)`** enforced at both `approve()` and `submit()` (rejects `-1`, `1`, `10`, `0.0`, `True`, `False`, `"0"`, `None` with `INVALID_BUDGET_CAP` before writing locks/disk).
- **Atomic idempotency & conflict protection** (`store.json.lock` + `.exec_locks/<job_id>.lock` + `.partial` -> `fsync` -> `os.replace` + dir `fsync`):
  - same key + same payload/effectful = 1 job / 1 effect / 1 artifact / 1 receipt / 1 bkey / 1 idem
  - same key + different payload or effectful option = `IDEMPOTENCY_CONFLICT`
  - different key + same business identity = `BUSINESS_KEY_CONFLICT`
  - harmless metadata change on same key = replays original receipt cleanly
- **Honest receipt:** `cost=0`, `charges=0`, `credits_used=0`, `finding_verification="REPORTER_SUPPLIED"`, `network_isolation={"status":"unmeasured","verified":False,"measured_in_this_run":False}` (no env-var self-promote).
- **Unified disk reconciliation & post-durable-receipt recovery:** cross-checks `audit_complete.json` (`schema_version`, `job_id`, `audit_id`, `plan_hash`, `snapshot_hash`, `payload_hash`, `effect_id`, `record_path`, `record_sha256`); valid marker delivers once without re-executing; tampered/missing marker holds (`RECONCILIATION_REQUIRED`, 0 receipt, 0 overwrite).

## 5. Exact Test Command & Raw Results (`vernon-MS-7E24`, Linux 7.0.0-48-generic, Python 3.14.4)
```bash
cd experiments/schema13-system-audit
python3 -m unittest test_schema13_system_audit.py -v   # EXIT_TESTS=0
```
- **Result:** **12/12 PASS** (`Ran 12 tests in 0.346s — OK`, `EXIT_TESTS=0`).
- **Disk counts (happy path & post-durable-receipt recovery):** `jobs_count=1, effects_count=1, artifacts_count=1, receipts_count=1, business_keys_count=1, idem_keys_count=1`.
- **Write scope verification:** exact 5 files inside watched runtime root (`store.json`, `store.json.lock`, `.exec_locks/<job_id>.lock`, `audits/<job_id>/system_audit.json`, `audits/<job_id>/audit_complete.json`), 0 unexpected entries inside watched parent; outside watched scope is **`unmonitored`**.
- **Client counters:** `network_calls=0, provider_calls=0, charges=0, credits_used=0`.

## 6. Limits & Handoff
- Isolated pilot harness only; live OAuth endpoint (`src/server.ts` / `src/system-audit.ts`) was **not** modified or invoked.
- Ready for **Hya cross-audit via Kit**. **No self-score assigned.**
