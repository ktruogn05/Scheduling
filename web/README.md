# Web lập lịch hội đồng — bản nội bộ

Ứng dụng Streamlit chạy cùng máy với MATLAB và Optimization Toolbox. Mô hình
liên kết nằm trong `../solve_coupled_web.m`; không thay đổi `solve_coupled.m`.
Không cần đưa dữ liệu giảng viên/sinh viên lên dịch vụ hosting.

## Khởi động

Mở PowerShell trong thư mục này:

```powershell
python -m pip install -r requirements.txt
python -m streamlit run app.py --server.address 127.0.0.1
```

Mở `http://localhost:8501`. Có thể dùng `start_web.ps1` từ thư mục cha.
MATLAB phải nằm trong PATH (ví dụ `F:\bin`). Tesseract cần được cài nếu dùng OCR;
adapter hiện nhận vị trí `C:\Program Files\Tesseract-OCR\tesseract.exe` hoặc PATH.

Worker ưu tiên MATLAB Engine đã cài. Nếu Engine không khả dụng, chế độ `auto`
chạy cùng hàm MATLAB bằng `matlab -batch`, không thay đổi thuật toán.
Cài Engine tương thích bản MATLAB/Python theo hướng dẫn MathWorks:

```powershell
python -m pip install "F:\extern\engines\python"
```

