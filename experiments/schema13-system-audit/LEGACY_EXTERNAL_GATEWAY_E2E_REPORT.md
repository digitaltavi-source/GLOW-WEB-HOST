# Legacy External Hostinger Gateway Single-Job E2E Report

- **Date (UTC):** 2026-12-21
- **Host:** `vernon-MS-7E24` (`Linux 7.0.0-48-generic #48-Ubuntu`)
- **Repo / Branch:** `digitaltavi-source/GLOW-WEB-HOST` `sandbox` (base `451cdc6354219795673584e7c0cd9637c66b47d9`)
- **Protected Branch:** `main` untouched at `df3ae5fb56abffff904aff95c2a113090a8d573f`
- **External Gateway:** `https://peachpuff-frog-205135.hostingersite.com/glow-gateway` (`contract_version: "glow-staging-1.0.0"`, `mode: "HOSTINGER_DURABLE_DRY_RUN"`, `credit: 0`)
- **Scope:** Exactly **ONE** synthetic 0-credit job submitted from the sender side via the **external Hostinger gateway**. Zero code changes (`src/`, `tests/`, `dist/`, `.py`, `.ts` untouched), zero customer data touched, zero credits spent, zero secrets/tokens leaked (all HMAC signatures/tokens redacted).
- **Audit Note:** **No self-scoring** (`SELF_REVIEW != INDEPENDENT_AUDIT`). Ready for Hya verification via Kit.

## 1. Read-Only Pre-Flight Inspection
- Gateway files inspected in `/home/vernon/glow/hostinger-gateway/`: `index-hau-ky-candidate.php`, `poller_hau_ky.py`, `accept_hau_ky.py`, `poller_hau_ky.log`.
- Authorized sender credential files verified present (contents never printed):
  - `~/.glow-gateway-secret`: `-rw-------`, `65` bytes (`[REDACTED]`)
  - `~/.glow-hau-ky-mcp-tokens`: `-rw-------`, `168` bytes (`[REDACTED]`)
- Gateway `/health` (`HTTP 200`): `{"ok":true,"contract_version":"glow-staging-1.0.0","factories":["v2","v3","hau-ky"],"mode":"HOSTINGER_DURABLE_DRY_RUN","credit":0,"secret_configured":true,"state_writable":true,"pollers":{"hau-ky":{"age_sec":56,"alive":true,"hau_ky_ok":true,"green":true}}}`
- Target project: existing synthetic test project `proj-d8701b44ad06` (`SYNTHETIC-RECOVERY-TEST-0CREDIT`). Pre-existing `proj-5c839a280506` untouched.
- Pre-check `g1-data/renders/proj-d8701b44ad06/render-meta.json` SHA256: `23481e709baef260ef510147af8c03c123647d89b2e9c7fccc0db9940652c06f`.
- Pre-check `poller_hau_ky.log` line count: `3104`.

## 2. Single-Job Hop-by-Hop Trace (`JOB-b2f017dda828c257`)

- **Total jobs submitted:** `1` (no second job, no retries)
- **Job ID:** `JOB-b2f017dda828c257`
- **Idempotency Key:** `ext-e2e-hau-ky-1797854303`
- **Factory / Step:** `hau-ky` / `HAU_KY_PROPOSE`
- **Payload:** `{"project_id":"proj-d8701b44ad06","command":{"type":"text.set_options","params":{"effect":"none"},"base_revision":1}}`
- **Credit Ceiling:** `0`

### Hop 1 — Sender Submit (`POST /submit`, signed HMAC-SHA256 `[REDACTED]`)
- **Timestamp:** `2026-12-21T11:58:23Z`
- **HTTP Status:** `200`
- **Response:** `{"credit": 0, "duplicate": false, "job_id": "JOB-b2f017dda828c257", "ok": true, "receipt_hash": "bac4cd2a377e83a0315166d4e6f3d5ff07231838bcf40f5e15832b728e442e2", "receipt_seq": 13, "status": "PENDING"}`

