"""Create synthetic web inputs paired with the actual screenshot calendars."""
from pathlib import Path
from datetime import date, timedelta
import hashlib
import json
import shutil
import sys

import cv2
import numpy as np

from services import data

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'lecturer_schedule_OCR_v04'))
from ocr_reader import DATE_RE, ocr, calendar_view, find_header


def main():
    source = ROOT / 'lecturer_schedule_OCR_v04' / 'screenshots'
    target = ROOT / 'test_input_tu_anh'
    paths = sorted(source.glob('*.png'))
    if not paths:
        raise ValueError('No source screenshots found')
    target.mkdir(exist_ok=True)
    (target / 'screenshots').mkdir(exist_ok=True)
    manifests = []
    for path in paths:
        raw = path.read_bytes()
        img = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
        text = ocr(img[:int(img.shape[0] * .65)], 11)
        dates = set()
        for d, m, y in DATE_RE.findall(text):
            try:
                dates.add(date(int(y), int(m), int(d)))
            except ValueError:
                continue
        dates = sorted(dates)
        weeks = {d - timedelta(days=d.weekday()) for d in dates}
        if len(dates) < 4 or len(weeks) != 1:
            _, dates, _ = find_header(calendar_view(img))
            weeks = {d - timedelta(days=d.weekday()) for d in dates}
        if len(dates) < 4 or len(weeks) != 1:
            raise ValueError(f'Cannot verify calendar week: {path.name}: {dates}')
        manifests.append(dict(image=path.name, lecturer_id=path.stem,
                              week_monday=next(iter(weeks)).isoformat(),
                              dates_read=[d.isoformat() for d in dates],
                              sha256=hashlib.sha256(raw).hexdigest()))
        shutil.copy2(path, target / 'screenshots' / path.name)
        print(f'Verified {path.name}: {next(iter(weeks))}', flush=True)
    weeks = {m['week_monday'] for m in manifests}
    if len(weeks) != 1:
        raise ValueError('This fixture expects all images to show one week')
    monday = date.fromisoformat(next(iter(weeks)))
    dates = [(monday + timedelta(days=i)).isoformat() for i in range(7)]
    # Names and degrees are deliberately synthetic: images do not establish degrees.
    lecturers = [[p.stem, f'Giảng viên TEST {p.stem}', 'TS' if i % 2 == 0 else 'ThS']
                 for i, p in enumerate(paths)]
    data.workbook(target / '01_hoc_vi.xlsx', 'Giảng viên',
                  [['Mã GV', 'Họ tên', 'Học vị']] + lecturers)
    students = []
    # Ten groups of six; one reviewer and a different supervisor in each group.
    for group in range(len(lecturers) // 2):
        reviewer = lecturers[2 * group][1]
        supervisor = lecturers[2 * group + 1][1]
        for _ in range(6):
            n = len(students) + 1
            students.append([f'TEST{n:03}', f'Sinh viên thử nghiệm {n:03}', supervisor, reviewer])
    data.workbook(target / '02_sinh_vien.xlsx', 'HTTT',
                  [['Mã SV', 'Họ tên', 'GVHD', 'Phản biện']] + students)
    core = data.load_core(target / '01_hoc_vi.xlsx', None, target / '02_sinh_vien.xlsx')
    assert {x['code'] for x in core['lecturers']} == {p.stem for p in paths}
    assert not core['external_supervisors']
    assert len(core['reviewers']) == len(lecturers) // 2
    frame = data.empty_availability(core, dates)
    assert (frame.iloc[:, 2:] == 'UNKNOWN').all().all()
    (target / 'ngay_to_chuc.txt').write_text(', '.join(dates) + '\n', encoding='utf-8')
    report = dict(source=str(source), dates=dates, lecturers=len(lecturers), students=len(students),
                  councils=len(core['reviewers']), synthetic_fields=['lecturer_name', 'degree', 'students', 'assignments'],
                  validation='Passed web services.data.load_core; image IDs match; calendar dates read from each source image',
                  images=manifests)
    (target / 'manifest.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    instructions = f'''# Bộ input test web từ ảnh lịch

{len(lecturers)} giảng viên, {len(students)} sinh viên giả lập, {len(core['reviewers'])} hội đồng (6 SV/hội đồng).
Ảnh gốc được sao chép nguyên vẹn từ `lecturer_schedule_OCR_v04/screenshots`.
Mã GV lấy từ tên ảnh. Tên GV, học vị TS/ThS, sinh viên và phân công đều là dữ liệu giả lập phục vụ test, không phải hồ sơ thật.
Ngày được đọc lại từ từng ảnh; dấu SHA-256 và kết quả kiểm tra nằm trong `manifest.json`.

## Chạy thử

1. Trên web, tạo đợt mới, đặt tên `TEST ảnh lịch 28-09-2026`.
2. Trong khung lịch **Ngày tổ chức**, chọn từng ngày tương ứng: `{', '.join(dates)}`. Chuyển tháng/năm nếu cần; các ngày đã chọn được giữ lại. Đối chiếu với `ngay_to_chuc.txt`.
3. Danh sách học vị: chọn `01_hoc_vi.xlsx`.
4. Danh sách sinh viên – GVHD – phản biện: chọn `02_sinh_vien.xlsx`. Sheet để trống hoặc nhập `HTTT`.
5. Bỏ trống Excel lịch trống và ma trận phản biện. Nhấn **Tạo đợt và kiểm tra dữ liệu**.
6. Trong tab **Kiểm tra dữ liệu**, tải toàn bộ {len(paths)} PNG trong thư mục `screenshots` của bộ này, rồi nhấn **Nhận diện ảnh**.
7. Đối chiếu lịch với ảnh. OCR chỉ gợi ý BUSY; ô UNKNOWN cần kiểm tra trước khi xác nhận FREE. Dùng chức năng xác nhận lịch trống cho tuần đã nhận diện sau khi đối soát.
8. Nhấn **Lưu lịch đã đối soát**. Khi không còn UNKNOWN, sang tab **Xếp lịch**, xác nhận đối soát rồi **Bắt đầu xếp lịch**.

Không dùng nút **Nạp bộ dữ liệu thử**: nút đó vẫn nạp các Excel cũ.
Không tải ZIP trực tiếp lên web; giải nén và chọn từng loại file như trên.
Không có Excel lịch điền sẵn để luồng thử thực sự lấy lịch từ ảnh.
Bộ này đã qua kiểm tra cấu trúc đầu vào của web; chưa chạy bộ giải MATLAB và không đảm bảo có nghiệm cho mọi kết quả đối soát.

## Tạo lại

Từ thư mục `lecturer_schedule_OCR_v04`, chạy `python web/generate_screenshot_test_data.py`.
Lệnh sẽ tạo lại các file trong `test_input_tu_anh` và ZIP bên cạnh.
'''
    (target / 'HUONG_DAN.md').write_text(instructions, encoding='utf-8')
    shutil.make_archive(str(target), 'zip', root_dir=target.parent, base_dir=target.name)
    print(json.dumps({k: report[k] for k in ('dates', 'lecturers', 'students', 'councils', 'validation')}, ensure_ascii=False), flush=True)


if __name__ == '__main__':
    main()
