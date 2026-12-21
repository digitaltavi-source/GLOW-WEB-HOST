# GLOW Video Host V2.1 — Integrated Candidate (`Ứng viên tích hợp duy nhất`)

**Trạng thái:** **`Ứng viên tích hợp duy nhất — chờ Hya kiểm chứng và chấm (không tự chấm)`**
**Base `sandbox` commit:** `32e927297f1900c070f7807188a36aaaa9f35348`
**`main` commit (không đổi):** `df3ae5fb56abffff904aff95c2a113090a8d573f`
**Timestamp (UTC):** `2026-12-21T16:38:28.692+00:00`
**Real renders / credit:** `real_render_invocations = 0`, `credit = 0`

## 1. Bộ SHA-256 ứng viên duy nhất

| File | SHA-256 |
|---|---|
| `gateway_v21_candidate.php` | `a7fe3fdcfa495b811058dd8f6c65d6a422b4f4a09592806a6779ca19d775fe15` |
| `worker_v21_candidate.py` | `bb6a2316883afcd1d496fac6ee5b9c658fa138d4126c872194b0598cc47ae973` |
| `config_v21_candidate.json` | `ffb8a6ce79328d3a28c44b383c91bc84666fdf3fbeaf561f5a4a06aac9df0512` |
| `final_receipt_v21.json` | `2e3904ccef18be80986631aa20611294842986f83c4c1d761f15c9e2e9f6e9e7` |
| `next_receipt_v21.json` | `033a5d316cb8fedabde02c2ff4ff5e4a4fb9d1b3b67db3f967abdbac6869f622` |
| Live `/home/vernon/glow/hostinger-gateway/poller_hau_ky.py` (BEFORE == AFTER) | `d5097b6994750cc2660d36ed0a2f2b0616a9c85bf35b03919d0c392591557ee3` (`byte_identical = True`) |

## 2. Part 1 — Thực thi tích hợp đầy đủ (`claim → intent → fake render → lost-response/restart reconcile → QC → /complete`)

- **Môi trường:** Gateway ứng viên `gateway_v21_candidate.php` chạy trên Hostinger PHP 8.3.38 (`/usr/bin/php-cgi`) với thư mục staging tạm cô lập (đã xóa sau khi chạy) + local HTTP bridge (không chứa logic gateway) + Hậu Kỳ-compatible fake endpoint trên cổng `58975` (không gọi cổng thật `8771`).
- **Tách biệt dữ liệu giả:** 4 principal tạm (`hk-proposer-01`, `hk-proposer-02`, `hk-approver-01`, `hk-worker-01`) và HMAC secret tạm chỉ tồn tại trong staging tạm, không ghi vào log/receipt/báo cáo.
- **Job duy nhất ràng buộc `approval_id`:** `job_id = JOB-b5a327fda602e910`, `approval_id = APR-aca7ebd9f2a86c96`, `attempt_id = ATT-cand-p1-0001`, `project_id = proj-d8701b44ad06`, `credit_ceiling = 0`.
- **Diễn tập mất phản hồi / khởi động lại (`stub_render_calls`: `1 → 1 → 1`):**
  1. Run 1: claim qua `/poll`, ghi `fsync` `WRITE_AHEAD_INTENT` (`seq = 2`, `hash = 6081f1da94162d5a47425a2400013a878dada0a12dec58c3178c56184678db57`), gọi fake `/render` (rơi kết nối), ghi `HOLD_UNCERTAIN` (`seq = 3`, `hash = 687f93aef2c8ede3ea2debb00ada4292c255c0e940282bc4077e40e35b8912d7`), `exit = 42`, `complete_called = false`, `stub_render_calls = 1`.
  2. Run 2 (restart, stub trả `UNKNOWN`): không gọi lại render (`rerender_called = false`, `stub_render_calls = 1`), ghi `HOLD_UNCERTAIN` (`seq = 4`), `exit = 42`.
  3. Run 3 (restart, stub trả `COMPLETED`): đối soát theo `attempt_id` (`stub_render_calls = 1`), qua QC gate (`pass=true`, `frame_diff_ok=true`, `ssim_ok=true`), gọi `/complete` qua gateway ứng viên (`HTTP 200`, `status = COMPLETED`), `exit = 0`.
- **Biên nhận cuối & phân quyền:** `receipt_seq = 1`, `receipt_hash = 71d8feefbbaacd809db3bebaba0c66266bc717bd2d190e16ce196241b94edef9`; owner lookup `HTTP 200` (`COMPLETED`), non-owner `HTTP 403` (`STATUS_ACCESS_DENIED`), replay `duplicate = True` (cùng `receipt_hash`).

## 3. Part 2 — Khôi phục `T0` + WAL & biên nhận tiếp theo qua chính gateway ứng viên

- **SHA-256 đầu vào/đầu ra khôi phục:**
  - `input_snapshot_sha256`: `a46310c72124321c1ea7ad85530240331664a81b56fa9f5de213de455449372c`
  - `input_wal_sha256`: `86e7c9ada0de1af8fe675a88e7cd2852ef5a04038429ea5f92e3b35ebd38ae1c`
  - `recovered_state_sha256`: `a46310c72124321c1ea7ad85530240331664a81b56fa9f5de213de455449372c`
  - `final_receipt_v21.json`: `2e3904ccef18be80986631aa20611294842986f83c4c1d761f15c9e2e9f6e9e7`
  - `next_receipt_v21.json`: `033a5d316cb8fedabde02c2ff4ff5e4a4fb9d1b3b67db3f967abdbac6869f622`
- **Căn chỉnh đầu chuỗi (`chain_head_aligned = True`):** `head_seq = wal_seq = 1`, `head_last_hash = wal_state_last_hash = 71d8feefbbaacd809db3bebaba0c66266bc717bd2d190e16ce196241b94edef9`.
- **Phát hành biên nhận tiếp theo trực tiếp qua endpoint của `gateway_v21_candidate.php` (`/approve → /submit → /poll → /complete`):**
  - `next_job_id = JOB-b91f9781458a545e`, `receipt_seq = 2` (`equals_old_plus_1 = True`), `prev_hash = 71d8feefbbaacd809db3bebaba0c66266bc717bd2d190e16ce196241b94edef9` (`equals_old_head = True`), `receipt_hash = 96a00e767977e3d2468e276084d4bcb6bc5f3adb9378ef1bf8b07c77756bd00b` (`recomputed_match = True`).
  - `/poll` trước job mới trả `null`, replay job cũ trả `duplicate = True` (cùng hash), `duplicate_receipt_count = 0`.
  - Sau job mới: `/poll` trả `null`, owner lookup `HTTP 200` (`COMPLETED`), non-owner `HTTP 403` (`STATUS_ACCESS_DENIED`), replay `duplicate = True`.

## 4. Không can thiệp & kiểm tra bảo mật

- Live `/glow-gateway/` trước == sau (`live_unchanged = True`): `seq = 13`, `13` job (`11 COMPLETED`, `2 DEAD`), canonical SHA-256 `bf18ecb921961dd649b1426dbb0d92ba35ecb92dfa062d97dfeb28725dd613e5` (lưu ý: giá trị canonical SHA-256 đo trực tiếp tại thời điểm chạy trước và sau hoàn toàn trùng khớp).
- Live `poller_hau_ky.py`: byte-identical `d5097b6994750cc2660d36ed0a2f2b0616a9c85bf35b03919d0c392591557ee3`.
- Không chứa secret, token, hash của từng token hay dữ liệu khách hàng.
- Trạng thái: **`Ứng viên tích hợp duy nhất — chờ Hya kiểm chứng và chấm (không tự chấm)`**.
