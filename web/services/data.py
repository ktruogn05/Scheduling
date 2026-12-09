"""Validate user workbooks and produce the exact schema consumed by MATLAB."""
from __future__ import annotations

from collections import Counter
from datetime import date
from io import BytesIO
from pathlib import Path
import re
import unicodedata

import openpyxl
import pandas as pd


def text(value):
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def name_key(value):
    return re.sub(r"\s+", "", text(value))


def degree_value(value, location):
    """Normalize an explicit qualification to the model's ThS/TS+ flag."""
    token = unicodedata.normalize('NFD', text(value).casefold())
    token = ''.join(c for c in token if unicodedata.category(c) != 'Mn')
    token = re.sub(r'[\s.\-]+', '', token)
    if token in ('0', 'ths', 'thacsi', 'msc', 'master'):
        return 0
    if token in ('1', 'ts', 'tiensi', 'pgsts', 'gsts', 'phd', 'tskh', 'tiensikhoahoc'):
        return 1
    raise ValueError(f'{location}: học vị {value!r} chưa xác định. Nhập ThS/Thạc sĩ, TS/Tiến sĩ, PGS.TS, GS.TS hoặc 0/1; không để trống.')


def rows(source, sheet=None):
    book = openpyxl.load_workbook(BytesIO(source) if isinstance(source, bytes) else source,
                                  data_only=False, read_only=True)
    try:
        if sheet and sheet not in book.sheetnames:
            raise ValueError(f"Không tìm thấy sheet {sheet}.")
        ws = book[sheet] if sheet else book.worksheets[0]
        if (ws.max_row is not None and ws.max_row > 20000) or (ws.max_column is not None and ws.max_column > 500):
            raise ValueError("Workbook quá lớn (tối đa 20.000 dòng, 500 cột).")
        # Some XLSX exporters omit worksheet dimensions. Count the streamed
        # rows/columns as well so missing metadata does not bypass the limits.
        data = []
        for row in ws.values:
            if len(data) >= 20000 or len(row) > 500:
                raise ValueError("Workbook quá lớn (tối đa 20.000 dòng, 500 cột).")
            data.append(row)
        while data and all(text(v) == "" for v in data[-1]):
            data.pop()
        width = max((i + 1 for row in data for i, v in enumerate(row) if text(v)), default=0)
        data = [list(row[:width]) + [None] * max(0, width-len(row)) for row in data]
        if any(isinstance(v, str) and v.startswith("=") for row in data for v in row):
            raise ValueError("Đầu vào phải là giá trị, không chứa công thức Excel.")
        return data
    finally:
        book.close()


def binary(value, location, allow_unknown=False):
    token = text(value).upper()
    if token in ("1", "X", "FREE"):
        return 1
    if token in ("0", "BUSY"):
        return 0
    if allow_unknown and token in ("", "UNKNOWN"):
        return None
    raise ValueError(f"{location}: cần 0/1, hiện là {value!r}.")


def unique(values, label):
    if any(not x for x in values):
        raise ValueError(f"{label}: có mã/tên trống.")
    dup = [x for x, n in Counter(values).items() if n > 1]
    if dup:
        raise ValueError(f"{label}: trùng {', '.join(dup[:8])}.")


def header_key(value):
    value = re.sub(r'\([^)]*\)', '', text(value))
    value = unicodedata.normalize('NFD', value.casefold().replace('đ', 'd'))
    return ''.join(c for c in value if c.isalnum() and unicodedata.category(c) != 'Mn')


