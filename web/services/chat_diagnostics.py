"""Local error classification: only reviewed codes and advice leave this module."""
from .chat_knowledge import normalize


DIAGNOSTICS = {
    'timeout': ('Vượt thời gian toàn tác vụ', 'Kiểm tra phần cuối nhật ký để biết MATLAB dừng ở bước nào. Nếu đang giải, cân nhắc tăng thời gian giải ở đợt mới; nếu đang khởi động, kiểm tra môi trường MATLAB. Tăng thời gian không bảo đảm tìm được lịch.'),
    'stopped': ('Tiến trình dừng bất thường', 'Kiểm tra máy có khởi động lại hoặc tiến trình Python/MATLAB bị đóng không. Xem nhật ký xử lý, khắc phục việc gián đoạn rồi tạo đợt mới từ dữ liệu đã lưu.'),
    'license': ('Dấu hiệu lỗi giấy phép MATLAB', 'Nhờ người vận hành kiểm tra giấy phép MATLAB và Optimization Toolbox trên máy chạy ứng dụng, thử mở MATLAB rồi chạy lại bằng đợt mới khi giấy phép hoạt động.'),
    'degree': ('Học vị không hợp lệ', 'Kiểm tra cột học vị trong Excel: dùng ThS/Thạc sĩ, TS/Tiến sĩ hoặc mã 0/1; không để trống. Sửa file và tạo đợt mới.'),
    'capacity': ('Số sinh viên không phù hợp giới hạn hội đồng', 'Đối chiếu số sinh viên của từng nhóm phản biện với giới hạn 5–6 sinh viên/hội đồng. Điều chỉnh phân công phản biện hoặc ma trận hội đồng rồi tạo đợt mới; chỉ tăng thời gian giải không sửa được lỗi đầu vào này.'),
    'unknown': ('Lịch rảnh còn giá trị chưa xác định', 'Đối soát UNKNOWN thành FREE/BUSY và lưu lịch trước khi gửi tác vụ. Nếu đợt đã khóa, tạo đợt mới với dữ liệu đã sửa.'),
    'codes': ('Mã sinh viên hoặc giảng viên trống/trùng', 'Kiểm tra cột mã trong Excel, bổ sung mã trống và sửa mã trùng; đối chiếu mã giữa các bảng rồi tạo đợt mới.'),
}

PATTERNS = {
    'timeout': ('vuot thoi gian toan tac vu',),
    'stopped': ('tien trinh da dung bat thuong',),
    'license': ('license checkout failed', 'license manager error'),
    'degree': ('solve_coupled:degree', 'cot hoc vi phai chua 0 hoac 1', 'phai la 0 hoac 1'),
    'capacity': ('solve_coupled:capacity', 'tong sinh vien khong phu hop gioi han', 'khong the chia thanh cac hoi dong'),
    'unknown': ('solve_coupled:unknownavailability',),
    'codes': ('ma giang vien trong hoac trung', 'ma sinh vien trong hoac trung'),
}


def classify(message):
    text = normalize(str(message))
    return next((key for key, patterns in PATTERNS.items() if any(p in text for p in patterns)), None)


def read_failure(path, state):
    code = classify(state.get('message', ''))
    if code:
        return {'failure_code': code, 'failure_source': 'state.json'}
    # Read a bounded tail locally; never return raw logs, paths or personal data.
    for name in ('matlab.log', 'controller.log'):
        try:
            with (path/'logs'/name).open('rb') as handle:
                handle.seek(0, 2)
                handle.seek(max(0, handle.tell()-16384))
                code = classify(handle.read(16384).decode('utf-8', errors='replace'))
            if code:
                return {'failure_code': code, 'failure_source': name}
        except OSError:
            pass
    return {}


def failure_answer(context):
    detail = DIAGNOSTICS.get(context.get('failure_code'))
    if detail:
        return f'Dấu hiệu nhận diện từ {context.get("failure_source", "thông báo lỗi")}: **{detail[0]}**. {detail[1]}'
    return ('Chưa nhận diện được nguyên nhân cụ thể. Mở **Xếp lịch → Nhật ký xử lý**, '
            'lấy dòng báo lỗi và vài dòng ngay trước đó (ẩn tên, mã cá nhân, đường dẫn riêng) rồi gửi vào chat. '
            'Thông báo “Tác vụ gặp lỗi” chưa đủ để chọn cách sửa. Nhật ký đang báo lỗi gì?')