Thay `F:\` bằng `matlabroot` thực tế. Không cài một phiên bản Engine ngẫu nhiên
từ PyPI khác bản MATLAB trên máy. Backend truyền đường dẫn JSON qua hàm
`solve_coupled_json`, tránh phụ thuộc chuyển kiểu `dict` → `struct`.

## Luồng sử dụng

1. Nhập tên đợt và chọn từng ngày trong khung lịch **Ngày tổ chức**. Nhấn lại để
   bỏ chọn, chuyển tháng/năm để chọn nhiều ngày không liên tiếp. Ngày đã chọn
   được giữ khi chuyển tháng và tự sắp xếp tăng dần; tối đa 60 ngày.
2. Tải Excel học vị và sinh viên (có GVHD và tên phản biện). Web tự tạo ma trận
   phản biện: mỗi nhóm dùng số hội đồng ít nhất thỏa 5–6 SV/HĐ. Nhóm không thể
   chia sẽ báo tên phản biện và số sinh viên cần kiểm tra. Ma trận phản biện có
   sẵn có thể tải trong mục tùy chọn để dùng cách phân chia riêng.
   Xem phản biện từng hội đồng trong tab Kiểm tra dữ liệu. Lịch trống là tùy chọn.
   Cột lịch có số ngày được chọn theo ngày đã nhập; cột chỉ ghi sáng/chiều
   được ghép lần lượt theo thứ tự.
3. Trong tab kiểm tra, nhận diện ảnh hoặc sửa ma trận FREE/BUSY/UNKNOWN.
   Nhấn **Lưu lịch đã đối soát** trước khi chạy.
4. Xác minh riêng các GVHD thật sự ngoài danh sách. Với lỗi chính tả hoặc tên
   không khớp, sửa workbook và tạo đợt mới.
5. Đối soát dữ liệu và nhấn **Bắt đầu xếp lịch**. Web tự dùng giới hạn giải
   3.600 giây và hệ số ưu tiên 10; không yêu cầu người dùng chỉnh hai tham số này.
6. Theo dõi trạng thái/log, hủy khi cần; xem bảng kết quả và tải Excel với ngày
   thực tế. File MATLAB gốc dùng chỉ số ngày tương đối vẫn được giữ riêng.

Nút **Nạp bộ dữ liệu thử** đọc ba Excel học vị, sinh viên và lịch trống ở thư mục
cha, rồi tự tạo ma trận phản biện.
Người dùng chọn năm của bộ dữ liệu thử vì Excel lịch chỉ ghi tháng/ngày.

## Quy tắc dữ liệu và OCR

- Nhận diện ảnh xử lý đồng thời tối đa 3 ảnh, có thanh tiến độ theo số ảnh hoàn tất.
  Kết quả OCR được lưu riêng trong `runs/<uuid>/ocr_cache/`; bấm nhận diện lại
  dùng kết quả đã lưu nếu nội dung ảnh, tên file và mã nguồn các bộ đọc không đổi.
  Ngày tổ chức và mã GV vẫn được kiểm tra lại. Thứ tự kết quả theo thứ tự tải lên;
  lỗi của một ảnh không chặn các ảnh khác. Đổi bộ đọc tự làm mất hiệu lực cache cũ.

- Danh sách giảng viên và sinh viên được đọc theo tên cột, không theo thứ tự.
  Nhận diện các tên phổ biến như mã nhân sự/mã GV, mã SV/MSSV, họ và tên,
  học vị, GVHD, GVPB; bỏ qua dấu, kiểu chữ và dấu câu trong tiêu đề.
  Tìm dòng tiêu đề trong 30 dòng đầu; STT, ngày sinh, lớp và các cột phụ không
  được dùng để lập lịch. Có thể để trống tên sheet sinh viên để tự tìm bảng.
  Nhiều bảng phù hợp hoặc cột cùng nghĩa sẽ báo lỗi để người dùng phân biệt.
  Xem ánh xạ tại **Các cột Excel đã nhận diện**. Excel lịch sáng/chiều và
  ma trận phản biện tùy chọn vẫn dùng cấu trúc chuyên biệt hiện có.
- Ghép lịch theo mã giảng viên, không theo vị trí dòng.
- Excel lịch nhận diện cột mã GV và các cặp Sáng/Chiều (hoặc AM/PM) ở dòng
  tiêu đề thứ hai; tự bỏ qua các cột phụ, kể cả cột ghi chú có nội dung.
  Cột ghi số ngày (sáng 3, chiều 3…) được chọn theo ngày tổ chức; bỏ qua ngày
  không chọn. Kiểu này yêu cầu các ngày cùng tháng/năm, kiểm tra tháng trên
  tiêu đề nếu có. Cột chỉ ghi sáng/chiều vẫn ghép theo thứ tự ngày đã nhập.
  Trong Excel lịch, x/1 = FREE, ô trống/0 = BUSY; UNKNOWN ghi rõ vẫn là chưa
  xác định. Quy ước ô trống này không áp dụng cho kết quả OCR.
- Cột học vị nhận ThS/Thạc sĩ → 0; TS/Tiến sĩ, PGS.TS, GS.TS, TSKH → 1.
  Web tự mã hóa khi xuất input MATLAB; vẫn nhận file 0/1 có sẵn. Ô trống hoặc
  học vị không nhận diện được sẽ báo dòng cần sửa, không mặc định thành 0.
  Tên GV trùng sau chuẩn hóa bị chặn để tránh ánh xạ mơ hồ.
- Mỗi hội đồng có một phản biện, mỗi SV có phản biện hợp lệ; kiểm tra sức chứa
  5–6 SV/HĐ cho cả tổng và từng nhóm phản biện.
- Chặn mọi UNKNOWN trước khi tạo input MATLAB.
- Web dùng `session_geometry_reader.scan_image`: nhận diện cột ngày và vị trí
  đầu tiêu đề màu của sự kiện so với mốc **12:00** trên trục giờ. Có ít nhất một
  sự kiện phía trên → BUSY sáng; phía dưới → BUSY chiều. Nhiều sự kiện cùng buổi
  chỉ tạo một ô BUSY. Không OCR giờ bắt đầu/kết thúc trong từng sự kiện.
  Mốc 12h được hiệu chuẩn từ ít nhất ba nhãn giờ nhất quán, kể cả khi ảnh chỉ
  hiển thị buổi sáng hoặc chiều. Không đủ bằng chứng thì báo lỗi ảnh, không dùng
  vạch chia cố định theo chiều cao.
  Đầu sự kiện sát mốc (±2 pixel) được đánh dấu bận cả hai buổi để đối soát.
  Phân loại này theo vị trí đầu sự kiện, không suy thời lượng từ thân ô trắng;
  người dùng cần kiểm tra riêng sự kiện kéo dài qua trưa. Không cần kẻ đường đỏ.
- **Giới hạn OCR hiện tại:** chưa có điểm tin cậy/độ phủ được hiệu chuẩn. Sự kiện
  đọc được chỉ tạo gợi ý BUSY; không suy FREE từ việc không thấy sự kiện. Người
  dùng kiểm tra ảnh và hoàn thiện ô UNKNOWN. Chưa đạt mục tiêu nhận diện FREE
  hoàn toàn tự động trong kiến trúc dài hạn. Không dùng giả định tự động FREE
  của CLI cũ khi ảnh không có sự kiện; luồng CLI vẫn được giữ riêng.
- Gộp OCR vào lịch giữ trạng thái đã nhập ở ô khác; bằng chứng BUSY mới ghi đè
  FREE cũ. Có thể chỉnh lại sau khi kiểm tra ảnh.

## Vận hành

`runs/<uuid>/` chứa uploads, Excel chuẩn hóa, cấu hình, ngày thực tế, trạng thái,
nhật ký và kết quả. Dữ liệu đầu vào được khóa sau khi gửi tác vụ. Mỗi lần chạy
là độc lập; file kết quả không bị ghi đè giữa các phiên.

Worker là tiến trình riêng; tải lại/đóng trình duyệt không hủy công việc. Khóa
file của hệ điều hành giới hạn **một MATLAB đang giải** trên một máy. Các worker
khác chờ; chưa bảo đảm thứ tự FIFO. Trạng thái tác vụ `succeeded` nghĩa là xử lý
thành công, không nhất thiết có nghiệm. Trạng thái nghiệm được lưu riêng.

Timeout toàn tác vụ = thời gian giải + 600 giây cho khởi động, đọc/ghi và dựng
mô hình. Hủy/timeout kết thúc cây tiến trình của tác vụ. Worker chết bất thường
được nhận diện khi xem trạng thái; không tự chạy lại để tránh dùng kết quả cũ.
Link `?run=<uuid>` và lịch sử bên trái giúp mở lại lần chạy sau khi tải lại trang.

Đây là ứng dụng **một máy nội bộ tin cậy**, chưa có đăng nhập/phân quyền theo
người dùng. Mọi người truy cập ứng dụng đều xem được lịch sử. Giữ bind localhost;
cần bổ sung xác thực và phân quyền trước khi mở ra mạng chung. `runs/` được loại
khỏi Git; quản trị viên cần xóa dữ liệu hết hạn sau khi dừng các tác vụ liên quan.

Giới hạn bản này: 20 MB/workbook, 100 ảnh/lần (15 MB/ảnh), 60 ngày,
500.000 biến MILP. Web mặc định giới hạn giải 1 giờ; backend cho phép tối đa
4 giờ khi cấu hình riêng. Chưa thêm giới hạn phòng,
số hội đồng đồng thời hoặc thay đổi các ràng buộc toán học gốc.

## Trợ lý chat

Nhấn **biểu tượng robot trên thanh công cụ bên phải** để mở **Trợ lý hướng dẫn**.
Biểu tượng luôn hiện ngay khi vào trang. Bảng chat cố định bên phải, có nút đóng,
vùng hội thoại cuộn riêng và ô nhập ở đáy. Trên màn hình rộng, vùng làm việc thu
gọn để nhường chỗ; trên màn hình nhỏ, chat mở phủ vùng nội dung và có thể đóng
để quay lại thao tác. Đóng/mở không xóa lịch sử. Có thể chọn câu hỏi gợi ý, nhập câu hỏi tiếng Việt, hỏi tiếp hoặc
nhấn **Xóa cuộc trò chuyện**. Chat chỉ hướng dẫn; không sửa lịch, chạy MATLAB
hoặc hủy tác vụ. Tra cứu từng sinh viên/hội đồng vẫn thực hiện trong bảng Kết quả.

Mặc định dùng **FAQ tại máy**, không cần khóa API và không gửi câu hỏi ra ngoài.
FAQ bao gồm hai Excel bắt buộc, hai Excel tùy chọn, sheet/cột, ma trận phản biện
tự tạo, lịch Excel, OCR/UNKNOWN, xác nhận FREE, GVHD, trạng thái và tải kết quả.
Ngữ cảnh đọc lại lúc gửi: trạng thái từ `jobs.state`, số UNKNOWN từ CSV đã lưu,
số lượng tổng hợp từ draft và trạng thái nghiệm từ result. Không đọc workbook
kết quả chi tiết hoặc ảnh để gửi AI. Với đợt failed, bộ phân loại đọc thông báo
trong state và tối đa 16 KiB cuối mỗi nhật ký MATLAB/controller tại máy. Chỉ mã
nhóm lỗi, tên nguồn và hướng dẫn cố định được đưa vào ngữ cảnh; không gửi log thô.
Tab đang mở không được suy đoán.

FAQ ưu tiên chủ đề cụ thể (ràng buộc, học vị, phản biện...) trước từ chung như
“xếp lịch”. Câu hỏi bước tiếp theo dùng trạng thái hiện tại, không lấy chủ đề cũ
để thay thế. Chẩn đoán hiện nhận diện một số lỗi: quá thời gian toàn tác vụ,
tiến trình dừng, giấy phép MATLAB, học vị, sức chứa hội đồng, UNKNOWN và mã trùng/trống.
Lỗi chưa nhận diện sẽ yêu cầu dòng lỗi cụ thể, không tự quy thành lỗi cột Excel.
Các nhóm và hướng dẫn nằm trong `services/chat_diagnostics.py`; FAQ và từ khóa
nằm trong `services/chat_knowledge.py`. Đây vẫn là bộ luật hữu hạn, không tự học
từ kho hội thoại. Khi bổ sung tình huống, thêm kiểm thử câu hỏi thực tế và câu hỏi
dễ nhầm trong `tests/test_chat.py`.

Nhấn **Đoạn chat mới** để bắt đầu hội thoại khác mà vẫn giữ chat cũ; chọn lại tại
**Lịch sử trò chuyện**. **Xóa cuộc trò chuyện** chỉ xóa hội thoại đang chọn.
Chat được lưu trên máy trong `runs/chat_history.sqlite3`, tách theo đợt (hoặc nhóm
chưa tạo đợt). URL `?chat=<uuid>` giúp mở lại đúng cuộc trò chuyện sau khi tải lại.
Toàn bộ hội thoại được giữ, tối đa 200 cặp hỏi/đáp mỗi chat; chỉ 10 cặp gần nhất
được dùng làm ngữ cảnh trả lời. Hội thoại không hoạt động trong 30 ngày sẽ được
dọn khi mở kho lịch sử. Không ghi nội dung vào log. Lịch sử này thuộc ứng dụng
localhost tin cậy: người có quyền truy cập ứng dụng/máy có thể xem các hội thoại
của cùng đợt; chưa có phân quyền cá nhân hoặc mã hóa kho chat. Không đưa ứng dụng
ra mạng chung khi chưa bổ sung xác thực. Câu trả lời cũ giữ ngữ cảnh tại lúc hỏi.
Lỗi thao tác được lưu dưới dạng nhóm lỗi đã lọc, không lưu nguyên tên/mã/đường dẫn;
xóa khi chuyển đợt hoặc thực hiện lại thao tác. UUID không phải quyền truy cập:
giới hạn ứng dụng localhost tin cậy ở phần Vận hành vẫn áp dụng.

### Bật AI tùy chọn

Adapter dùng [OpenAI Responses API](https://developers.openai.com/api/docs/guides/text).
Người vận hành cấu hình trong môi trường của tiến trình chạy Streamlit:

- `CHAT_AI_ENABLED=true`: cho phép kết nối AI.
- `CHAT_AI_MODEL`: ID model hỗ trợ Responses API mà tài khoản có quyền dùng.
- `OPENAI_API_KEY`: khóa lấy từ môi trường/kho bí mật phía máy chủ; không ghi vào
  mã nguồn, `runs/`, lệnh được chia sẻ hoặc giao diện.

Thiếu một mục thì vẫn chạy FAQ. Khởi động lại Streamlit sau khi đổi biến môi trường.
Không tự chọn model hoặc tự bật kết nối dựa vào việc máy có một khóa API khác.
Khi AI đã được cấu hình, người dùng tích **Dùng AI** trong vùng chat để cho phép
gửi câu hỏi, các lượt chat trước đó đã dùng AI của cùng đợt và ngữ cảnh tổng hợp.
Các lượt hỏi ở chế độ FAQ không được gửi hồi tố. Nội dung người dùng tự gõ có thể
chứa thông tin cá nhân; giao diện nhắc kiểm tra trước khi chọn gửi. Bỏ chọn để dùng
FAQ. Không có công cụ gọi hàm hay quyền thực thi được cấp cho model.

Giới hạn: 2.000 ký tự/câu hỏi, 8.000 ký tự lịch sử gửi AI, 1.000 token đầu ra mỗi
lượt, 20 giây timeout I/O, không tự retry, tối đa 30 yêu cầu AI/phiên (kể cả lỗi),
cách nhau ít nhất 3 giây. Xóa chat không đặt lại ngân sách AI. Các giới hạn này
kiểm soát lượng sử dụng, không phải hạn mức tiền cố định; chi phí phụ thuộc model.
Đặt hạn mức chi phí của dự án tại nhà cung cấp nếu cần giới hạn tài khoản.
Yêu cầu dùng `store=false`; điều này không thay thế chính sách lưu dữ liệu của nhà
cung cấp. Lỗi mạng, giới hạn tốc độ, cấu hình không hợp lệ hoặc phản hồi rỗng/chưa
hoàn tất chuyển sang FAQ, không hiện khóa hoặc nội dung lỗi HTTP.

Mã được tách tại `chat_ui.py`, `services/chat.py`, `chat_context.py`,
`chat_knowledge.py`, `chat_provider.py`. Khi đổi giao diện/quy trình, cập nhật FAQ
và các kiểm thử chat cùng nhau.

## Kiểm thử

```powershell
python -m unittest discover -s tests -v
```

Kiểm tra riêng chat: `python -m unittest discover -s tests -p test_chat.py -v`.
Kiểm tra trình duyệt thật (cần Playwright và Chromium):
`python tests/smoke_chat_browser.py`. Script dùng thư mục run tạm, tắt AI,
không chạy MATLAB, kiểm tra desktop/mobile và lưu ảnh trong `test-artifacts/`.

Kiểm thử giao diện dùng Streamlit AppTest; không thay thế kiểm tra bằng trình
duyệt. Kết quả nghiệm cần kiểm tra độc lập với dữ liệu đầu vào, không chỉ dựa
vào file Excel có tồn tại. Các lần smoke test MATLAB lưu trong `runs/`.

### Kết quả kiểm chứng ngày 13/10/2026

**Bổ sung chatbot ngày 16/10/2026:** 43/43 kiểm thử web đạt (14 kiểm thử chat mới).
Cập nhật lưu lịch sử cùng ngày: **45/45 kiểm thử đạt**. Trình duyệt desktop/mobile
đã kiểm tra gửi nhiều tin, reload khôi phục chat, tạo đoạn chat mới, chọn chat cũ
và xóa riêng hội thoại đang chọn. Kho SQLite không bị đưa vào Git vì nằm trong `runs/`.
Smoke test Chromium thật đạt cho 1440×1000 và 390×844: tương tác chat bằng bàn
phím, xóa hội thoại, không tràn ngang và truy cập nút tạo đợt. Đã xem ảnh kiểm tra.
AI mới kiểm thử adapter/phản hồi giả lập; chưa có khóa và model trong môi trường
để nghiệm thu provider thật. FAQ đã hoạt động. Các kết quả MATLAB bên dưới là
kết quả kiểm chứng trước đây, không phải lần chạy lại trong đợt bổ sung chat.

- Python 3.11, Streamlit 1.57, MATLAB R2026a và Optimization Toolbox.
- 14 kiểm thử web/dữ liệu/OCR adapter/tác vụ và 15 kiểm thử hồi quy OCR đã qua.
- Streamlit phục vụ trang và endpoint health HTTP 200; AppTest kiểm tra nạp bộ
  Excel gốc, gửi cấu hình, mở lại run, trang kết quả thật và trường hợp vô nghiệm.
- Engine thật: bộ nhỏ 3 GV/5 SV/1 HĐ tối ưu với chi phí 0; bộ không có buổi rảnh
  trả `no_feasible_solution`, exitflag -2, không xuất workbook.
- Bộ Excel gốc 54 GV/171 SV/29 HĐ/9 ngày: 61.857 biến, `optimal`, exitflag 1,
  chi phí **46**, 8,90 giây từ JSON bridge đến ghi kết quả (không gồm khởi động
  Engine). Có đủ 29 hội đồng và 171 SV, vượt toàn bộ kiểm tra trong `verify.py`.
  Run kiểm chứng: `bfc232160fea4f16bf2c7879643e17af`.
- Đã kiểm tra hủy tác vụ đang chạy và đang chờ. Chưa kiểm thử tự động nhánh
  timeout, dừng do hết thời gian nhưng có nghiệm, hoặc chạy batch dự phòng.
- MATLAB không khởi động được trong sandbox của công cụ phát triển; đã chạy
  thành công ngoài sandbox. Khi sử dụng, khởi động ứng dụng từ PowerShell thông
  thường. Không cần sửa giấy phép/cấu hình hệ thống trong quá trình triển khai.
- Chưa nghiệm thu trực quan trên trình duyệt và chưa hiệu chuẩn độ tin cậy OCR.
- OCR ảnh thực `PU0442.png`: nhận diện 1 sự kiện, tạo 1 ô BUSY, không tự suy
  FREE; các ô chưa đủ bằng chứng giữ UNKNOWN.

Tham khảo API: [Streamlit fragments](https://docs.streamlit.io/develop/concepts/architecture/fragments),
[cài MATLAB Engine](https://www.mathworks.com/help/matlab/matlab_external/install-the-matlab-engine-for-python.html).