HEADERS = {
    'lecturers': {
        'code': ['Mã nhân sự','Mã NS','Mã giảng viên','Mã GV','Mã cán bộ','Mã CB','Mã','Code','Lecturer ID'],
        'name': ['Họ tên','Họ và tên','Họ tên giảng viên','Họ và tên giảng viên','Tên giảng viên','Name','Full name'],
        'degree': ['Học vị','Trình độ','Trình độ học vấn','Trình độ chuyên môn','Học hàm học vị','Học hàm, học vị','Degree'],
    },
    'students': {
        'code': ['Mã sinh viên','Mã SV','MSSV','Mã học viên','Mã HV','Mã','Code','Student ID'],
        'name': ['Họ tên','Họ và tên','Họ tên sinh viên','Họ và tên sinh viên','Tên sinh viên','Name','Full name'],
        'supervisor': ['GVHD','GV hướng dẫn','Giảng viên hướng dẫn','Người hướng dẫn','Họ tên GVHD','Họ tên giảng viên hướng dẫn','Supervisor'],
        'reviewer': ['GVPB','GV phản biện','Giảng viên phản biện','Người phản biện','Phản biện','Họ tên phản biện','Họ tên giảng viên phản biện','Reviewer'],
    },
}


def named_table(source, kind, sheet=None):
    """Locate one unambiguous table by semantic headers, never by column position."""
    aliases = {field:{header_key(v) for v in values} for field,values in HEADERS[kind].items()}
    book = openpyxl.load_workbook(BytesIO(source) if isinstance(source,bytes) else source,read_only=True)
    try:
        sheets = [sheet] if sheet else book.sheetnames
    finally:
        book.close()
    candidates, best = [], (0, '')
    for sheet_name in sheets:
        content = rows(source,sheet_name)
        for index,row in enumerate(content[:30]):
            matches = {field:[j for j,v in enumerate(row) if header_key(v) in names] for field,names in aliases.items()}
            score = sum(bool(cols) for cols in matches.values())
            missing = [HEADERS[kind][f][0] for f,cols in matches.items() if not cols]
            duplicate = [HEADERS[kind][f][0] for f,cols in matches.items() if len(cols)>1]
            detail = f'Sheet {sheet_name!r}, dòng {index+1}: '
            if missing: detail += 'thiếu cột '+', '.join(missing)+'. '
            if duplicate: detail += 'có nhiều cột cùng nghĩa '+', '.join(duplicate)+'. '
            if score > best[0]: best = (score,detail)
            if not missing:
                candidates.append((sheet_name,index,row,matches,content,duplicate))
    label = 'Học vị' if kind=='lecturers' else 'Sinh viên'
    if not candidates:
        raise ValueError(f'{label}: không nhận diện đủ tiêu đề trong 30 dòng đầu. '+(best[1] or 'Cần các cột: '+', '.join(v[0] for v in HEADERS[kind].values())))
    if len(candidates)>1:
        raise ValueError(f'{label}: tìm thấy nhiều bảng phù hợp: '+', '.join(f'{c[0]} dòng {c[1]+1}' for c in candidates)+'. Chọn rõ sheet hoặc giữ một bảng trong sheet.')
    sheet_name,index,header,matches,content,duplicate = candidates[0]
    if duplicate:
        raise ValueError(f'{label}, sheet {sheet_name!r}, dòng {index+1}: nhiều cột cùng nghĩa '+', '.join(duplicate)+'. Cần phân biệt rõ tiêu đề.')
    columns = {field:cols[0] for field,cols in matches.items()}
    records = [(i+1,{field:row[j] for field,j in columns.items()}) for i,row in enumerate(content)
               if i>index and any(text(row[j]) for j in columns.values())]
    mapping = dict(sheet=sheet_name,header_row=index+1,columns={field:f'{openpyxl.utils.get_column_letter(j+1)}: {text(header[j])}' for field,j in columns.items()})
    return records,mapping


