# OCR v0.2 — thử nghiệm

- Giữ lại toàn bộ bộ xử lý CSV và kiểm duyệt của v0.1.
- Dùng tên file dạng `sample_PU1450.png` làm gợi ý mã cán bộ khi OCR header đọc nhầm. Cần đối chiếu thủ công với ảnh gốc.
- Chuẩn hoá văn bản OCR để bớt ký tự lạ; **không khẳng định đã khôi phục đúng tên học phần**.
- Thử nhiều phương án nhị phân hoá, phóng to, PSM và chỉ cho phép ký tự số/giờ trong bước đọc thời gian.
- Giữ `confirmed=0`, `reviewed=0`, `full_day_coverage=0` để tránh xuất a_pij chưa kiểm duyệt.
- Đây là bản thử nghiệm. Chưa hỗ trợ ghép ảnh cuộn tự động hay tự xác nhận tuần trống.

Chạy: `pip install -r requirements.txt` rồi `python main.py scan`.
