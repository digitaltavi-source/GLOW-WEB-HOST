# So sánh chỉ-đọc: Đường GLOW cũ vs Công thức kết nối kiểu CapCut (Schema 1.3 / `MCP-V2-KAIZEN-02`)

- **Thời điểm đo:** `2026-12-21T10:51:39Z` (`2026-12-21T17:51:39+0700`) trên `vernon-MS-7E24` (`Linux 7.0.0-48-generic`).
- **Base commit (`sandbox`):** `22a3ae759623c291a248f5f0efc453702e3ad726` (`digitaltavi-source/GLOW-WEB-HOST`).
- **`main`:** `df3ae5fb56abffff904aff95c2a113090a8d573f` (không chạm tới).
- **Chế độ:** Chỉ đọc (read-only), 0 sửa code, 0 live write, 0 job trigger, 0 dữ liệu khách hàng, 0 credit, **NO self-scoring**.

---

## 1. Trạng thái live & bằng chứng đo tươi (Legacy GLOW paths)

| Đường dẫn / Thành phần | Trạng thái live | Port / URL / Tiến trình | Công cụ (tools) lộ ra | Thời gian phản hồi đo được | Lần chạy thành công gần nhất (bằng chứng) | Lỗi gần nhất (verbatim) |
|---|---|---|---|---|---|---|
| **Endpoint `/mcp-v2` (`GLOW-WEB-HOST`)** | **Không chạy cục bộ** (không có process Node/HTTP listening trên localhost; bản remote chưa probe authenticated) | Local: không có port listening (`ss -tlnp`). Remote URL: chưa đo (unmeasured) | `20` tool đăng ký trong `/glow/platform/GLOW-WEB-HOST/src/server.ts` (`glow_public_profile`, `glow_get_factory_work`, `glow_get_capability_plan`, `glow_submit_capability_contributions`, `glow_next_factory_capability_handshake`, `glow_next_factory_control`, `glow_get_factory_status`, `glow_prepare_phase_acceptance`, `glow_next_factory_accept_phase`, `glow_phase_acceptance_preflight`, `glow_evidence_admission_preflight`, `glow_register_factory_artifact`, `glow_register_factory_artifact_file`, `glow_register_factory_evidence`, `glow_report_system_audit`, `glow_get_system_audit`, `glow_inspect_factory_artifact`, `glow_execute_bespoke_website`, `glow_evaluate_aesthetic_tqc`, `glow_plan_media_provider_route`) | `chưa đo (unmeasured)` | `chưa đo (unmeasured)` (không có log runtime local) | `chưa đo (unmeasured)` |
| **Hậu Kỳ MCP nội bộ / poller (`poller_hau_ky.py`)** | **Cron sống, backend Hậu Kỳ DOWN** | Cron `* * * * *`; probe mặc định `http://127.0.0.1:8771/`; gateway `https://peachpuff-frog-205135.hostingersite.com/glow-gateway` | `chưa đo (unmeasured)` (server `127.0.0.1:8771` đang tắt) | Local `127.0.0.1:8771`: `0.000392s` (Connection refused, `EXIT=7`). Hostinger HEAD: `HTTP/2 200` | `poller_hau_ky.log` mtime `2026-12-21 17:51:02 +0700` (`3,038` dòng, `1,239` dòng non-down; heartbeat trả `200`) | `[["heartbeat", 200, false], ["hau_ky_down_skip_poll", null, "jobs stay PENDING"]]` & `TimeoutError: The read operation timed out` |
| **Hostinger gateway poller (`poller.py`)** | **Cron sống, queue rỗng** | Cron `* * * * *` (`poller.log`) | Poller HTTP (không phải MCP server) | `chưa đo (unmeasured)` | `poller.log` mtime `2026-12-21 17:51:02 +0700` (`4,980` dòng; `264` dòng non-empty) | `urllib.error.URLError: <urlopen error _ssl.c:1063: The handshake operation timed out>` (`36` dòng lỗi) |
| **Queue watcher (`queue_watcher.py`)** | **Cron sống, `triggered=0`** | Cron `*/2 * * * *` (`queue_watcher.cron.log`) | Giám sát 4/6 queue (`auto`, `v2`, `v3`, `web`) | `chưa đo (unmeasured)` | `2026-12-21T10:50:01Z RUN END triggered=0` (`40,129` dòng, `2,358,196` bytes) | `2026-12-20T01:08:01Z RUN END cdp_down=1 triggered=0 (no queue touched)` (`4,769` dòng error-like) |
| **`mcp-queue-auto`** | File tĩnh (stdio), đang được watcher đọc | `/home/vernon/glow/mcp-queue-auto/server.py` | `get_next_job`, `report_result` | `chưa đo (unmeasured)` | `jobs.json` mtime `2026-12-14T05:49:42Z` (`4` jobs: `done=3, failed=1`, latest `2026-12-09T15:48:45Z`) | `1` job `failed` (chi tiết không dump để tránh PII/payload) |
| **`mcp-queue-sop`** | File tĩnh (stdio), **không** được watcher liệt kê | `/home/vernon/glow/mcp-queue-sop/server.py` | `get_next_job`, `report_result` | `chưa đo (unmeasured)` | `jobs.json` mtime `2026-12-06T15:45:20Z` (`0` jobs) | Không có |
| **`mcp-queue-v2`** | File tĩnh (stdio), đang được watcher đọc (**1 job kẹt `claimed`**) | `/home/vernon/glow/mcp-queue-v2/server.py` | `get_next_job`, `report_result` | `chưa đo (unmeasured)` | `jobs.json` mtime `2026-12-20T01:02:53Z` (`25` jobs: `done=23, failed=1, claimed=1`, latest `2026-12-20T01:02:53Z`) | `1` job `failed`, `1` job `claimed` chưa hoàn tất |
| **`mcp-queue-v3`** | File tĩnh (stdio), đang được watcher đọc | `/home/vernon/glow/mcp-queue-v3/server.py` | `get_next_job`, `report_result` | `chưa đo (unmeasured)` | `jobs.json` mtime `2026-12-16T04:06:01Z` (`33` jobs: `done=32, failed=1`, latest `2026-12-16T03:53:15.100607Z`) | `1` job `failed` |
| **`mcp-queue-v3b`** | File tĩnh (stdio), **không** được watcher liệt kê | `/home/vernon/glow/mcp-queue-v3b/server.py` | `get_next_job`, `report_result` | `chưa đo (unmeasured)` | `jobs.json` mtime `2026-12-08T07:59:53Z` (`2` jobs: `done=2`, latest `2026-12-08T11:40:00+07:00`) | Không có |
| **`mcp-queue-web`** | File tĩnh (stdio), đang được watcher đọc | `/home/vernon/glow/mcp-queue-web/server.py` | `get_next_job`, `report_result` | `chưa đo (unmeasured)` | `jobs.json` mtime `2026-12-14T14:25:50Z` (`5` jobs: `done=3, failed=2`, latest `2026-12-10T14:47:16.687865Z`) | `2` jobs `failed` |

