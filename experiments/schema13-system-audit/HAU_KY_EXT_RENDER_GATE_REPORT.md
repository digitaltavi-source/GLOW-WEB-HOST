# Hậu Kỳ External Gateway Render Safety-Lock Gate Report

- **Date (UTC):** 2026-12-21
- **Host:** `vernon-MS-7E24` (`Linux 7.0.0-48-generic #48-Ubuntu`)
- **Repo / Branch:** `digitaltavi-source/GLOW-WEB-HOST` `sandbox` (base `44519eb717bb7a185b2a5181a6cfb07da66f9824`)
- **Protected Branch:** `main` untouched at `df3ae5fb56abffff904aff95c2a113090a8d573f`
- **Verdict:** **`HOLD — BLOCKED ON SAFETY LOCK(S)`**
- **Phase 2 Executed?:** **NO** (0 `HAU_KY_FACTORY_SUBMIT` jobs submitted, 0 renders triggered, 0 code modified, 0 customer data touched, 0 credits spent, 0 secrets leaked).
- **Audit Note:** **No self-scoring** (`SELF_REVIEW != INDEPENDENT_AUDIT`). Ready for Hya verification via Kit.

## 1. Phase 1 — 7 Safety-Lock Proof Matrix (Read-Only Inspection)

Files inspected read-only on `vernon-MS-7E24`:
- `/home/vernon/glow/hostinger-gateway/index-hau-ky-candidate.php` (`236` lines)
- `/home/vernon/glow/hostinger-gateway/poller_hau_ky.py`
- `/home/vernon/glow-hau-ky-fix4-20261218/work/app/mcp_server.py` (`526` lines)
- `~/.glow-hau-ky-mcp-tokens` (scope metadata only — contents redacted: `entry_count=3`, `entry_1: len=48 scopes=propose`, `entry_2: len=48 scopes=read`, `entry_3: len=48 scopes=factory`)

| # | Safety Lock | Verdict | File & Line Citations / Measured Evidence |
|---|---|---|---|
| 1 | Isolated scope / fake project | **PARTIAL / UNPROVEN (gateway level)** | `index-hau-ky-candidate.php:L116` checks only regex `/^[A-Za-z0-9][A-Za-z0-9_-]{0,127}$/`. No server-side allowlist restricts `project_id` to `proj-d8701b44ad06` vs `proj-5c839a280506`. |
| 2 | Zero provider spend (`credit: 0`) | **PASS** | `index-hau-ky-candidate.php:L109` rejects `credit_ceiling !== 0` with `403 CREDIT_NOT_ALLOWED`. `L196` rejects `/complete` unless `mode === 'HAU_KY_MCP'` and `credit === 0`. `poller_hau_ky.py` invokes local stdio `app/mcp_server.py` (no paid provider APIs). |
| 3 | Exactly 1 render execution | **FAIL / NOT APPLICABLE** | `mcp_server.py:L369–L402` (`factory.submit_job`) runs `self.bus.apply(pid, cmd)` (command-bus mutation like `text.set_options` / `speech.apply_plan`). It does **not** invoke `render_preview_export` (which resides in HTTP `g1_app.py:L898–L995`). |
| 4 | QC PASS gate before receipt | **FAIL / NOT ENFORCED** | `index-hau-ky-candidate.php:L193–L205` verifies JSON receipt file `sha256`, `bytes <= 32768`, `mode === 'HAU_KY_MCP'`, `credit === 0`, and `job_id` match. It does **not** enforce video parity/QC (`pass: true`, `ssim`, `frame_diff`). |
| 5 | Sender-side receipt lookup | **PASS** | `index-hau-ky-candidate.php:L228–L234` (`POST /status`) returns `job_id`, `status`, `receipt_seq`, `completed_at`, and `result` (`file.content_b64`, `file.sha256`). Verified live in commit `44519eb7` (`JOB-b2f017dda828c257`). |
| 6 | Separation of duties (`approve` principal) | **CODE PASS / LIVE CREDENTIAL FAIL** | **Code:** `mcp_server.py:L303–L323` (`_take_approval`) raises `SEPARATION_OF_DUTIES` if `ap.get("approver") == self._principal(caller_token)`, validates `project_id`/`expires` (600s)/`command_hash`/`revision`, and pops token single-use (`L321`). **Live:** `~/.glow-hau-ky-mcp-tokens` has **only** `propose`, `read`, `factory` — **NO `approve`-scoped token exists**. `poller_hau_ky.py` explicitly never approves. |
| 7 | Idempotency / duplicate-send protection | **PASS** | Gateway `/submit` (`index-hau-ky-candidate.php:L129–L133`): duplicate `idempotency_key` returns `409 IDEMPOTENCY_CONFLICT` if `body_hash` differs, `200 duplicate: true` if identical. Gateway `/complete` (`L211–L214`): `409 COMPLETE_CONFLICT` on mismatch. MCP `factory.submit_job` (`mcp_server.py:L374–L384`): requires matching `_approval_hash`, `command_hash`, and `project_id`, returning stored event (`replayed: True`) without re-executing `bus.apply`. |

## 2. Phase 2 — Strict Stop Gate Outcome

Because Locks **#6 (missing live `approve` principal)**, **#3 (no render call inside `mcp_server.py`)**, **#4 (no video QC gate in `/complete`)**, and **#1 (no `project_id` allowlist at gateway)** are not all passed:
- **STOPPED IMMEDIATELY** per hard rule.
- **0 jobs submitted**, **0 renders executed**, **0 self-approvals attempted**, **0 direct `127.0.0.1:8771` substitutions**, **0 code changes**.

## 3. Prerequisites Required from Bòo / Trio Before Retrying
1. **Provision a separate `approve`-scoped principal** (distinct from `propose`, `read`, and `factory` tokens) so a real independent approver can call `hau_ky.approve` and issue a valid single-use `approval_token`.
2. **Wire a real 0-credit render step + QC gate** if Bòo intends the external Hostinger gateway (`HAU_KY_FACTORY_SUBMIT`) to trigger actual video rendering (`render_preview_export`) and enforce `parity.pass === true` before `/complete`.
3. **Add a server-side `project_id` allowlist** (or dedicated staging store) on the gateway/poller to guarantee synthetic test jobs cannot target pre-existing projects (`proj-5c839a280506`).
