# Pipeline OCR lịch giảng viên v0.3 — chỉ bận/rảnh

## Quy tắc
- Buổi sáng: [00:00, 12:10); buổi chiều: [12:10, 24:00).
- Một sự kiện [start,end) làm **bận** buổi nếu giao nhau với buổi đó.
- Không nhận diện tên môn học, phòng học hoặc lớp học.
- Ảnh chưa đầy đủ hoặc OCR không đọc được giờ **không được suy ra rảnh**.
- OCR chỉ là gợi ý; kiểm duyệt trước khi xuất dữ liệu.

## Cài đặt trên Windows
Cài Python 3.10+, Tesseract OCR và thêm tesseract.exe vào PATH. Sau đó:

```powershell
pip install -r requirements.txt
python main.py scan
```

Đưa ảnh vào `screenshots/`. Xem `output/image_review.csv` và `output/detected_events.csv`.

## Kiểm duyệt
1. Trong `image_review.csv`, kiểm tra `lecturer_id`, `week_monday`, số khối sự kiện. Đặt `reviewed=1` khi đã kiểm tra ảnh. Đặt `full_day_coverage=1` **chỉ khi** ảnh đó đủ chứng minh lịch cả tuần bao phủ đầy đủ; với ảnh phải cuộn, để `0` nếu ảnh chỉ là một phần. **Hiện tại các ảnh từng phần chưa tự động được xác nhận bao phủ toàn bộ khi ghép**; nếu toàn bộ ảnh ghép đã được kiểm tra, cần bổ sung một dòng xác nhận tổng hợp cho tuần đó hoặc đánh dấu coverage qua ảnh đã xác nhận đủ. Không đánh dấu `1` cho ảnh thiếu vùng chỉ để vượt kiểm tra.
2. Trong `detected_events.csv`, kiểm tra `date`, `start_time`, `end_time`, hai cột `morning_busy`, `afternoon_busy`; thêm sự kiện bị bỏ sót, xóa khối nhận diện thừa. Đặt `confirmed=1` cho các dòng đã kiểm tra. Nếu giờ sai, sửa cả cột buổi tương ứng cho thống nhất. Khi build, giờ là nguồn tính toán cuối cùng.
3. Danh sách mã ở `input/lecturers.csv`, ánh xạ ngày ở `input/day_mapping.csv` phải đầy đủ.
4. Chạy `python main.py build`. Nếu còn ngày/buổi UNKNOWN, chương trình chặn xuất `a_pij.csv`.

### Lưu ý
Ảnh lịch trống hoàn toàn vẫn cần xác nhận trang tải xong và lịch bao phủ đầy đủ. Mã giảng viên từ `image_review.csv` đã sửa sẽ được dùng cho các sự kiện tương ứng khi build. Bản này vẫn dùng thuật toán phát hiện khối màu heuristic và Tesseract nên có thể bỏ sót sự kiện, không phải hệ thống OCR đã được xác thực.

## MATLAB
```matlab
A = readmatrix('output/a_pij.csv');
P = size(A,1); numDays = size(A,2)/2;
a_pij = permute(reshape(A,[P,2,numDays]),[1,3,2]);
```
