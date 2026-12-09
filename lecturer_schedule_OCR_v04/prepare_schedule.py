"""Tạo a_pij từ events/coverage đã kiểm duyệt, ngày 0..d_max."""
from pathlib import Path
from datetime import date
import pandas as pd
ROOT=Path(__file__).resolve().parent
IN=ROOT/'input';OUT=ROOT/'output'

def minutes(v):
    try:
        h,m=map(int,str(v).strip().split(':'))
        if h==24 and m==0:return 1440
        if 0<=h<=23 and 0<=m<=59:return h*60+m
    except (ValueError,TypeError):pass
    return None

def build():
    OUT.mkdir(exist_ok=True)
    errors=[]
    def read(name,columns):
        d=pd.read_csv(IN/name,dtype=str,keep_default_na=False)
        missing=set(columns)-set(d.columns)
        if missing:raise ValueError(f'{name} thiếu cột: {missing}')
        return d
    try:
        lecturers=read('lecturers.csv',['lecturer_id'])
        mapping=read('day_mapping.csv',['date','day_index'])
        events=read('events.csv',['lecturer_id','date','start_time','end_time','confirmed'])
        cov=read('coverage.csv',['lecturer_id','date','coverage_confirmed'])
        ids=lecturers['lecturer_id'].str.strip().tolist()
        if not ids or len(ids)!=len(set(ids)) or '' in ids:errors.append('Danh sách mã giảng viên thiếu hoặc trùng')
        if mapping.empty:errors.append('day_mapping.csv chưa có ngày')
        if mapping['date'].duplicated().any():errors.append('Trùng ngày trong day_mapping.csv')
        if mapping['day_index'].duplicated().any():errors.append('Trùng day_index')
        try:
            dayidx=[int(x) for x in mapping['day_index']]
            if sorted(dayidx)!=list(range(len(dayidx))):errors.append('day_index phải liên tục 0..d_max')
            dates=[date.fromisoformat(x) for x in mapping['date']]
            if dates!=sorted(dates):errors.append('Ngày thực tế phải tăng theo day_index')
        except Exception:errors.append('Ngày hoặc day_index không hợp lệ')
        if len(cov) and cov.duplicated(['lecturer_id','date']).any():errors.append('Trùng coverage giảng viên/ngày')
        if len(events) and not (events['confirmed']=='1').all():errors.append('Còn sự kiện chưa xác nhận')
        if len(events) and not events['lecturer_id'].isin(ids).all():errors.append('Có sự kiện thuộc giảng viên ngoài danh sách')
        if len(cov) and not cov['lecturer_id'].isin(ids).all():errors.append('Có coverage thuộc giảng viên ngoài danh sách')
        coverage={(r.lecturer_id,r.date):r.coverage_confirmed for r in cov.itertuples(index=False)}
        ev={}
        for r in events.itertuples(index=False):
            a,b=minutes(r.start_time),minutes(r.end_time)
            if a is None or b is None or b<=a:
                errors.append(f'Giờ không hợp lệ: {r.lecturer_id} {r.date} {r.start_time}-{r.end_time}');continue
            ev.setdefault((r.lecturer_id,r.date),[]).append((a,b))
        for k in ev:
            if coverage.get(k)!='1':errors.append(f'Sự kiện chưa có coverage xác nhận: {k}')
        if errors:raise ValueError('\n'.join(errors))
        rows=[]
        for lecturer in ids:
            for r in mapping.itertuples(index=False):
                for session,low,high in [(1,0,730),(2,730,1440)]:
                    complete=coverage.get((lecturer,r.date))=='1'
                    busy=any(a<high and b>low for a,b in ev.get((lecturer,r.date),[]))
                    status='BUSY' if busy else ('FREE' if complete else 'UNKNOWN')
                    rows.append({'lecturer_id':lecturer,'date':r.date,'day_index':int(r.day_index),
                                 'session_id':session,'status':status,'a_pij':0 if busy else (1 if complete else '')})
        review=pd.DataFrame(rows)
        review.to_csv(OUT/'review_schedule.csv',index=False,encoding='utf-8-sig')
        if (review.status=='UNKNOWN').any():
            raise ValueError(f'Còn {(review.status=="UNKNOWN").sum()} ô UNKNOWN; không xuất a_pij')
        cols=[(d,s) for d in range(len(mapping)) for s in (1,2)]
        mat=review.pivot(index='lecturer_id',columns=['day_index','session_id'],values='a_pij').reindex(index=ids,columns=pd.MultiIndex.from_tuples(cols))
        if mat.isna().any().any():raise ValueError('Ma trận còn thiếu giá trị')
        mat.columns=[f'day{d}_session{s}' for d,s in cols]
        mat.to_csv(OUT/'a_pij.csv',index=False,encoding='utf-8-sig')
        (OUT/'validation_report.txt').write_text(f'PASS: P={len(ids)}, |D|={len(mapping)}, J=2, entries={mat.size}\nBUSY={(review.status=="BUSY").sum()} FREE={(review.status=="FREE").sum()}\n',encoding='utf-8')
        print('PASS: đã xuất a_pij.csv')
    except Exception as e:
        (OUT/'a_pij.csv').unlink(missing_ok=True)
        (OUT/'validation_report.txt').write_text('BLOCKED: '+str(e),encoding='utf-8')
        print('BLOCKED:',e)
