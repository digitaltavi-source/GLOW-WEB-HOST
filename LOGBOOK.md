# LOGBOOK — GLOW Web Host (`/mcp-v2`) Schema 1.3 Pilot

## 2026-12-21 — Schema 1.3 Pilot on 1 Lowest-Risk `/mcp-v2` Write Tool (`sandbox`, base `7df569a3421717895382426f86a0ed38a37bfae8`)
- Home repo confirmed: `digitaltavi-source/GLOW-WEB-HOST` (`PUBLIC`), existing `refs/heads/sandbox` (`7df569a3421717895382426f86a0ed38a37bfae8`); `main` untouched (`df3ae5fb56abffff904aff95c2a113090a8d573f`).
- Local `/glow/platform/GLOW-WEB-HOST` and existing `src/`, `tests/`, `dist/`, `package.json`, `HOST_EXPORT_PARITY_MANIFEST.json` untouched 100% byte-for-byte.
- Selected lowest-risk existing write tool among 9 write tools on `/mcp-v2`: **`glow_report_system_audit`** (`destructiveHint: false`, `openWorldHint: false`, reporter-supplied audit record only; upstream `src/system-audit.ts` uses `randomUUID()` per call without idempotency/receipt/reconciliation).
- Added isolated 0-credit pilot inside `experiments/schema13-system-audit/`:
  - `schema13_system_audit.py`: `30834064aba8e64d939c242f4c4ad51414fb2b00254f4f5e0ab2ae6f98293be3`
  - `test_schema13_system_audit.py`: `3d9c0c862a589b03a29a617ef86b9e6d075ab9d4f24959844fbdda359422f735`
  - `REPORT.md`: full write-tool table, selection rationale, guarantees, exact commands, raw results, limits.
- Test run on `vernon-MS-7E24` (`Linux 7.0.0-48-generic`, `Python 3.14.4`): `python3 -m unittest test_schema13_system_audit.py -v` -> **12/12 PASS** (`0.346s`, `EXIT_TESTS=0`), `disk_counts=1/1/1/1/1/1`, `cost=0`, `charges=0`, `network_isolation=unmeasured`, outside watched scope=`unmonitored`.
- **Trạng thái bàn giao:** KHÔNG tự chấm — chờ Hya audit chéo qua Kit.
