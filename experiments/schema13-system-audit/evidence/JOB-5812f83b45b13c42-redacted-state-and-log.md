# Redacted Evidence Log — `JOB-5812f83b45b13c42`

> **Status**: `HOLD — chờ Hya kiểm lại` (`SELF_REVIEW != INDEPENDENT_AUDIT`, no self-scoring).
> **Extraction mode**: Strictly read-only from Hostinger `$HOME/.glow-gateway-4locks-state/state.json` (size `2277` bytes, `seq: 1`, `total_jobs: 1`). Zero re-renders, zero new jobs, zero duplicate/rejected calls re-sent.

## 1. Redacted Hostinger Gateway State (`$HOME/.glow-gateway-4locks-state/state.json`)
- **Fields redacted**: `payload.approval_token` (replaced with `[REDACTED_APPROVAL_TOKEN]`), `X-Glow-Signature` (not stored in `state.json`), `~/.glow-gateway-secret`, and all token values in `~/.glow-hau-ky-mcp-tokens-4locks`.
- **Hostinger HTTP access log check**: `NO_DIR: /home/u657408691/logs`, `NO_DIR: /home/u657408691/domains/peachpuff-frog-205135.hostingersite.com/logs` (no separate Apache/LiteSpeed access log readable by `u657408691`).

```json
{
  "seq": 1,
  "total_jobs": 1,
  "job": {
    "job_id": "JOB-5812f83b45b13c42",
    "factory": "hau-ky",
    "step": "HAU_KY_FACTORY_RENDER",
    "status": "COMPLETED",
    "idempotency_key": "hk4l-ext-e2e-20261221135327",
    "body_hash": "0ac4e707edddf680fd68319415c842856942bbdafb9ecd451ec49599fd0cb069",
    "receipt_seq": 1,
    "receipt_hash": "5b1519d60c17526f05fdfeda402ec7a1f5e145178305809390ad542ff7e24dd6",
    "prev_hash": "GENESIS",
    "created_at": "2026-12-21T13:53:27+00:00",
    "claimed_at": "2026-12-21T13:53:27+00:00",
    "completed_at": "2026-12-21T13:53:31+00:00",
    "payload_redacted": {
      "approval_token": "[REDACTED_APPROVAL_TOKEN]",
      "note": "single-synthetic-0credit-external-4locks-e2e",
      "project_id": "proj-d8701b44ad06"
    },
    "result_summary": {
      "mode": "HAU_KY_MCP_4LOCKS",
      "credit": 0,
      "file_name": "JOB-5812f83b45b13c42-receipt.json",
      "file_bytes": 622,
      "file_sha256": "c7fa6f89747249c86222c9ce0393a62d778c5d9726d990a0e0ac7b476600332c"
    }
  }
}
```

## 2. Chronological Event Trace (Direct vs Inferred vs Missing)
| Step / Endpoint | Timestamp (UTC) | HTTP / Outcome | `job_id` / `receipt_seq` | Source |
|---|---|---|---|---|
| Driver start | `2026-12-21T13:53:26Z` | start | — | `direct runtime (driver output)` |
| 5 pre-run block checks | `missing/not recorded at runtime` | `403`/`SEPARATION_OF_DUTIES` | no job created | `direct runtime (driver output); state total_jobs=1` |
| `POST /glow-gateway-4locks/submit` | `2026-12-21T13:53:27+00:00` | `200 PENDING` (`duplicate: false`) | `JOB-5812f83b45b13c42` / `1` | `direct runtime (Hostinger state.json created_at)` |
| `POST /glow-gateway-4locks/poll` | `2026-12-21T13:53:27+00:00` | `200 CLAIMED` | `JOB-5812f83b45b13c42` / `1` | `direct runtime (Hostinger state.json claimed_at)` |
| `POST /glow-gateway-4locks/complete` (bad QC) | `missing/not recorded at runtime` | `422 QC_GATE_FAILED` (`status_after: CLAIMED`) | `JOB-5812f83b45b13c42` / `1` | `direct runtime (driver output)` |
| Local `render_preview_export` + QC | `missing/not recorded at runtime` | `render_count=1`, QC PASS (`510/510`, `frame_diff=0`, `ssim=0.999203`) | `JOB-5812f83b45b13c42` | `direct runtime (driver output + receipt)` |
| `POST /glow-gateway-4locks/complete` (QC PASS) | `2026-12-21T13:53:31+00:00` | `200 COMPLETED` (`credit: 0`) | `JOB-5812f83b45b13c42` / `1` | `direct runtime (Hostinger state.json completed_at)` |
| `POST /glow-gateway-4locks/status` | `missing/not recorded at runtime` (between `13:53:31Z` and `finished_at`) | `200 COMPLETED` (`file_sha256_match: true`) | `JOB-5812f83b45b13c42` / `1` | `direct runtime (driver output)` |
| Replay `POST /glow-gateway-4locks/submit` | `missing/not recorded at runtime` (by `2026-12-21T13:53:31Z`) | `200 duplicate: true` | `JOB-5812f83b45b13c42` / `1` | `direct runtime (driver output)` |

