# Lecturer Schedule OCR v0.4 — xuất ma trận tự động

## Chạy

Cài Tesseract OCR và các thư viện trong `requirements.txt`, đặt ảnh lịch vào
`screenshots/`, sau đó chạy từ thư mục chứa `main.py`:

```sh
python main.py scan
```

Lệnh này nhận diện sự kiện, ước lượng giờ bắt đầu và xuất luôn `output/a_pij.csv`.
`python main.py` cũng chạy toàn bộ quy trình. Không cần sửa cột xác nhận hay điền
`input/session_review.csv`.

Để tạo lại ma trận từ CSV đã scan:

```sh
python main.py build
```

## Đầu vào

- `input/lecturers.csv`: danh sách giảng viên và thứ tự hàng trong ma trận.
  `scan` tự bổ sung mã giảng viên mới sau khi nhận diện thành công các ảnh,
  giữ nguyên tên, các cột bổ sung và thứ tự giảng viên đã có. Mã mới được thêm
  ở cuối, tên để trống; cùng mã xuất hiện ở nhiều ảnh/tuần chỉ được thêm một lần.
  Nếu chưa có file này, `scan` tự tạo. `build` chỉ dùng danh sách đã lưu.
- `input/day_mapping.csv`: ngày thực tế tăng dần, `day_index` liên tục từ 0.
- `screenshots/`: ảnh lịch tuần, bố cục 7 cột ngày như các ảnh mẫu.
  Hỗ trợ ảnh cắt riêng lịch hoặc ảnh toàn màn hình có menu và thanh trình duyệt.
  Chương trình tìm hàng ngày tháng để tách vùng lịch chính trước khi nhận diện.
  Giữ rõ hàng ngày tháng và tiêu đề giảng viên; cần nhận diện ít nhất 4 ngày
  cùng tuần, thẳng hàng để tự tách ảnh toàn màn hình.

## Đầu ra

- `image_review.csv`: `source_image, lecturer_id, week_monday, detected_event_count`.
  Tên file được giữ để tương thích; không còn yêu cầu duyệt thủ công.
- `detected_events.csv`: `source_image, lecturer_id, week_monday, date,
  morning_busy, afternoon_busy, estimated_start`.
- `a_pij.csv`: một hàng mỗi giảng viên, cột `lecturer_id` và các cột
  `day0_session1, day0_session2, ...` theo `day_mapping.csv`.

Không xuất `axis_ticks.csv`; bản cũ của file này được xóa khi chạy `scan`.
Trục giờ và tọa độ vẫn có thể được dùng nội bộ, không xuất ra CSV.

## Quy tắc tự động

- `a_pij=0`: bận/không bố trí; `a_pij=1`: rảnh theo lịch đã nhận diện.
- Buổi 1: `[00:00,12:10)`; buổi 2: `[12:10,24:00)`.
- Chỉ dùng `estimated_start` để phân buổi: trước 12:10 bận sáng, từ 12:10
  bận chiều. Không xét giờ kết thúc, kể cả sự kiện kéo dài qua hai buổi.
- `estimated_start` lấy từ giờ OCR hoặc suy từ trục giờ khi OCR không đọc được.
  Nếu trống thì tính bận cả hai buổi; giờ sai định dạng hoặc ngoài 00:00–23:59 báo lỗi.
- Để sửa kết quả, sửa `estimated_start` rồi chạy `build`. Lệnh này tính lại
  `morning_busy`, `afternoon_busy` trong CSV và xuất lại ma trận. Hai cột busy
  là kết quả suy ra, không dùng để ghi đè giờ bắt đầu. CSV cũ có `start_time`,
  `end_time` cũng được chuyển sang định dạng mới khi chạy `build`.
- Có ảnh của giảng viên/tuần và không phát hiện sự kiện trong buổi: tính rảnh.
  Đây là giả định ảnh đầu vào chứa đầy đủ lịch tuần. Ảnh cắt/cuộn có thể bỏ sót
  sự kiện ngoài vùng hiển thị; ví dụ PU0442 chỉ hiển thị từ khoảng 12:00.
- Không có ảnh cho giảng viên/tuần: tính không bố trí (`0`) cho tuần đó.
- Nhiều ảnh cùng giảng viên/tuần: hợp các buổi bận; sự kiện trùng không đổi ma trận.
- Ảnh lỗi, không xác định được giảng viên/ngày/tuần hoặc dữ liệu không hợp lệ:
  báo lỗi và không giữ ma trận cũ để tránh dùng nhầm kết quả.

OCR vẫn có thể đọc sai giờ hoặc bỏ sót ô lịch. Ma trận là kết quả tự động theo
những quy tắc trên, không phải lịch đã được con người xác nhận.