def load_core(degree, reviewer, student, student_sheet=None):
    d, degree_mapping = named_table(degree,'lecturers')
    s, student_mapping = named_table(student,'students',student_sheet)
    r = rows(reviewer) if reviewer is not None else None
    if r is not None and (not r or len(r[0]) < 3):
        raise ValueError('Ma trận phản biện cần hai cột thông tin và ít nhất một cột hội đồng.')
    lecturers = []
    for i, row in d:
        lecturers.append(dict(code=text(row['code']), name=text(row['name']), degree=degree_value(row['degree'],f'Học vị, sheet {degree_mapping["sheet"]}, dòng {i}')))
    unique([x['code'] for x in lecturers], "Mã giảng viên")
    unique([name_key(x['name']) for x in lecturers], "Tên giảng viên sau chuẩn hóa")
    if not lecturers:
        raise ValueError("Danh sách giảng viên rỗng.")
    by_code = {x['code']: x for x in lecturers}
    by_name = {name_key(x['name']): x['code'] for x in lecturers}
    students, external = [], set()
    for i, row in s:
        supervisor, rev = text(row['supervisor']), text(row['reviewer'])
        if not supervisor:
            raise ValueError(f"Sinh viên dòng {i}: thiếu GVHD.")
        rc = by_name.get(name_key(rev))
        if not rc:
            raise ValueError(f"Sinh viên dòng {i}: không tìm được phản biện {rev!r}.")
        gc = by_name.get(name_key(supervisor))
        if not gc:
            external.add(supervisor)
        if gc == rc:
            raise ValueError(f"Sinh viên dòng {i}: GVHD trùng phản biện, không có hội đồng hợp lệ.")
        students.append(dict(code=text(row['code']), name=text(row['name']), supervisor=supervisor,
                             supervisor_code=gc, reviewer_code=rc))
    unique([x['code'] for x in students], "Mã sinh viên")
    if any(not x['name'] for x in students):
        raise ValueError("Có sinh viên thiếu họ tên.")
    counts = Counter(x['reviewer_code'] for x in students)
    if not students:
        raise ValueError('Danh sách sinh viên rỗng.')
    if reviewer is not None:
        n_k = len(r[0]) - 2
        unique([text(x) for x in r[0][2:]], "Tiêu đề hội đồng")
        matrix, seen = {}, set()
        for i, row in enumerate(r[1:], 2):
            if not any(text(x) for x in row):
                continue
            code = text(row[0])
            if code not in by_code or code in seen:
                raise ValueError(f"Phản biện!A{i}: mã không hợp lệ hoặc trùng: {code}.")
            seen.add(code)
            matrix[code] = [binary(v, f"Phản biện dòng {i}, HĐ {k+1}") for k, v in enumerate(row[2:])]
        reviewers = []
        for k in range(n_k):
            found = [code for code, values in matrix.items() if values[k] == 1]
            if len(found) != 1:
                raise ValueError(f"Hội đồng {k+1}: cần đúng một phản biện, hiện có {len(found)}.")
            reviewers.append(found[0])
        council_labels = [text(x) for x in r[0][2:]]
    else:
        reviewers = []
        for lecturer in lecturers:
            code = lecturer['code']
            count = counts[code]
            if not count:
                continue
            councils = (count + 5) // 6
            if count < 5*councils:
                raise ValueError(f"Phản biện {lecturer['name']} ({code}): {count} sinh viên không thể chia thành các hội đồng 5–6 sinh viên. Kiểm tra lại phân công phản biện trong danh sách sinh viên.")
            reviewers.extend([code]*councils)
        n_k = len(reviewers)
        council_labels = [f'HĐ {i+1}' for i in range(n_k)]
    if not 5*n_k <= len(students) <= 6*n_k:
        raise ValueError(f"{len(students)} SV không phù hợp {n_k} hội đồng (5–6 SV/HĐ).")
    counts = Counter(x['reviewer_code'] for x in students)
    for code in set(reviewers) | set(counts):
        n = reviewers.count(code)
        if not 5*n <= counts[code] <= 6*n:
            raise ValueError(f"Phản biện {code}: {counts[code]} SV, {n} hội đồng; cần 5–6 SV/HĐ.")
    return dict(lecturers=lecturers, students=students, reviewers=reviewers,
                external_supervisors=sorted(external), council_labels=council_labels,
                reviewer_source='automatic' if reviewer is None else 'uploaded',
                input_columns={'Học vị':degree_mapping,'Sinh viên':student_mapping})


def parse_dates(raw):
    values = [date.fromisoformat(x.strip()) for x in re.split(r"[,\s]+", raw.strip()) if x.strip()]
    if not values or values != sorted(set(values)) or len(values) > 60:
        raise ValueError("Ngày phải tăng dần, không trùng, từ 1 đến 60 ngày (YYYY-MM-DD).")
    return [x.isoformat() for x in values]


