# GLOW Video Host V2.1 — Báo Cáo Đêm Của Bòo (Overnight Report)

**Thời điểm lập báo cáo:** `2026-12-21` (ca đêm, múi giờ `America/Los_Angeles`)
**Base `sandbox` commit:** `afc1e562be9512431a371b12a29f1489e8231771`
**`main` commit (không đổi):** `df3ae5fb56abffff904aff95c2a113090a8d573f`
**Điều phối áp dụng:** `07-glow-conductor-ops-single.md` (SHA-256 verified: `4122a30a1df1658b0fa835becf6b00301b412be9c8da8b4f89ff4fe11593f225`)
**Kết quả thực thi đêm nay:** **Plan B executed — `real_render_invocations = 0`, `credit = 0`**
**Lý do chuyển Plan B:** **`HOLD / CHƯA ĐỒNG THUẬN TRIO trên commit afc1e562`** (không tự chấm, không bịa đồng thuận)

## 1. Bảng Trạng Thái Đồng Thuận Trio Trên `afc1e562`

| Thành viên | Trạng thái thực tế đã nhận | Ghi chú |
|---|---|---|
| **Bòo** | Đã phát lệnh đêm | Không hỏi Bòo ban đêm; chỉ cho phép 1 job synthetic `0` credit khi Trio đồng thuận và đủ mọi gate |
| **Hya** | **Chưa có verdict mới trên `afc1e562`** | Verdict gần nhất là trên `3733c895` (`PASS` integrated drill, `TECHNICAL 93`, `QUALITY 78`, `HOLD dựng thật`) |
| **Kit** | **Chưa có sign-off mới trên `afc1e562`** | Chưa nhận xác nhận độc lập trên bằng chứng bổ sung `afc1e562` |

**Kết luận gate đồng thuận:** **`CHƯA ĐỒNG THUẬN`** → bắt buộc dừng trước render thật và chuyển sang **Plan B** (kiểm tra chéo read-only, đối chiếu SHA, chuẩn bị checklist sáng mai).

## 2. Đối Chiếu Byte-Level SHA-256 (Không Drift)

| Thành phần | SHA-256 thực tế (64 hex) | Trạng thái đối chiếu |
|---|---|---|
| `worker_v21_candidate.py` | `bb6a2316883afcd1d496fac6ee5b9c658fa138d4126c872194b0598cc47ae973` | Khớp đúng bản ghim |
| `gateway_v21_candidate.php` | `a7fe3fdcfa495b811058dd8f6c65d6a422b4f4a09592806a6779ca19d775fe15` | Khớp đúng bản ghim & Hostinger `/glow-gateway-4locks/index.php` |
| `real_render_config_v21_isolated.json` | `9be8ef7479fccc462ca208697c780f0361fe64489083a322e6b2bbce32000f96` | **Ghi chú lỗi đánh máy 63 ký tự:** prompt thiếu ký tự `6` ở cuối; SHA byte-level đầy đủ kết thúc bằng `...000f96` |
| `config_v21_candidate.json` | `ffb8a6ce79328d3a28c44b383c91bc84666fdf3fbeaf561f5a4a06aac9df0512` | Khớp `afc1e562` |
| `final_receipt_v21.json` | `2e3904ccef18be80986631aa20611294842986f83c4c1d761f15c9e2e9f6e9e7` | Khớp `afc1e562` |
| `next_receipt_v21.json` | `033a5d316cb8fedabde02c2ff4ff5e4a4fb9d1b3b67db3f967abdbac6869f622` | Khớp `afc1e562` |
| `integrated_execution_log.txt` | `af3139cbb8e7f1ff7dd30f67b1b3e0052a353b27839dc43faead9e32c39f8f78` | Khớp `afc1e562` |
| `gateway_recovery_log.txt` | `26e790a903fea38220b1690f7ec509117989bc33531a0a32c08c64653451f750` | Khớp `afc1e562` |
| `reconcile_only_same_attempt_log.txt` | `9b5af989803eecc13f3f35a7bfa9ecec2e8267fc05d772acd1273fffe2d11703` | Khớp `afc1e562` |
| `wal_replay_absent_next_receipt_log.txt` | `86a5ae2633585f53408434445ebc70c3aabf5aea6a22100eae98027ac64ca82c` | Khớp `afc1e562` |
| Hostinger `/glow-gateway-4locks/index.php` | `a7fe3fdcfa495b811058dd8f6c65d6a422b4f4a09592806a6779ca19d775fe15` | Khớp `gateway_v21_candidate.php` |
| Hostinger `$HOME/.glow-gateway-4locks-principals.json` (metadata only) | `e3ae6d04664440c4bb9ec0ffdfc0b296f9cd0fa141c7889f296bd17a5c2c002a` | `987` bytes, không đọc/in nội dung |
| Live `poller_hau_ky.py` | `d5097b6994750cc2660d36ed0a2f2b0616a9c85bf35b03919d0c392591557ee3` | Byte-identical, không bị chạm |

## 3. Trạng Thái Hệ Thống Live & Hậu Kỳ (Read-Only)