*(Ghi chú: `glow-pc-guardian-bridge.service` đang chạy trên `127.0.0.1:18765` là cầu PC Guardian riêng, không phải `/mcp-v2` hay Hậu Kỳ MCP.)*

---

## 2. Bảng so sánh 10 tiêu chí: Legacy GLOW vs CapCut-inspired (Schema 1.3 / `MCP-V2-KAIZEN-02`)

| # | Tiêu chí | Legacy GLOW paths (`/mcp-v2` cũ, Hậu Kỳ poller, `mcp-queue-*`) | CapCut-inspired (Schema 1.3 / `MCP-V2-KAIZEN-02`, commit `22a3ae75`) |
|---|---|---|---|
| 1 | **Cách vào** | Phân tán: `20` tool `/mcp-v2` (HTTP), 2 cron poller PHP/Python, 6 queue stdio (`get_next_job`/`report_result`). | Thống nhất theo 1 hợp đồng công cụ (`glow_report_system_audit` + `glow_get_system_audit` read-only) với đầu vào tách rõ core report / `idempotency_key` / `approval_token` / `connector_options`. |
| 2 | **Duyệt** | `/mcp-v2` kiểm OAuth scope/RBAC; upstream `src/system-audit.ts` cũ không có approval token ký/hết hạn ở tầng store. `mcp-queue-*` dùng file JSON local. | HMAC-SHA256 approval token từ `trustedIssuers` gắn `actor_id`, `operation`, `scope`, `snapshot_hash`, `budget_cap === 0`, `expires_at`; câu lệnh SQL `INSERT ... SELECT ... WHERE <store_now> < ?` cưỡng chế hạn ngay lúc ghi (`==` là EXPIRED `0/0`). |
| 3 | **Chống trùng** | Upstream `glow_report_system_audit` cũ sinh `request_id: randomUUID()` mỗi lần gọi (không idempotency). `mcp-queue-v2` hiện có `1` job `claimed` kẹt từ `2026-12-20`. | `UNIQUE (actor_id, operation, idempotency_key)` & `UNIQUE (actor_id, operation, business_key)` ở tầng DB SQLite; replay trả receipt cũ (`0` write), lệch payload/option → `IDEMPOTENCY_CONFLICT`, trùng business key → `BUSINESS_KEY_CONFLICT`. |
| 4 | **Mất phản hồi** | Hậu Kỳ DOWN → poller bỏ qua (`hau_ky_down_skip_poll`, jobs nằm `PENDING`). `queue_watcher` có `4,769` dòng lỗi CDP/down. | 1 transaction SQLite `BEGIN IMMEDIATE`: `SIGKILL` trước `COMMIT` → `0/0` (2 process khôi phục song song → `1/1`); `SIGKILL` sau `COMMIT` trước response → `1/1` (resend trả đúng receipt cũ); chờ lock >2s → `BUSY`; DB hỏng → `RECONCILIATION_REQUIRED`. |
| 5 | **Biên nhận đối soát** | JSON `jobs.json` + hàng loạt file backup `.bak-*` thủ công (thấy `11` file `.bak-*` chỉ riêng ở `mcp-queue-v2`). Không có `receipt_hash` bất biến. | Bảng `audit_receipts` cùng transaction với `audit_records`; có `receipt_ref`/`receipt_hash`, `job_id`, `request_id`, `audit_id`, `cost: 0`, `credits_used: 0`, `network_isolation: unmeasured`; `lookupReceipt` kiểm đúng chủ `actor_id` (sai chủ → `RECEIPT_FORBIDDEN`). |
| 6 | **Trần chi phí** | Không có guard `budget_cap === 0` kiểu số nguyên chặt ở tầng store `jobs.json` hay upstream `src/system-audit.ts` cũ. | Cưỡng chế `typeof v === 'number' && Number.isInteger(v) && v === 0` cả ở request options lẫn approval token (`1`, `0.5`, `"0"`, `false` đều bị từ chối `0/0`). |
| 7 | **Bước thủ công** | `chưa đo (unmeasured)` số thao tác thủ công theo thời gian thực (bằng chứng gián tiếp: `11` bản backup `.bak-*` ở `mcp-queue-v2`, `2` queue `sop`/`v3b` nằm ngoài watcher, `1` job `claimed` chưa dọn). | `chưa đo (unmeasured)` trên vận hành production thực tế (đã tự động hóa hoàn toàn kiểm thử hồi quy & đối soát DB trong sandbox). |
| 8 | **Thành phần bảo trì** | Cao: `6` thư mục `mcp-queue-*`, `queue_watcher.py`, `2` cron poller (`poller.py`, `poller_hau_ky.py`), PHP Hostinger gateway, CDP `9500`, Chrome `9222`, các file `.bak-*` & `.lock`. | Tối giản cho phạm vi đã thử nghiệm: 1 file DB SQLite duy nhất (`node:sqlite` built-in Node v24, **0 dependency ngoài**), bỏ hoàn toàn JSON store, PID lock và `process.kill(pid, 0)`. |
| 9 | **Bằng chứng đo** | Đo tươi ngày `2026-12-21T10:51:39Z`: Hậu Kỳ `127.0.0.1:8771` refused (`0.000392s`, `EXIT=7`); `poller_hau_ky.log` `1,840/3,038` dòng lỗi/down; `queue_watcher.cron.log` `4,769/40,129` dòng error-like; `mcp-queue-v2` `1` job `claimed`. | `glow-hau-ky-mot-cham` `sandbox`: `633c507c` (`34/34` Sandbox VM, Bòo chấp nhận), `373c8a32` (M2 trial, Bòo chấp nhận). `GLOW-WEB-HOST` `sandbox`: `22a3ae75` (`npm run build` EXIT 0, `12/12` `system-audit.test.js` gồm 2-process `SIGKILL`/race/`BUSY`, `157/157` full suite, bảng đếm dòng trước/sau `0/0`→`1/1`). |
| 10 | **Điểm audit** | `chưa đo (unmeasured)` (không có điểm Hya độc lập cho cụm legacy đang chạy hiện tại). | `glow-hau-ky-mot-cham`: `4dc500cb` TECH 82 / QUAL 74; `d608982d` TECH 87 / QUAL 77; `633c507c` Bòo accepted; `3027bc51` TECH 86 / QUAL 68; `373c8a32` Bòo accepted. `GLOW-WEB-HOST`: `1b8bb5c5` TECH 76 / QUAL 66; `d511826f` TECH 82 / QUAL 70; `00b77031` TECH 85 / QUAL 74; `f293b04a` chưa có điểm / superseded; `22a3ae75` đang chờ Hya re-audit (`unmeasured`). |

