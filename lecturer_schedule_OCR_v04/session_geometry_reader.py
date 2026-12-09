"""Read busy sessions from event positions relative to the calendar's noon axis."""
from datetime import timedelta
from pathlib import Path

import cv2
import numpy as np

from ocr_reader import calendar_view, find_header, event_regions, CODE_STRICT
from geometry_reader import axis_ticks, axis_fit


def noon_line(ticks, height):
    fit = axis_fit(ticks)
    if fit is None:
        raise ValueError('Không xác định chắc được trục giờ và mốc 12h. Cần kiểm tra ảnh.')
    slope, intercept = fit
    inliers = [(minute, y) for minute, y in ticks
               if abs(y - (slope * minute + intercept)) < 5]
    if len(inliers) < 3 or max(t[0] for t in inliers) - min(t[0] for t in inliers) < 120:
        raise ValueError('Cần ít nhất ba mốc giờ nhất quán để phân chia sáng/chiều.')
    noon = slope * 720 + intercept
    # A shortened calendar may start at 14h or end before noon. Its calibrated
    # axis still establishes which side of noon its event headers belong to.
    return float(noon)


def position_flags(top, noon, tolerance=2):
    # A header at the boundary cannot reliably be assigned to just one session.
    if abs(top - noon) <= tolerance:
        return '1', '1'
    return ('1', '0') if top < noon else ('0', '1')


def scan_image(path):
    path = Path(path)
    img = cv2.imdecode(np.fromfile(str(path), dtype=np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError(f'Không đọc được ảnh {path.name}')
    img = calendar_view(img)
    height, width = img.shape[:2]
    code, dates, _ = find_header(img)
    codes = CODE_STRICT.findall(path.stem)
    if codes:
        code = 'PU' + codes[0]
    weeks = {d - timedelta(days=d.weekday()) for d in dates}
    if not code or len(weeks) != 1:
        raise ValueError('Không xác định chắc được mã giảng viên hoặc tuần trong ảnh.')
    monday = next(iter(weeks))
    noon = noon_line(axis_ticks(img), height)
    events = []
    for x, y, w, h in event_regions(img):
        column = ((x + w / 2) / width - .09) / (.90 / 7)
        if not 0 <= column < 7:
            raise ValueError('Có sự kiện nằm ngoài các cột ngày; cần kiểm tra vùng ảnh lịch.')
        morning, afternoon = position_flags(y, noon)
        events.append(dict(source_image=path.name, lecturer_id=code,
                           week_monday=monday.isoformat(),
                           date=(monday + timedelta(days=int(column))).isoformat(),
                           morning_busy=morning, afternoon_busy=afternoon))
    return dict(source_image=path.name, lecturer_id=code, week_monday=monday.isoformat(),
                detected_event_count=len(events), method='geometry_noon_v1',
                noon_y=noon, reviewed='0', full_day_coverage='0'), events
