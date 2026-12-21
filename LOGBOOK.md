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

## 2026-12-21 — P1-01 & P1-02 Root-Cause Fix on Real TS Path (`sandbox`, base `1b8bb5c5e01e8734058e1068da781ee0b4176621`)
- Hya audit commit `1b8bb5c5`: **CHANGES** (TECHNICAL 76, QUALITY 66; 2 P1 blockers: real TS wiring + authoritative expiring approval).
- Đã sửa tận gốc trực tiếp trên luồng TypeScript MCP thật (`src/system-audit.ts`, `src/server.ts`, `tests/system-audit.test.ts`; `main` giữ nguyên `df3ae5fb56abffff904aff95c2a113090a8d573f`, không chạm `/glow/platform/GLOW-WEB-HOST`):
  - **P1-01:** Thay `randomUUID()` bằng `job_id`/`request_id` xác định + khóa nguyên tử & kho biên nhận bền vững trên đĩa (`SystemAuditReceiptStore`, `.partial`→`fsync`→`rename`→dir `fsync` + `store.json.lock`); hỗ trợ `IDEMPOTENCY_CONFLICT`, `BUSINESS_KEY_CONFLICT`, tách `connector_options` hiệu lực vs `metadata` vô hại, và tra cứu biên nhận chỉ đọc (`lookupReceipt` gắn vào `glow_get_system_audit`).
  - **P1-02:** Bắt buộc xác thực approval có chữ ký HMAC-SHA256 từ `trustedIssuers` phía server (`timingSafeEqual`), ràng buộc `version="1.3"`, `operation="glow_report_system_audit"`, `actor_id`, `snapshot_hash`, `budget_cap === 0`, và hạn `expires_at > nowSec` trước mọi thao tác ghi (lỗi -> 0 write). Biên nhận cũ vẫn replay/tra cứu được sau khi approval hết hạn (0 write thêm).
- Kiểm thử thực tế trên `vernon-MS-7E24` (Node `v24.22.3`):
  - `npm run build`: **EXIT_BUILD=0** (`PUBLIC_DIST_CLEAN=PASS`, `PUBLIC_DIST_TEST_PARITY=PASS`, `31` file test)
  - `node --test dist/tests/system-audit.test.js`: **8/8 PASS** (`130.44ms`, `EXIT_SYSTEM_AUDIT_TEST=0`)
  - `node --test dist/tests/*.test.js`: **153/153 PASS** (`956.65ms`, `EXIT_FULL_TEST=0`)
- **Trạng thái bàn giao:** KHÔNG tự chấm — chờ Hya tái audit qua Kit.