def empty_availability(core, dates):
    return pd.DataFrame([{'Mã GV': x['code'], 'Giảng viên': x['name'],
                          **{f'{d} {s}': 'UNKNOWN' for d in dates for s in ('Sáng', 'Chiều')}}
                         for x in core['lecturers']])


def load_availability(source, core, dates, sheet="lịch trống"):
    data = rows(source, sheet)
    if len(data) < 3:
        raise ValueError(f"Sheet {sheet!r} có {len(data)} dòng có nội dung. Cần hai dòng tiêu đề và ít nhất một dòng giảng viên.")
    header = data[1]
    code_columns = [j for j,v in enumerate(header) if header_key(v) in {header_key(x) for x in HEADERS['lecturers']['code']}]
    if len(code_columns) != 1:
        raise ValueError('Lịch cần đúng một cột mã giảng viên/mã nhân sự ở dòng tiêu đề thứ hai.')
    code_column = code_columns[0]
    sessions = []
    for j,value in enumerate(header):
        match = re.fullmatch(r'(sang|chieu|am|pm)(\d.*)?',header_key(value))
        if match:
            sessions.append((j,'Sáng' if match[1] in ('sang','am') else 'Chiều',match[2] or ''))
    if sessions and all(re.fullmatch(r'\d{1,2}',s[2]) for s in sessions):
        selected_dates = [date.fromisoformat(d) for d in dates]
        months = {(d.year,d.month) for d in selected_dates}
        if len(months) != 1:
            raise ValueError('Lịch chỉ ghi số ngày: các ngày được chọn phải thuộc cùng tháng và năm.')
        month_labels = [re.fullmatch(r'thang(\d{1,2})',header_key(v)) for v in data[0]]
        file_months = {int(m[1]) for m in month_labels if m}
        if file_months and file_months != {selected_dates[0].month}:
            raise ValueError('Tháng trong Excel lịch không khớp tháng của các ngày đã chọn.')
        by_day = {}
        for col,session,day in sessions:
            key = (int(day),session)
            if key in by_day:
                raise ValueError(f'Lịch có cột trùng: {session} {day}.')
            by_day[key] = (col,session,day)
        missing = [f'{session} {d.day}' for d in selected_dates for session in ('Sáng','Chiều') if (d.day,session) not in by_day]
        if missing:
            raise ValueError('Lịch cần đủ sáng/chiều cùng ngày đã chọn. Thiếu: '+', '.join(missing))
        sessions = [by_day[(d.day,session)] for d in selected_dates for session in ('Sáng','Chiều')]
    if len(sessions) != 2*len(dates):
        raise ValueError(f'Lịch có {len(sessions)} cột sáng/chiều nhận diện được, nhưng {len(dates)} ngày đã chọn cần {2*len(dates)} cột. '
                         'Các cột phụ đã được bỏ qua. Kiểm tra số ngày và tiêu đề sáng/chiều; không tự bỏ cột lịch của ngày khác.')
    for morning,afternoon in zip(sessions[::2],sessions[1::2]):
        if morning[1] != 'Sáng' or afternoon[1] != 'Chiều' or morning[2] != afternoon[2]:
            raise ValueError('Các cột lịch cần thành từng cặp sáng/chiều cùng ngày, theo thứ tự ngày đã chọn.')
    relevant = [code_column]+[j for j,_,_ in sessions]
    body = [r for r in data[2:] if any(text(r[j]) for j in relevant)]
    codes = [text(r[code_column]) for r in body]
    unique(codes, "Mã giảng viên trong lịch")
    expected = {x['code'] for x in core['lecturers']}
    if set(codes) != expected:
        raise ValueError(f"Mã GV trong lịch không khớp. Thiếu: {sorted(expected-set(codes))}; thừa: {sorted(set(codes)-expected)}")
    mapping = {text(row[code_column]): row for row in body}
    frame = empty_availability(core, dates)
    for i, code in enumerate(frame['Mã GV']):
        for (j,_,_), column in zip(sessions,frame.columns[2:]):
            raw = mapping[code][j]
            value = 0 if text(raw)=='' else binary(raw, f"Lịch {code}, {column}", allow_unknown=True)
            frame.at[i, column] = {0: 'BUSY', 1: 'FREE', None: 'UNKNOWN'}[value]
    return frame