- **Live `/glow-gateway/` (`state.json`):** `seq = 13`, `13` job (`11 COMPLETED`, `2 DEAD`), canonical SHA-256 `4d65bf5982aa7381f3a420cd4ae6f7ac392e551b2862bade6a0a749e41b9bf33` (chỉ có nhịp heartbeat định kỳ từ live cron poller; zero job/receipt mutation).
- **Local Hậu Kỳ `127.0.0.1:8771` (read-only, zero render call):**
  - `GET /`: **`HTTP 200`** (`<title>GLOW Hậu Kỳ G2 — Lõi hợp nhất</title>`) — dịch vụ đang chạy và lắng nghe trên cổng `8771`.
  - `GET /health`: **`HTTP 403`** (`BAD_TOKEN` — `"Thiếu/sai token phiên."`) — xác nhận cổng sức khỏe đang khóa token phiên (không gửi token, không gọi render).

## 4. Ma Trận Các Gate Còn Lại & Plan A / Plan B (Conductor Ops `max 3` Same-Error)

| Gate | Trạng thái | Owner | Plan A | Plan B | Attempts | Rotation Trigger |
|---|---|---|---|---|---|---|
| Đồng thuận Trio trên `afc1e562` | **CHƯA ĐỦ / CHỜ CHỐT** | Hya + Kit + Bòo | Ghi nhận verdict mới của Hya + sign-off của Kit trên `afc1e562` | Dừng ở `real_render_invocations = 0`, chỉ chạy kiểm tra read-only | `0 / 3` | Nếu thiếu > 24h hoặc mâu thuẫn verdict → giữ `HOLD`, báo Bòo sáng mai |
| Tuyến cô lập V2.1 `/glow-gateway-4locks/` + allowlist `proj-d8701b44ad06` | **ĐÃ ĐỦ** | Gateway Candidate | Giữ nguyên SHA `a7fe3fdc...` | Không fallback sang `/glow-gateway/` | `1 / 3` | Lệch SHA → dừng ngay, khôi phục từ bản ghim |
| Tách 3 principal server-side (`proposer`, `approver`, `worker`) | **ĐÃ ĐỦ** | Gateway Candidate | Giữ file `$HOME/.glow-gateway-4locks-principals.json` (`e3ae6d04...`) | Không hạ cấp auth header | `1 / 3` | `401/403` bất thường 3 lần → dừng, xoay chủ trì điều tra |
| Write-ahead intent (`fsync`) + đối soát `attempt_id` (`0` re-render) | **ĐÃ ĐỦ** (drill & reconcile-only) | Worker Candidate | Chạy đúng SHA `bb6a2316...` | Giữ `HOLD_UNCERTAIN` nếu mất phản hồi | `1 / 3` | `attempt_id` không khớp → dừng ngay, không retry |
| QC gate (`pass=true`, `frame_diff=0`, `ssim>=0.99`) | **ĐÃ ĐỦ** (candidate) | Worker + Gateway | Từ chối `/complete` nếu thiếu/fail QC | Giữ job `CLAIMED` để điều tra | `1 / 3` | Fail QC 3 lần cùng lỗi → dừng, báo Bòo |
| Biên nhận owner (`200`), non-owner (`403`), replay (`duplicate: true`) | **ĐÃ ĐỦ** | Gateway Candidate | Xác minh sau render thật `0` credit | Không công nhận PASS nếu rò rỉ | `1 / 3` | Sai quyền → dừng ngay, giữ `HOLD` |
| WAL replay & nối chuỗi biên nhận kế tiếp (`seq = post_t0 + 1`) | **ĐÃ ĐỦ** (`afc1e562`) | Gateway Candidate | Giữ bằng chứng `wal_replay_absent_next_receipt_log.txt` | Dừng mở rộng nếu lệch `prev_hash` | `1 / 3` | Lệch head → dừng, cô lập state |
| 1 job synthetic dựng thật `0` credit qua `127.0.0.1:8771` | **CHƯA ĐỦ / CHỜ CHỐT** | Hya (duyệt) + Worker | Chỉ bật `execution_enabled = true` sau khi Trio đồng thuận | **Đã thực thi Plan B đêm nay (`real_render_invocations = 0`)** | `0 / 3` | Quá 3 lần cùng lỗi → xoay giải pháp, không lặp vô hạn |

## 5. Hành Động Đầu Tiên Sáng Mai (Exact First Action)

1. **Hya chấm commit `afc1e562be9512431a371b12a29f1489e8231771`** (và Kit xác nhận sign-off).
2. **Ghi nhận đồng thuận Trio thật sự** (không suy diễn).
3. **Chỉ khi Trio đã đồng thuận đủ**: cấp `token` phiên Hậu Kỳ `8771` qua biến môi trường (không commit), chuyển `execution_enabled = true` trên bản sao cấu hình cô lập cho **duy nhất 1 job synthetic `0` credit** trên `proj-d8701b44ad06`, chạy đúng worker `bb6a2316...` + gateway `a7fe3fdc...`.

## 6. Chờ Bòo Sáng Mai (Không hỏi ban đêm)

- Bòo có muốn giữ ngưỡng `credit = 0` và chỉ chạy đúng 1 job synthetic trên `proj-d8701b44ad06` ngay sau khi Hya + Kit chốt `afc1e562`?
- Bòo xác nhận nguồn cấp token phiên `127.0.0.1:8771` (chỉ nạp qua env khi chạy) để mở khóa bước gọi `render_preview_export` khi Trio đồng thuận?