---

## 3. Các mục `chưa đo (unmeasured)` & Giới hạn trung thực

- **Remote `/mcp-v2` runtime:** Không có tiến trình `/mcp-v2` chạy cục bộ trên `vernon-MS-7E24`, và phiên đo chỉ-đọc này không gọi endpoint remote có xác thực → latency, uptime và log lỗi remote của `/mcp-v2` là `chưa đo (unmeasured)`.
- **Danh sách tool runtime của Hậu Kỳ MCP (`127.0.0.1:8771`):** Server đang tắt (`Connection refused`) → `chưa đo (unmeasured)`.
- **Số bước thủ công thực tế/ngày:** Chưa có log theo dõi thao tác người vận hành cho cả 2 nhánh → `chưa đo (unmeasured)`.
- **Chưa kiểm chứng tải production / multi-host SQLite:** `MCP-V2-KAIZEN-02` mới được đo ở sandbox 2 OS process trên 1 máy Linux (`vernon-MS-7E24`), 0 live write, 0 credit.

---

## 4. Phụ lục lệnh & stdout thô (trích dẫn nguyên văn)

- Timestamp: `2026-12-21T10:51:39Z` / `2026-12-21T17:51:39+0700` on `vernon-MS-7E24` (`Linux 7.0.0-48-generic`).
- `ss -tlnp`: không có port của `GLOW-WEB-HOST` / `/mcp-v2` hoặc `8771` (chỉ có `127.0.0.1:9500`, `127.0.0.1:9222`, `127.0.0.1:18765`, `100.87.229.107:18765`, `*:1716`, và cổng nội bộ hệ thống/IDE).
- `crontab -l`:
  - `*/2 * * * * /usr/bin/python3 /home/vernon/glow/queue_watcher.py >> /home/vernon/glow/queue_watcher.cron.log 2>&1`
  - `* * * * * /usr/bin/python3 /home/vernon/glow/hostinger-gateway/poller.py --once >> /home/vernon/glow/hostinger-gateway/poller.log 2>&1`
  - `* * * * * /usr/bin/python3 /home/vernon/glow/hostinger-gateway/poller_hau_ky.py --once >> /home/vernon/glow/hostinger-gateway/poller_hau_ky.log 2>&1`
- `curl -sS -m 2 http://127.0.0.1:8771/`:
  `curl: (7) Failed to connect to 127.0.0.1 port 8771 after 0 ms: Could not connect to server` (`http_code=000 time_total_s=0.000392 EXIT_HAU_KY_CURL=7`)
- `curl -sS -I -m 5 https://peachpuff-frog-205135.hostingersite.com/glow-gateway/`: `HTTP/2 200` (`x-powered-by: PHP/8.3.38`).
- `tail -n 10 /home/vernon/glow/hostinger-gateway/poller_hau_ky.log`:
  `[["heartbeat", 200, false], ["hau_ky_down_skip_poll", null, "jobs stay PENDING"]]`
- `tail -n 10 /home/vernon/glow/queue_watcher.cron.log`:
  `2026-12-21T10:50:01Z QUEUE auto ok: 4 jobs, 0 pending`
  `2026-12-21T10:50:01Z QUEUE v2 ok: 25 jobs, 0 pending`
  `2026-12-21T10:50:01Z QUEUE v3 ok: 33 jobs, 0 pending`
  `2026-12-21T10:50:01Z QUEUE web ok: 5 jobs, 0 pending`
  `2026-12-21T10:50:01Z RUN END triggered=0`