### Hop 2 — Gateway Ledger Initial Check (`POST /status`)
- **Timestamp:** `2026-12-21T11:58:24Z`
- **HTTP Status:** `200`
- **Response:** `{"attempts": 0, "completed_at": null, "created_at": "2026-12-21T11:58:24+00:00", "factory": "hau-ky", "job_id": "JOB-b2f017dda828c257", "ok": true, "receipt_seq": 13, "result": null, "status": "PENDING", "step": "HAU_KY_PROPOSE"}`

### Hop 3 — Real Cron Poller Pickup (`/home/vernon/glow/hostinger-gateway/poller_hau_ky.log`)
- Poller waited naturally for the `* * * * *` cron tick (polled `PENDING` at `11:58:29Z`..`11:59:00Z`, picked up at `11:59:02Z`).
- **Exact log line (`L3105`):**
  `[["heartbeat", 200, true], ["JOB-b2f017dda828c257", 200, "COMPLETED"]]`

### Hop 4 — Result Returned & Sender Receipt Lookup (`POST /status` final)
- **Timestamp:** `2026-12-21T11:59:05Z` (`completed_at: "2026-12-21T11:59:02+00:00"`)
- **HTTP Status:** `200`
- **Status:** `COMPLETED` (`attempts: 0`, `receipt_seq: 13`, `mode: "HAU_KY_MCP"`, `credit: 0`)
- **Receipt Summary:** `{"command_hash": "46c3a6c71cf56831b0a2222d609767e1b787fd0a72f30c45b7693c86a98de651", "job_id": "JOB-b2f017dda828c257", "revision": 1, "step": "HAU_KY_PROPOSE", "tool": "hau_ky.propose"}`
- **Receipt File Verification:**
  - `name`: `hau-ky-receipt-JOB-b2f017dda828c257.json`
  - `bytes`: `626`
  - `sha256` (reported): `189b258a49d048f1d3a78d0476a8c20589ee8b2660a46bdec4c33faa4c53163a`
  - `sha256` (calculated from decoded `content_b64`): `189b258a49d048f1d3a78d0476a8c20589ee8b2660a46bdec4c33faa4c53163a`
  - `sha_match`: **`true`**
- **Decoded `mcp_result`:**
  `{"command_hash": "46c3a6c71cf56831b0a2222d609767e1b787fd0a72f30c45b7693c86a98de651", "diff": {"text_options": {"dual": true, "effect": "none", "glossary": {}, "translations": []}}, "new_revision": 1, "origin_chain": ["gw-65f61c240f2a"], "plan_hash": "900e347da555a4cd2f4a36edfa71ca707a140bc246d8b0b0ccef8232fa4c70b4", "status": "proposed"}`

## 3. Cost, QC, and Render Count (Honest Gate)

- **Provider cost proof (`0` credits):**
  - Gateway `/health`: `"credit":0`
  - Gateway `/submit`: `"credit":0` (`credit_ceiling: 0`; non-zero rejected by gateway with `403 CREDIT_NOT_ALLOWED`)
  - Gateway `/status` result: `"credit":0`
  - Decoded receipt JSON: `"credit": 0`
- **Receipt integrity check:** `sha_match: true` (`189b258a49d048f1d3a78d0476a8c20589ee8b2660a46bdec4c33faa4c53163a`), `origin_chain: ["gw-65f61c240f2a"]`.
- **Render count via external gateway:** **`0`** (post-check `render-meta.json` SHA256 unchanged: `23481e709baef260ef510147af8c03c123647d89b2e9c7fccc0db9940652c06f`).
- **Honest gate — why render/video-QC did NOT execute via this external gateway job:**
  - The external gateway is in `HOSTINGER_DURABLE_DRY_RUN` mode (`credit: 0`) and supports 3 `hau-ky` steps: `HAU_KY_GET_PROJECT` (read-only), `HAU_KY_PROPOSE` (propose-only, returns `command_hash`/`plan_hash`, no render), and `HAU_KY_FACTORY_SUBMIT` (requires a separate approver's `approval_token` — poller enforces `approver != executor` and never self-approves).
  - Video render parity QC through the external Hostinger gateway is therefore **`unmeasured via external gateway`** (the prior direct `127.0.0.1:8771` synthetic render test `render-2b207ef59751` in commit `451cdc63` is NOT substituted for this hop).
  - No second job was submitted and no code was modified.
