"""Independent business-rule verification of exported MATLAB assignments."""
import pandas as pd


def verify_result(file, core, config, frame):
    councils = pd.read_excel(file,sheet_name='LichHoiDong')
    students = pd.read_excel(file,sheet_name='PhanCongSV',dtype={'Mã SV':str})
    by_name = {x['name']:x for x in core['lecturers']}
    source_students = {x['code']:x for x in core['students']}
    n_k = len(core['reviewers'])
    if len(councils)!=n_k or set(councils['Hội đồng'])!=set(range(1,n_k+1)):
        raise ValueError('Kết quả thiếu/trùng hội đồng.')
    if len(students)!=len(source_students) or set(students['Mã SV'])!=set(source_students) or students['Mã SV'].duplicated().any():
        raise ValueError('Kết quả thiếu/trùng sinh viên.')
    if not set(students['Hội đồng']).issubset(set(range(1,n_k+1))):
        raise ValueError('Sinh viên được gán vào hội đồng không tồn tại.')
    times = set()
    councils_by_id = {}
    for row in councils.to_dict('records'):
        k = int(row['Hội đồng'])
        day = config['days_arr'].index(row['Ngày'])
        session = ['Sáng','Chiều'].index(row['Buổi'])
        members = [by_name[row[role]] for role in ['Chủ tịch','Phản biện','Thư ký']]
        if len({x['code'] for x in members})!=3 or members[0]['degree']!=1:
            raise ValueError('Vai trò/học vị không hợp lệ.')
        if members[1]['code']!=core['reviewers'][k-1]:
            raise ValueError('Phản biện hội đồng không khớp.')
        for member in members:
            key = (member['code'],day,session)
            if key in times:
                raise ValueError('Giảng viên bị xếp trùng buổi.')
            times.add(key)
            availability = frame.loc[frame['Mã GV']==member['code']].iloc[0,2+2*day+session]
            if availability != 'FREE':
                raise ValueError('Giảng viên bị xếp vào buổi không rảnh.')
        assigned = students[students['Hội đồng']==k]
        if not 5<=len(assigned)<=6 or row['Số SV']!=len(assigned):
            raise ValueError('Số sinh viên hội đồng không hợp lệ.')
        for assignment in assigned.to_dict('records'):
            source = source_students[assignment['Mã SV']]
            if source['reviewer_code']!=members[1]['code'] or source['supervisor_code'] in {x['code'] for x in members}:
                raise ValueError('Vi phạm phản biện sinh viên hoặc xung đột GVHD.')
            if assignment['Ngày']!=row['Ngày'] or assignment['Buổi']!=row['Buổi']:
                raise ValueError('Ngày/buổi sinh viên không khớp hội đồng.')
        councils_by_id[k] = row
    return dict(councils=len(councils),students=len(students),checks='passed')
