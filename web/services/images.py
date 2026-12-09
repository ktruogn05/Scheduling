"""OCR adapter: preserve UNKNOWN whenever full-session coverage is unproven."""
from pathlib import Path
import sys
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, timedelta

from .data import empty_availability

OCR_ROOT = Path(__file__).resolve().parents[2]/'lecturer_schedule_OCR_v04'


def scan(paths, core, dates, progress=None, cache_dir=None, max_workers=3):
    if str(OCR_ROOT) not in sys.path:
        sys.path.insert(0, str(OCR_ROOT))
    from session_geometry_reader import scan_image
    frame = empty_availability(core, dates)
    events, manifests, errors = [], [], []
    ids = set(frame['Mã GV'])
    paths = list(paths)
    cache_root = Path(cache_dir) if cache_dir is not None else None
    if cache_root is not None:
        cache_root.mkdir(parents=True, exist_ok=True)
    # Invalidate cached OCR whenever the reader changes. Selection of dates and
    # lecturers is deliberately validated again below on every call.
    version = hashlib.sha256(b''.join((OCR_ROOT/name).read_bytes() for name in
        ('session_geometry_reader.py', 'geometry_reader.py', 'ocr_reader.py'))).digest() if cache_root else b''
    def read_one(path):
        cached = None
        cache_file = None
        if cache_root is not None:
            key = hashlib.sha256(version + Path(path).name.encode('utf-8') + Path(path).read_bytes()).hexdigest()
            cache_file = cache_root / (key+'.json')
            try:
                cached = json.loads(cache_file.read_text(encoding='utf-8'))
                if not isinstance(cached['meta'], dict) or not isinstance(cached['events'], list):
                    cached = None
            except (OSError, ValueError, KeyError, TypeError):
                cached = None
        if cached is None:
            meta, found = scan_image(Path(path))
            if cache_file is not None:
                cache_file.write_text(json.dumps(dict(meta=meta, events=found), ensure_ascii=False), encoding='utf-8')
        else:
            meta, found = cached['meta'], cached['events']
        return meta, found

    results = {}
    if progress:
        progress(0, len(paths), "Đang xử lý ảnh")
    with ThreadPoolExecutor(max_workers=max(1, min(3, int(max_workers)))) as pool:
        futures = {pool.submit(read_one, path): i for i, path in enumerate(paths)}
        for future in as_completed(futures):
            i = futures[future]
            try:
                results[i] = future.result()
            except Exception as exc:
                results[i] = exc
            if progress:
                progress(len(results), len(paths), Path(paths[i]).name)
    # Merge in upload order on the main thread; workers never touch the frame/UI.
    for i, path in enumerate(paths):
        try:
            result = results[i]
            if isinstance(result, Exception):
                raise result
            meta, found = result
            if meta['lecturer_id'] not in ids:
                raise ValueError(f"Mã GV {meta['lecturer_id']!r} không thuộc danh sách học vị.")
            if not meta['week_monday']:
                raise ValueError("Không xác định được tuần; cần ảnh rõ hàng ngày tháng.")
            monday = date.fromisoformat(meta['week_monday'])
            if not any(monday <= date.fromisoformat(d) < monday+timedelta(days=7) for d in dates):
                raise ValueError("Tuần trong ảnh không giao với các ngày đã chọn.")
            busy_columns = set()
            for event in found:
                if not event['date']:
                    raise ValueError("Có sự kiện chưa xác định được ngày.")
                if event['date'] not in dates:
                    continue
                for session, field in [('Sáng', 'morning_busy'), ('Chiều', 'afternoon_busy')]:
                    flag = str(event.get(field, ''))
                    if flag not in ('0', '1', ''):
                        raise ValueError('Trạng thái buổi của sự kiện không hợp lệ.')
                    if flag == '1':
                        busy_columns.add(f"{event['date']} {session}")
            index = frame.index[frame['Mã GV'] == meta['lecturer_id']][0]
            for col in busy_columns:
                frame.at[index, col] = 'BUSY'
            manifests.append(meta)
            events.extend(found)
        except Exception as exc:
            errors.append(f"{Path(path).name}: {exc}")
    # The legacy OCR has no calibrated confidence/coverage output. Never infer FREE.
    return frame, manifests, events, errors


def confirm_free_for_scanned_weeks(frame, manifests, dates):
    """Fill unknown sessions only for lecturer-weeks represented by valid OCR images."""
    covered = {(item['lecturer_id'], item['week_monday']) for item in manifests
               if item.get('lecturer_id') and item.get('week_monday')}
    updated = frame.copy()
    count = 0
    for day in dates:
        parsed = date.fromisoformat(day)
        monday = (parsed-timedelta(days=parsed.weekday())).isoformat()
        for session in ('Sáng', 'Chiều'):
            col = f'{day} {session}'
            if col not in updated.columns:
                continue
            mask = updated['Mã GV'].map(lambda lecturer: (lecturer, monday) in covered) & (updated[col] == 'UNKNOWN')
            count += int(mask.sum())
            updated.loc[mask, col] = 'FREE'
    return updated, count