## 3. Three-Actor / Principal Separation (Honest Gap Report — NO Tokens/Hashes)
| Role | Principal ID | Auth Mechanism | Persisted in `state.json`? | Server-Side `approver != proposer` Check? |
|---|---|---|---|---|
| Sender / Proposer | `missing/not recorded at runtime` | Shared HMAC (`X-Glow-Signature`) + local client role `propose` | No | **No** — gateway `/submit` has no `proposer_id` |
| Approver | `missing/not recorded at runtime` | Client role `approve` checked in driver; gateway checks `approval_token` length `8..200` only | Token redacted (not principal ID) | **No** — enforced only in client driver |
| Worker / Poller | `vernon-ms-7e24-4locks-e2e` | Shared HMAC (`X-Glow-Signature`) + `poller_id` field on `POST /poll` | No (`index.php` does not save `poller_id`) | N/A |

## 4. Before/After Queue & `render_count` Table (All 7 Cases)
| Case | Timestamp (UTC) | Code / Outcome | Total jobs (after) | Jobs by status (after) | `render_count` before | `render_count` after | Delta | Source Type |
|---|---|---|---:|---|---:|---:|---:|---|
| `proj-5c839a280506` | `missing/not recorded at runtime` | `403 PROJECT_NOT_ALLOWLISTED` | `0` | none | `0` | `0` | `0` | `reconciled from state.json (seq=1, total_jobs=1) + driver` |
| `proj-unlisted-999` | `missing/not recorded at runtime` | `403 PROJECT_NOT_ALLOWLISTED` | `0` | none | `0` | `0` | `0` | `reconciled from state.json (seq=1, total_jobs=1) + driver` |
| `credit_ceiling: 1` | `missing/not recorded at runtime` | `403 CREDIT_NOT_ALLOWED` | `0` | none | `0` | `0` | `0` | `reconciled from state.json (seq=1, total_jobs=1) + driver` |
| Missing `approval_token` | `missing/not recorded at runtime` | `403 APPROVAL_REQUIRED` | `0` | none | `0` | `0` | `0` | `reconciled from state.json (seq=1, total_jobs=1) + driver` |
| Proposer self-approve | `missing/not recorded at runtime` | `SEPARATION_OF_DUTIES` (client) | `0` | none | `0` | `0` | `0` | `reconciled from driver logic` |
| QC fail `/complete` | `missing/not recorded at runtime` | `422 QC_GATE_FAILED` | `1` | `CLAIMED: 1` | `0` | `0` | `0` | `direct runtime (status_after=CLAIMED) + state` |
| Duplicate/replay `JOB-5812f83b45b13c42` | `missing/not recorded at runtime` (≤ `2026-12-21T13:53:31Z`) | `200 duplicate: true` | `1` | `COMPLETED: 1` | `1` | `1` | `0` | `direct runtime (render_count_after_replay=1) + state.json` |

## 5. Independent Receipt Re-Hash Instructions for Hya
- **File**: `experiments/schema13-system-audit/evidence/receipt-JOB-5812f83b45b13c42.json`
- **Encoding**: UTF-8 raw JSON bytes (no trailing newline, `622` bytes)
- **Algorithm**: `SHA-256`
- **Expected SHA-256**: `c7fa6f89747249c86222c9ce0393a62d778c5d9726d990a0e0ac7b476600332c`
- **Secret check**: Verified clean (no tokens, keys, signatures, or customer data).
- **Command**:
  ```bash
  sha256sum experiments/schema13-system-audit/evidence/receipt-JOB-5812f83b45b13c42.json
  ```