def workbook(path, sheet, data):
    book = openpyxl.Workbook()
    ws = book.active
    ws.title = sheet
    for row in data:
        ws.append(row)
    # User strings are always literal text, never spreadsheet formulas.
    for row in ws:
        for cell in row:
            if isinstance(cell.value, str):
                cell.data_type = 's'
    ws.freeze_panes = 'C3' if sheet == 'lịch trống' else 'A2'
    book.save(path)


def prepare(run_dir, core, dates, frame, external_confirmed, max_time, day_penalty):
    if set(core['external_supervisors']) != set(external_confirmed):
        raise ValueError("Cần xác minh từng GVHD không khớp danh sách; sửa tên sai trước khi tiếp tục.")
    expected = empty_availability(core, dates)
    if list(frame.columns) != list(expected.columns) or frame['Mã GV'].tolist() != expected['Mã GV'].tolist():
        raise ValueError("Ma trận lịch không khớp bộ dữ liệu hiện tại.")
    values = [[binary(v, f"Lịch {row.iloc[0]}, {col}") for col, v in row.iloc[2:].items()]
              for _, row in frame.iterrows()]
    if not 1 <= float(max_time) <= 14400 or not 1 < float(day_penalty) <= 10000:
        raise ValueError("Thời gian giải phải 1–14400 giây; hệ số phạt phải >1 và ≤10000.")
    n_p, n_k, n_s, n_d = len(core['lecturers']), len(core['reviewers']), len(core['students']), len(dates)
    n_vars = 2*n_d*n_k*(1+2*n_p)+n_s*n_k
    if n_vars > 500000:
        raise ValueError(f"Bài toán {n_vars:,} biến vượt giới hạn 500.000 biến của bản nội bộ.")
    target = Path(run_dir)/'input'
    target.mkdir(parents=True, exist_ok=True)
    by_code = {x['code']: x for x in core['lecturers']}
    workbook(target/'degrees.xlsx', 'Giảng viên', [['Mã GV','Họ tên','Học vị']]+
             [[x['code'],x['name'],x['degree']] for x in core['lecturers']])
    workbook(target/'reviewers.xlsx', 'Phản biện', [['Mã GV','Họ tên']+core['council_labels']]+
             [[x['code'],x['name']]+[int(c == x['code']) for c in core['reviewers']] for x in core['lecturers']])
    workbook(target/'students.xlsx', 'HTTT', [['STT','Mã SV','Họ tên','GVHD','Phản biện']]+
             [[i,x['code'],x['name'],by_code[x['supervisor_code']]['name'] if x['supervisor_code'] else x['supervisor'],
               by_code[x['reviewer_code']]['name']] for i,x in enumerate(core['students'],1)])
    workbook(target/'availability.xlsx', 'lịch trống',
             [['Ngày','']+[d for d in dates for _ in (1,2)], ['Mã GV','Họ tên']+['Sáng','Chiều']*len(dates)]+
             [[x['code'],x['name']]+v for x,v in zip(core['lecturers'],values)])
    origin = date.fromisoformat(dates[0])
    return dict(schedule_file=str((target/'availability.xlsx').resolve()),
                degree_file=str((target/'degrees.xlsx').resolve()),
                reviewer_file=str((target/'reviewers.xlsx').resolve()),
                student_file=str((target/'students.xlsx').resolve()),
                output_file=str((Path(run_dir)/'output'/'KetQua_LienKet.xlsx').resolve()),
                days_arr=[(date.fromisoformat(d)-origin).days+1 for d in dates], n_days=len(dates),
                max_time=float(max_time), day_penalty=float(day_penalty), strict_availability=True)
