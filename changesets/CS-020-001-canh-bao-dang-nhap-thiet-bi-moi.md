---
id: WO-2026-020/changeset-001
version: 5
status: awaiting_review
produced_by: xora-dev
inputs:
  - path: BRD-020 (OUT-020-01, Xora DLC)
    version: v1 (nháp v0.1 do AI soạn, BA chưa rà)
  - path: Thiết kế OUT-020-02 (Xora DLC)
    version: v1 (nháp v0.1 do AI soạn, Tech lead chưa rà)
  - path: plan Developer duyệt trong phiên Kiro CLI (R1–R7)
    version: không có version
commits: [0d68b19]
approved_by: null
approved_at: null
---

# Changeset: Cảnh báo đăng nhập từ thiết bị mới (WO-2026-020)

Nhánh: `admin/WO-2026-020`, tạo từ `main`, đã map bằng `xdlc link WO-2026-020 --step impl`. Commit code: `0d68b19` (`feat(devices): cảnh báo đăng nhập từ thiết bị mới [WO-2026-020]`). Hồ sơ này ở commit riêng ngay sau. PR: [#5](https://github.com/dattruongtechx/xoradlc-sandbox/pull/5).

Code được làm theo plan R1–R7 mà Developer duyệt, khi agent chưa đọc được WO. Từ v5, R1–R7 được đối chiếu với BRD-020 v1 và thiết kế OUT-020-02 v1 (mục 1A). Cả hai tài liệu vẫn là bản nháp chưa người rà, nên kết quả có thể phải làm lại. Điểm agent tự suy ra ghi `[GIẢ ĐỊNH]`. **Có điểm code lệch BRD (mục 1A), cần Developer quyết trước khi duyệt.**

## 1. Truy vết

| Yêu cầu (plan) | Nguồn | Trạng thái | Code (`mbank/devices.py`) | Test (`tests/test_devices.py`) |
|---|---|---|---|---|
| R1 Thiết bị mới: `device_id` chưa từng đăng nhập thành công với khách, hoặc quá N ngày không dùng | Developer chốt | Làm | `is_new_device`, `DeviceRegistry` | `RegistryTest.*`, `TrustExpiryTest.*` |
| R2 Chỉ push, không SMS | Developer chốt | Làm | `_notify` | `AlertTest.test_new_device_push_once_no_sms` |
| R3 Vẫn cho đăng nhập; lỗi push chỉ ghi log | `[GIẢ ĐỊNH]` | Làm | `_notify` | `AlertErrorTest.test_push_failure_does_not_block_login` |
| R4 N = `MBANK_DEVICE_TRUST_DAYS`, mặc định 90 | `[GIẢ ĐỊNH]` Q-02 | Làm | `DEVICE_TRUST_DAYS`, tham số `trust_days` | `TrustExpiryTest.test_boundaries`, `test_custom_trust_days`, `test_service_uses_trust_days` |
| R5 Lần đăng nhập đầu tiên của khách không cảnh báo | `[GIẢ ĐỊNH]` Q-01 | Làm (`newDevice=true`, `alerted=false`) | `on_login_success` | `AlertErrorTest.test_first_login_of_customer_records_without_alert`, `EndToEndTest.*` |
| R6 Push có tên thiết bị + giờ + hotline; không IP, không `device_id` | `[GIẢ ĐỊNH]` | Làm; tên thiết bị bỏ ký tự điều khiển, cắt 64 ký tự | `_notify`, `clean_device_name` | `AlertTest.test_push_has_no_ip_or_device_id`, `test_device_name_is_sanitized` |
| R7 Audit khi phát hiện thiết bị mới; log/audit chỉ có giá trị đã băm | `convention.md` mục 4 | Làm | `_audit`, `on_login_success` | `AlertTest.test_audit_only_hashed_values`, `test_logs_have_no_raw_ids` |
| Thiếu `device_id` → `VALIDATION_ERROR` | `[GIẢ ĐỊNH]` Q-04 | Làm (cả khi thiếu `customer_id` / `request_id`) | `on_login_success` | `ValidationTest.test_missing_device_id_rejected` |
| Gọi lặp cùng `request_id` không push lại | `convention.md` mục 3 | Làm, TTL 24 giờ (`IDEMPOTENCY_TTL`) | `_idem` | `IdempotencyTest.*` |
| Đăng nhập đồng thời cùng thiết bị mới chỉ cảnh báo một lần | Plan | Làm, khoá theo `customer_id` | `_customer_lock` | `ConcurrencyTest.*` |

## 1A. Đối chiếu với BRD-020 v1 / thiết kế OUT-020-02 v1 (thêm ở v5)

| REQ | Nội dung (BRD) | Ưu tiên | Tình trạng trong code | Ghi chú |
|---|---|---|---|---|
| REQ-001 | Phát hiện đăng nhập từ thiết bị mới | Must | Làm (R1, R5, R7) | Code thêm hạn tin cậy N ngày (R4, mặc định 90). BRD chỉ nói "chưa có trong danh sách"; thiết kế nhắc 24 giờ (ADR-01/04). Chưa khớp, cần xác nhận |
| REQ-002 | Push tới **mọi thiết bị đã biết** trong ≤ 1 phút | Must | Làm một phần | `Notifier.push(customer_id, ...)` gửi theo khách; code không chọn từng thiết bị đã biết. Chưa kiểm ≤ 1 phút |
| REQ-003 | "Không phải tôi" + xác thực | Must | **Chưa làm** | Thiết kế chặn triển khai chính thức đến khi SEC-D03/Q-02 xong. Khớp Q-03 cũ của hồ sơ (nút "Không phải tôi") |
| REQ-004 | Xác thực bổ sung khi chuyển khoản lớn từ thiết bị mới <24h | Should | **Chưa làm** | Thiết kế chặn đến khi SEC-D03/Q-03/Q-05 xong |
| REQ-005 | Gửi **SMS** cảnh báo | Must | **Chưa làm, lệch BRD** | Plan R2 "chỉ push, không SMS" mâu thuẫn BRD. Developer cần chọn bên |
| REQ-006 | Nội dung có tên máy, **hệ điều hành**, thời gian; không có số tài khoản, số dư, mã đăng nhập, IP | Must | Làm một phần | Push có tên thiết bị + giờ + hotline, **thiếu hệ điều hành**. Không có IP / `device_id` |
| EX-08 / Q-07 | Thiếu thông tin thiết bị | - | **Lệch** | Thiết kế tạm: không chặn đăng nhập, không cảnh báo. Code trả `VALIDATION_ERROR` (Q-04 cũ) |

Trạng thái tài liệu nguồn: SEC-D03 (🔴, dữ liệu xác thực mức Hạn chế thiếu căn cứ thu thập) chưa đóng. Q-02, Q-03, Q-05 của thiết kế chỉ là giả định tạm của Tech lead. Shared context chưa có quyết định (DEC) nào.

## 2. Phạm vi thay đổi

| File | Thay đổi |
|---|---|
| `mbank/devices.py` | File mới (132 dòng): `DEVICE_TRUST_DAYS`, `is_new_device`, `clean_device_name`, `DeviceRegistry`, `LoginAlertService.on_login_success` |
| `tests/test_devices.py` | File mới, 19 test, notifier / audit / đồng hồ giả |
| `changesets/CS-020-001-canh-bao-dang-nhap-thiet-bi-moi.md` | File này |

Không sửa code cũ. `mbank/devices.py` import lại `RequestContext`, `Notifier`, `AuditLog`, `HOTLINE`, `IDEMPOTENCY_TTL` từ `mbank/cards.py` và không tách thành module chung. Không thêm mã lỗi, migration hay thư viện ngoài.

## 3. Phần do AI sinh

| File / vùng | Nguồn gốc | Developer đã đọc kỹ? | Ghi chú |
|---|---|---|---|
| `mbank/devices.py` `LoginAlertService.on_login_success` | AI sinh | Chưa xác nhận | Thứ tự: validate → khoá theo khách → idempotency → kiểm thiết bị → `touch` → audit; push gửi sau khi nhả khoá |
| `mbank/devices.py` `_notify` | AI sinh | Chưa xác nhận | `except Exception` ghi log rồi bỏ qua lỗi; nội dung push do AI tự viết |
| `mbank/devices.py` `clean_device_name`, `is_new_device`, `DeviceRegistry` | AI sinh | Chưa xác nhận | |
| `tests/test_devices.py` | AI sinh | Chưa xác nhận | Dữ liệu bịa (`cust-001`, `device-phone-aaaa`, IP `10.0.0.7`) |
| File này | AI sinh | Chưa xác nhận | |

## 4. Thay đổi cấu hình

| Biến môi trường | Mặc định | DEV / UAT / PROD | Căn cứ |
|---|---|---|---|
| `MBANK_DEVICE_TRUST_DAYS` | `90` | Chưa có giá trị theo môi trường | R4, Q-02 |
| `MBANK_HOTLINE` (đã có từ WO-2026-043) | `1900 0000` | Cần số tổng đài thật | R6 |

Không có secret trong code hay hồ sơ.

## 5. Migration và rollback

Không áp dụng: không có migration (dữ liệu thiết bị nằm trong bộ nhớ). Rollback: revert commit. Sau khi rollback sẽ không còn cảnh báo thiết bị mới.

## 6. Kết quả kiểm tại chỗ

| Việc kiểm | Lệnh | Kết quả |
|---|---|---|
| Unit test toàn bộ | `python3 -m unittest discover -s tests -t .` | Ran 65 tests, OK (46 cũ, 19 mới), Python 3.9.6 |
| Test đồng thời lặp | `python3 -m unittest tests.test_devices.ConcurrencyTest` × 20 | 20/20 OK |
| Kiểm test bắt lỗi thật | Monkeypatch `_customer_lock` trả khoá mới mỗi lần, chạy `ConcurrencyTest` | FAILED (failures=1), đúng như mong đợi |
| Sensor convention | `xdlc sensor` (chỉ trả bộ luật), rồi đối chiếu regex SEC-01/02, LOG-02, PII-01/02/03, ERR-01 và luật JSON của `convention.md` trên 2 file đổi | 0 kết quả. Chưa có chấm tự động của plugin (`~/.xora/plugin/.../convention_sensor.py` không có trên máy) |
| Python 3.10+ | - | Chưa chạy: máy chỉ có Python 3.9.6 |
| Lint / độ phủ | - | Chưa chạy: repo không có công cụ |

## 7. Quét bảo mật

Chưa chạy SAST, quét phụ thuộc và quét secret: repo không có các công cụ này. Không thêm phụ thuộc. `device_name` do client gửi lên được làm sạch trước khi đưa vào push (bỏ ký tự Unicode nhóm C, gồm ký tự đảo chiều `U+202E`).

## 8. Tương thích ngược

Chỉ có code mới, không đổi API cũ. Lớp auth và HTTP chưa có trong repo, nên chưa có nơi nào gọi `on_login_success`. Lớp auth phải gọi hàm này **sau** khi đăng nhập thành công.

## 9. Audit log và giám sát

- Audit ghi qua `AuditLog.record` mỗi khi cảnh báo được gửi đi (thiết bị mới, không phải lần đăng nhập đầu tiên). Các trường: `at`, `actor` (băm mã khách), `action=LOGIN_NEW_DEVICE`, `device` (băm), `ip` (băm, rỗng nếu không có), `requestId`.
- `[GIẢ ĐỊNH]` Lần đăng nhập đầu tiên và thiết bị đã biết không ghi audit.
- Log `mbank.devices` chỉ chứa mã khách và `device_id` đã băm, cùng `request_id`. Có test kiểm việc này.
- Chưa có metric giám sát (số cảnh báo, tỉ lệ push lỗi).

## 10. Feature flag

Không áp dụng.

## 11. Hướng dẫn kiểm thử thủ công

Chạy `python3 -m unittest tests.test_devices -v`. Kiểm tay trong Python với `make()` và `ctx()` ở `tests/test_devices.py`:

| Ca | Bước | Kết quả mong đợi |
|---|---|---|
| Lần đầu | `svc.on_login_success(ctx(PHONE, "r1"), "iPhone")` | `newDevice=True, alerted=False`, không push |
| Thiết bị thứ hai | `ctx(TABLET, "r2")` | `alerted=True`, 1 push, 1 audit |
| Gọi lặp | gọi lại `ctx(TABLET, "r2")` | Kết quả cũ, không push thêm |
| Quá N ngày | `clock.t += timedelta(days=91)`, `ctx(PHONE, "r3")` | `alerted=True` |
| Push lỗi | `make(notify_fail=True)` | Vẫn trả kết quả, có log warning |

## 12. Nợ kỹ thuật cố ý

| Vị trí | Nội dung | Hướng nâng cấp |
|---|---|---|
| `DeviceRegistry.__init__` — `TODO WO-2026-020` | Thiết bị đã biết lưu trong bộ nhớ một tiến trình | Chuyển sang CSDL / kho dùng chung |
| `LoginAlertService.__init__` — `TODO WO-2026-020` | Idempotency và khoá theo khách nằm trong bộ nhớ | Kho dùng chung và khoá phân tán khi chạy nhiều instance |
| `_notify` | Gửi push đồng bộ, lỗi chỉ ghi log | Gửi sự kiện tới Notification Hub bất đồng bộ |
| `_idem` | Chưa dọn bản ghi hết hạn | Dọn theo TTL khi có kho dùng chung |

## 13. Giới hạn đã biết và câu hỏi mở

- Code làm theo plan R1–R7, không theo BRD. Mục 1A liệt kê chỗ lệch: REQ-005 (SMS), REQ-006 (thiếu hệ điều hành), REQ-002 (đối tượng nhận push), EX-08 (thiếu `device_id`), hạn tin cậy N ngày. REQ-003/004 chưa làm vì thiết kế đang chặn.
- Q-01..Q-04 của hồ sơ khác với Q-02/Q-03/Q-05/Q-07 của thiết kế. Cần ánh xạ khi có DEC chính thức.
- Q-01: Lần đăng nhập đầu tiên của khách có cần cảnh báo không? Hiện chọn không.
- Q-02: Giá trị N chính thức là bao nhiêu? Hiện là 90, cấu hình được.
- Q-03: Push có cần nút "Không phải tôi" không? Hiện không có.
- Q-04: Thiếu `device_id` thì từ chối hay coi là thiết bị mới? Hiện từ chối bằng `VALIDATION_ERROR`.
- Đăng nhập lại cùng `request_id` sau 24 giờ được xem là yêu cầu mới.
- `device_id` do client cấp nên có thể bị giả mạo. Kẻ gian biết `device_id` của khách sẽ tránh được cảnh báo. Việc ràng buộc thiết bị (device binding, khoá thiết bị) nằm ngoài phạm vi WO này.
- Nội dung push và nhãn `"thiết bị mới"` do AI tự đặt.
- Không có HTTP layer hay lớp auth. Chưa chạy trên Python 3.10+.

## Sai khác so với chuẩn

| Mục chuẩn | Mức | Tình trạng | Người chấp nhận | Thời điểm | Lý do |
|---|---|---|---|---|---|
| 1. Truy vết (mã `REQ-xxx`, version thiết kế) | 🔴 | Phát hành nguyên trạng | Developer (chưa ghi tên) | 2026-12-01 | Đã map REQ ở mục 1A; cột Truy vết mục 1 vẫn theo R1–R7 |
| Lệch BRD: REQ-005 (SMS), REQ-006 (thiếu hệ điều hành), REQ-002, EX-08, hạn tin cậy N ngày | 🔴 | Phát hành nguyên trạng (theo code hiện tại) | Developer (chưa ghi tên) | 2026-12-01 | Developer chọn giữ code, chờ BA/PO/Tech lead xác nhận. Chưa có DEC chính thức |
| 3. Phần do AI sinh (cột đã đọc kỹ) | 🔴 | Phát hành nguyên trạng | Developer (chưa ghi tên) | 2026-12-01 | Developer chưa xác nhận đã đọc vùng nào |
| 4. Thay đổi cấu hình (giá trị theo môi trường) | 🔴 | Phát hành nguyên trạng | Developer (chưa ghi tên) | 2026-12-01 | Chưa có giá trị UAT/PROD cho `MBANK_DEVICE_TRUST_DAYS`, `MBANK_HOTLINE` |
| 6. Kết quả kiểm tại chỗ (lint, độ phủ, Python 3.10+) | 🔴 | Phát hành nguyên trạng | Developer (chưa ghi tên) | 2026-12-01 | Repo không có linter/công cụ độ phủ; máy chỉ có Python 3.9.6 |
| 7. Quét bảo mật | 🔴 | Phát hành nguyên trạng | Developer (chưa ghi tên) | 2026-12-01 | Chưa chạy SAST, quét phụ thuộc, quét secret |

## Nhật ký thay đổi

- v1: bản đầu, `status: draft`.
- v2: Developer bảo commit và mở PR vào `main`. Điền commit `0d68b19`, `status: awaiting_review`.
- v3: Developer bảo lập changeset, đẩy lên và chuyển bước cho QC; không trả lời khối cảnh báo lệch chuẩn. Nộp nguyên trạng, thêm mục *Sai khác so với chuẩn* (`chưa phản hồi`), điền PR #5.
- v4: Developer chọn `phát hành`: giữ nguyên nội dung, 5 điểm lệch chuẩn đổi tình trạng sang `Phát hành nguyên trạng` (2026-12-01). Cột *Người chấp nhận* chưa có tên, Developer tự điền.
- v5 (nộp): Developer chọn lập hồ sơ theo code hiện tại, đẩy lên và chuyển bước; `status: awaiting_review`. Không sửa code. Đối chiếu BRD/thiết kế: Thêm mục 1A, cập nhật `inputs`, mục 13. Phát hiện lệch BRD (REQ-005, REQ-006, REQ-002, EX-08). Các điểm lệch ghi trong *Sai khác so với chuẩn* với tình trạng `Phát hành nguyên trạng`. Cột *Người chấp nhận* chưa có tên, Developer tự điền.
