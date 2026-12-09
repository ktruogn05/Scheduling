"""Vietnamese local council scheduler. Start with: streamlit run app.py"""
from datetime import datetime
import io
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo

import pandas as pd
import streamlit as st

sys.path.insert(0,str(Path(__file__).resolve().parent))
from services import data, images, jobs
import ui
import chat_ui
import date_picker

BASE = Path(__file__).resolve().parents[1]
DEFAULT_MAX_TIME = 3600
DEFAULT_DAY_PENALTY = 10.0
st.set_page_config(page_title='Lịch hội đồng',page_icon='📅',layout='wide')
ui.load_styles()
st.title('Lập lịch hội đồng')
st.markdown('<div class="intro">Chuẩn bị dữ liệu, đối soát lịch giảng viên và phân công hội đồng bảo vệ.</div>',unsafe_allow_html=True)

LABELS = dict(draft='Đang chuẩn bị',queued='Đang chờ',running='Đang xếp lịch',
              succeeded='Đã hoàn tất',failed='Có lỗi',cancelled='Đã hủy')
SOLVER = dict(optimal='Tối ưu trong dung sai solver',feasible_not_proven_optimal='Có lịch khả thi, chưa chứng minh tối ưu',
              no_feasible_solution='Chưa có lịch khả thi để xuất')


def stamp(value):
    return datetime.fromisoformat(value).astimezone(ZoneInfo('Asia/Ho_Chi_Minh')).strftime('%d/%m/%Y %H:%M')


def select_run(run):
    chat_ui.reset_error()
    st.session_state['run_id'] = run.name
    st.query_params['run'] = run.name


def draft(run):
    return jobs.read_json(run/'draft.json')


def read_frame(run):
    return pd.read_csv(run/'availability.csv',dtype=str,keep_default_na=False)


def persist_frame(run, frame):
    frame.to_csv(run/'availability.csv',index=False,encoding='utf-8-sig')


def create_draft(title, sources, dates, student_sheet, schedule_sheet):
    core = data.load_core(sources['degrees'],sources.get('reviewers'),sources['students'],student_sheet)
    frame = (data.load_availability(sources['availability'],core,dates,schedule_sheet)
             if sources.get('availability') else data.empty_availability(core,dates))
    run = jobs.create_run(title)
    for key, content in sources.items():
        if content:
            (run/'uploads'/f'{key}.xlsx').write_bytes(content)
    jobs.save_json(run/'draft.json',dict(core=core,dates=dates))
    persist_frame(run,frame)
    select_run(run)


with st.sidebar:
    st.subheader('Lịch hội đồng')
    st.caption('Không gian làm việc nội bộ')
    if st.button('＋ Tạo đợt mới',key='new_run',width='stretch'):
        chat_ui.reset_error()
        date_picker.reset()
        st.session_state.pop('run_id',None)
        st.query_params.clear()
        st.rerun()
    history = jobs.list_runs()
    st.markdown('<div class="sidebar-history-label">Gần đây</div>',unsafe_allow_html=True)
    if not history:
        st.caption('Chưa có lần chạy nào.')
    selected = st.query_params.get('run',st.session_state.get('run_id',''))
    if re.fullmatch(r'[a-f0-9]{32}',selected):
        st.markdown(f'''<style>
        .st-key-sidebar_history .st-key-history_{selected} button {{background:#eaeaea !important;color:#202328}}
        </style>''',unsafe_allow_html=True)
    with st.container(key='sidebar_history'):
        for folder, info in history[:30]:
            detail = f"{info['title']} · {LABELS[info['status']]} · {stamp(info['created_at'])}"
            if st.button(info['title'],key='history_'+folder.name,width='stretch',help=detail):
                select_run(folder); st.rerun()

run_id = st.query_params.get('run',st.session_state.get('run_id',''))
if run_id and not re.fullmatch(r'[a-f0-9]{32}',run_id):
    st.error('Mã lần chạy không hợp lệ.'); st.stop()
run = jobs.RUNS/run_id if run_id else None
if run and not (run/'draft.json').exists():
    st.error('Không tìm thấy dữ liệu lần chạy này.'); st.stop()
chat_ui.sync_scope(run.name if run else 'new')

if run is None:
    ui.status('Tạo một đợt xếp lịch',
              'Chuẩn bị dữ liệu → Đối soát lịch → Xếp lịch → Xem và tải kết quả.')
    with st.container(border=False):
        ui.section('1','Thông tin đợt','Đặt tên để dễ tìm lại trong lịch sử.')
        title = st.text_input('Tên đợt',placeholder='Bảo vệ luận văn — đợt 1')
        selected_dates = date_picker.render()
        ui.section('2','Hai danh sách bắt buộc','Chỉ nhận Excel .xlsx. Mỗi file tối đa 20 MB.')
        left,right = st.columns(2)
        with left:
            degrees = st.file_uploader('Danh sách học vị',type=['xlsx'],max_upload_size=20)
            st.caption('Mã nhân sự / mã giảng viên · Họ tên · Học vị (ThS, TS, PGS.TS, GS.TS). Web tự đổi sang 0/1.')
        with right:
            students = st.file_uploader('Danh sách sinh viên – GVHD – phản biện',type=['xlsx'],max_upload_size=20)
            st.caption('Mã sinh viên · Họ tên · GVHD · Phản biện')
        st.info('Web tự tạo ma trận phản biện từ cột người phản biện của từng sinh viên. Mỗi nhóm dùng số hội đồng ít nhất đủ chứa sinh viên, với 5–6 sinh viên/hội đồng.')
        st.caption('Web nhận diện tên cột, không yêu cầu đúng thứ tự. Có thể thêm STT, ngày sinh, lớp…; các cột này không dùng để xếp lịch. Tiêu đề bảng cần nằm trong 30 dòng đầu.')
        with st.expander('Ma trận phản biện có sẵn · Tùy chọn'):
            reviewers = st.file_uploader('Ma trận phản biện hội đồng',type=['xlsx'],max_upload_size=20)
            st.caption('Để trống để tự tạo. Chỉ tải lên nếu bạn đã quy định số hội đồng và phản biện cho từng hội đồng.')
        ui.section('3','Lịch trống · Tùy chọn','Có Excel lịch: tải bên dưới. Dùng ảnh: bỏ trống và tải PNG/JPG ở bước Kiểm tra dữ liệu sau khi tạo đợt.')
        availability = st.file_uploader('Excel lịch trống (.xlsx, không nhận ảnh)',type=['xlsx'],max_upload_size=20)
        st.caption('Lịch gồm 2 dòng tiêu đề, cột mã giảng viên và từng cặp sáng/chiều cho mỗi ngày đã nhập. Web tự bỏ qua cột phụ như STT, ghi chú, tổng.')
        with st.expander('Tên sheet trong Excel'):
            student_sheet = st.text_input('Sheet sinh viên',value='',placeholder='Để trống để tự nhận diện bảng sinh viên')
            schedule_sheet = st.text_input('Sheet lịch trống',value='lịch trống')
        st.caption('Excel lịch: x/1 = rảnh, ô trống/0 = bận. Cột có số ngày (ví dụ sáng 3, chiều 3) được lấy theo ngày đã chọn; nếu chỉ ghi sáng/chiều thì ghép theo thứ tự.')
        if st.button('Tạo đợt và kiểm tra dữ liệu',type='primary'):
            chat_ui.reset_error()
            try:
                if not selected_dates:
                    raise ValueError('Chọn ít nhất một ngày tổ chức trên lịch.')
                if not all([degrees,students]):
                    raise ValueError('Cần tải danh sách học vị và danh sách sinh viên có GVHD, phản biện.')
                sources = dict(degrees=degrees.getvalue(),reviewers=reviewers.getvalue() if reviewers else None,students=students.getvalue(),
                               availability=availability.getvalue() if availability else None)
                if any(len(v)>20*1024*1024 for v in sources.values() if v):
                    raise ValueError('Mỗi workbook tối đa 20 MB.')
                create_draft(title,sources,data.parse_dates(','.join(selected_dates)),student_sheet,schedule_sheet)
                st.rerun()
            except Exception as exc:
                chat_ui.remember_error(exc)
                st.error(str(exc))
    with st.expander('Khám phá bằng bộ dữ liệu thử'):
        st.write('Dùng 54 giảng viên, 29 hội đồng, 171 sinh viên. Chọn năm để ánh xạ các ngày 3, 4, 5, 7–12 tháng 9; năm không được suy từ workbook.')
        year = st.number_input('Năm của bộ dữ liệu thử',min_value=2000,max_value=2100,value=2026)
        if st.button('Nạp bộ dữ liệu thử'):
            chat_ui.reset_error()
            try:
                names = dict(degrees='Danh sách học vị giảng viên.xlsx',
                             students='Danh sách quan hệ giảng viên sinh viên.xlsx',availability='Danh sách lịch trống của giảng viên.xlsx')
                sources = {k:(BASE/v).read_bytes() for k,v in names.items()}
                create_draft('Bộ dữ liệu thử',sources,[f'{int(year)}-09-{d:02d}' for d in [3,4,5,7,8,9,10,11,12]],'HTTT','lịch trống')
                st.rerun()
            except Exception as exc:
                chat_ui.remember_error(exc)
                st.error(str(exc))
    chat_ui.render()
    st.stop()

info = jobs.state(run)
payload = draft(run)
core, dates = payload['core'], payload['dates']
st.subheader(info['title'])
st.caption('Tạo lúc '+stamp(info['created_at'])+' · '+str(len(dates))+' ngày đã chọn')
a,b,c,d = st.columns(4)
a.metric('Giảng viên',len(core['lecturers']))
b.metric('Sinh viên',len(core['students']))
c.metric('Hội đồng',len(core['reviewers']))
d.metric('Ngày tổ chức',len(dates))
review_tab,solve_tab,result_tab = st.tabs(['1. Kiểm tra dữ liệu','2. Xếp lịch','3. Kết quả'])

with review_tab:
    if core.get('input_columns'):
        with st.expander('Các cột Excel đã nhận diện'):
            for label,mapping in core['input_columns'].items():
                st.write(f"{label} · Sheet {mapping['sheet']} · Dòng tiêu đề {mapping['header_row']}")
                fields = {'code':'Mã','name':'Họ tên','degree':'Học vị','supervisor':'GVHD','reviewer':'Phản biện'}
                st.dataframe(pd.DataFrame([{'Dữ liệu':fields[k],'Cột Excel':v} for k,v in mapping['columns'].items()]),hide_index=True,width='stretch')
    if core.get('reviewer_source') == 'automatic':
        st.info(f"Đã tự tạo {len(core['reviewers'])} hội đồng từ danh sách sinh viên. Kiểm tra phản biện của từng hội đồng bên dưới; sinh viên cụ thể sẽ được solver phân công.")
    with st.expander('Phản biện của từng hội đồng'):
        names = {x['code']:x['name'] for x in core['lecturers']}
        st.dataframe(pd.DataFrame({'Hội đồng':core['council_labels'],'Mã phản biện':core['reviewers'],
                                  'Tên phản biện':[names[c] for c in core['reviewers']]}),hide_index=True,width='stretch')
    locked = info['status'] != 'draft'
    ui.saved_notice(run.name)
    frame = read_frame(run)
    unknown = int((frame.iloc[:,2:]=='UNKNOWN').sum().sum())
    ui.section('1','Đối soát lịch giảng viên','Kiểm tra trạng thái từng buổi và lưu bảng trước khi xếp lịch.')
    if locked:
        ui.status('Dữ liệu đã được khóa','Đợt đã được gửi xử lý. Tạo đợt mới nếu cần thay đổi dữ liệu.')
    elif unknown:
        ui.status(f'Còn {unknown} buổi chưa xác định','Xem ảnh nguồn hoặc lịch giảng viên để điền FREE/BUSY cho các ô UNKNOWN.','warning')
    else:
        ui.status('Lịch đã đủ trạng thái','Kiểm tra lại ngày và lịch rảnh trước khi chuyển sang tab Xếp lịch.','success')
    st.caption('FREE = rảnh · BUSY = bận · UNKNOWN = chưa xác định. Chỉ chạy khi không còn UNKNOWN.')
    if not locked:
        with st.expander('Nhận diện ảnh lịch · PNG / JPG',expanded=not (run/'uploads'/'availability.xlsx').exists()):
            st.info('Ảnh được dùng để gợi ý các buổi BUSY. Sau khi kiểm tra ảnh và kết quả nhận diện, bạn có thể xác nhận các ô còn lại là FREE cho đúng giảng viên và tuần có ảnh.')
            st.caption('Mốc chia buổi là 12h trên trục giờ. Đầu ô sự kiện ở trên mốc → bận sáng; ở dưới → bận chiều. Chỉ cần một sự kiện là bận cả buổi. Sự kiện sát mốc được đánh dấu bận cả hai buổi để đối soát; lịch kéo dài qua trưa cần kiểm tra thêm.')
            uploads = st.file_uploader('Ảnh lịch tuần, tên ảnh nên chứa mã PU của giảng viên',type=['png','jpg','jpeg'],accept_multiple_files=True,max_upload_size=15)
            if st.button('Nhận diện ảnh',disabled=not uploads):
                chat_ui.reset_error()
                try:
                    if len(uploads)>100 or any(x.size>15*1024*1024 for x in uploads):
                        raise ValueError('Tối đa 100 ảnh, mỗi ảnh tối đa 15 MB.')
                    from PIL import Image
                    paths = []
                    for i,item in enumerate(uploads):
                        image = Image.open(io.BytesIO(item.getvalue()))
                        if image.width*image.height > 25000000:
                            raise ValueError('Ảnh quá lớn, tối đa 25 triệu điểm ảnh.')
                        image.verify()
                        safe = re.sub(r'[^A-Za-z0-9_.-]','_',Path(item.name).name)
                        path = run/'uploads'/f'{i:03d}_{safe}'
                        path.write_bytes(item.getvalue()); paths.append(path)
                    with st.spinner('Đang nhận diện ảnh lịch…'):
                        bar = st.progress(0, text='Chuẩn bị nhận diện ảnh…')
                        def show_progress(done, total, name):
                            bar.progress(done/total if total else 1,
                                         text=f'Đã xử lý {done}/{total} ảnh · {name}')
                        frame, manifests, events, errors = images.scan(
                            paths,core,dates,progress=show_progress,cache_dir=run/'ocr_cache')
                    # Merge detected BUSY evidence, retaining existing explicit choices elsewhere.
                    current = read_frame(run)
                    for col in frame.columns[2:]:
                        current.loc[frame[col]=='BUSY',col] = 'BUSY'
                    persist_frame(run,current)
                    jobs.save_json(run/'ocr.json',dict(images=manifests,events=events,errors=errors,paths=[p.name for p in paths]))
                    st.session_state['grid_version'] = st.session_state.get('grid_version',0)+1
                    st.rerun()
                except Exception as exc:
                    chat_ui.remember_error(exc, run.name)
                    st.error(str(exc))
    if (run/'ocr.json').exists():
        ocr = jobs.read_json(run/'ocr.json')
        with st.expander('Ảnh nguồn và sự kiện đã nhận diện'):
            for error in ocr['errors']:
                st.warning(error)
            visible_events = pd.DataFrame(ocr['events']).drop(
                columns=['x','y','width','height','start_time','end_time'], errors='ignore')
            st.dataframe(visible_events,hide_index=True)
            chosen = st.selectbox('Xem ảnh',ocr['paths'])
            if chosen:
                st.image(str(run/'uploads'/chosen))
        if not locked and ocr['images']:
            current = read_frame(run)
            _, free_count = images.confirm_free_for_scanned_weeks(current,ocr['images'],dates)
            if free_count:
                st.caption(f'{free_count} ô UNKNOWN thuộc giảng viên và tuần đã có ảnh có thể được điền FREE sau khi bạn xác nhận.')
                verified = st.checkbox('Tôi đã kiểm tra ảnh và các sự kiện nhận diện; ảnh bao phủ đầy đủ lịch của những tuần này.',key='verify_ocr_'+run.name)
                if st.button(f'Xác nhận {free_count} ô còn lại là FREE',disabled=not verified,key='confirm_free_'+run.name):
                    chat_ui.reset_error()
                    updated, count = images.confirm_free_for_scanned_weeks(read_frame(run),ocr['images'],dates)
                    persist_frame(run,updated)
                    st.session_state['notice_'+run.name]=f'Đã xác nhận {count} ô FREE trong các tuần có ảnh. Kiểm tra lại bảng lịch trước khi xếp lịch.'
                    st.session_state['grid_version'] = st.session_state.get('grid_version',0)+1
                    st.rerun()
    frame = read_frame(run)
    st.markdown('#### Ma trận lịch trống')
    if locked:
        st.dataframe(frame,hide_index=True,width='stretch')
    else:
        with st.form('matrix_'+run.name):
            edited = st.data_editor(frame,hide_index=True,width='stretch',
                                    disabled=['Mã GV','Giảng viên'],
                                    column_config={col:st.column_config.SelectboxColumn(col,options=['UNKNOWN','BUSY','FREE'],required=True) for col in frame.columns[2:]},
                                    key=f'grid_{run.name}_{st.session_state.get("grid_version",0)}')
            if st.form_submit_button('Lưu lịch đã đối soát'):
                chat_ui.reset_error()
                persist_frame(run,edited)
                st.session_state['notice_'+run.name]='Đã lưu lịch. Chuyển sang tab Xếp lịch để tiếp tục.'
                st.rerun()
    unknown = int((read_frame(run).iloc[:,2:]=='UNKNOWN').sum().sum())
    if unknown:
        st.warning(f'Còn {unknown} ô UNKNOWN. Điền FREE/BUSY sau khi đối soát; hệ thống chưa cho phép chạy.')
    else:
        st.success('Ma trận đã đủ trạng thái cho tất cả ngày và buổi.')
    with st.expander('Danh sách giảng viên và sinh viên'):
        st.dataframe(pd.DataFrame(core['lecturers']),hide_index=True)
        st.dataframe(pd.DataFrame(core['students']),hide_index=True)

with solve_tab:
    if info['status']=='draft':
        ui.section('2','Sẵn sàng xếp lịch','Hoàn tất đối soát dữ liệu, sau đó chọn thời gian giải phù hợp.')
        if unknown:
            ui.status('Cần hoàn thiện lịch',f'Còn {unknown} ô UNKNOWN. Quay lại tab Kiểm tra dữ liệu để sửa và lưu lịch.','warning')
        else:
            ui.status('Ma trận lịch đã đầy đủ','Tiếp tục xác minh GVHD và xác nhận đã đối soát bên dưới.','success')
        missing = core['external_supervisors']
        confirmed = []
        if missing:
            st.warning('Các GVHD sau không khớp danh sách giảng viên. Chỉ chọn người thực sự ngoài danh sách. Nếu sai tên, sửa workbook và tạo đợt mới.')
            confirmed = st.multiselect('GVHD đã xác minh là ngoài danh sách',missing)
        with st.form('solve'):
            checked = st.checkbox('Tôi đã đối soát lịch, ngày tổ chức và các quan hệ giảng viên – sinh viên.')
            if st.form_submit_button('Bắt đầu xếp lịch',type='primary',disabled=unknown>0):
                chat_ui.reset_error()
                try:
                    if not checked:
                        raise ValueError('Cần đối soát dữ liệu trước khi giải.')
                    config = data.prepare(run,core,dates,read_frame(run),confirmed,DEFAULT_MAX_TIME,DEFAULT_DAY_PENALTY)
                    jobs.submit(run,config,dates)
                    st.rerun()
                except Exception as exc:
                    chat_ui.remember_error(exc, run.name)
                    st.error(str(exc))

    @st.fragment(run_every='3s')
    def progress():
        current = jobs.state(run)
        descriptions = {
            'draft':'Đợt chưa được gửi xử lý. Hoàn tất cấu hình phía trên để bắt đầu.',
            'queued':'Đợt đã vào hàng đợi và sẽ chạy khi MATLAB sẵn sàng.',
            'running':'Hệ thống đang khởi động MATLAB hoặc xử lý bài toán. Xem nhật ký để biết bước cụ thể.',
            'succeeded':'Quá trình xử lý đã hoàn tất. Trạng thái nghiệm được hiển thị bên dưới.',
            'failed':'Tác vụ đã dừng do lỗi. Xem thông báo và nhật ký để xác định bước cần kiểm tra.',
            'cancelled':'Tác vụ đã được hủy. Dữ liệu của đợt vẫn được lưu trong lịch sử.',
        }
        if current['status']!='draft':
            ui.status(LABELS[current['status']],descriptions[current['status']],
                      {'running':'info','queued':'info','failed':'error','cancelled':'warning'}.get(current['status'],'neutral'))
        if current.get('message'):
            st.error(current['message'])
        if current['status'] in ('queued','running'):
            st.info('Có thể chuyển tab hoặc tải lại trang. Kết quả và nhật ký được lưu theo lần chạy này.')
            if current.get('started_at'):
                st.caption('Bắt đầu: '+stamp(current['started_at']))
            if st.button('Hủy tác vụ',key='cancel_'+run.name):
                jobs.request_cancel(run)
                st.info('Đã gửi yêu cầu hủy.')
        if current['status']=='succeeded':
            result = jobs.read_json(run/'result.json')
            if result['status']=='no_feasible_solution':
                st.warning('Chưa có nghiệm khả thi để xuất. Xem tab Kết quả để đọc thông báo chi tiết.')
            else:
                st.success(SOLVER.get(result['status'],result['status']))
                st.caption('Lịch đã sẵn sàng trong tab Kết quả.')
        log_path = run/'logs'/'matlab.log'
        if log_path.exists():
            with st.expander('Nhật ký xử lý'):
                with log_path.open('rb') as stream:
                    stream.seek(max(0,log_path.stat().st_size-12000))
                    log = stream.read().decode('utf-8',errors='replace')
                st.code(log,language=None)
    progress()

with result_tab:
    @st.fragment(run_every='5s')
    def results():
        current = jobs.state(run)
        if current['status'] != 'succeeded':
            messages = {
                'draft':('Chưa có kết quả','Đối soát dữ liệu, sau đó mở tab Xếp lịch để bắt đầu.'),
                'queued':('Đang chờ xử lý','Kết quả sẽ xuất hiện sau khi tác vụ chạy và tìm được lịch khả thi.'),
                'running':('Đang xếp lịch','Bạn có thể xem nhật ký ở tab Xếp lịch. Trang này sẽ tự cập nhật.'),
                'failed':('Tác vụ gặp lỗi','Mở tab Xếp lịch để xem thông báo và nhật ký. Chưa có kết quả được công bố.'),
                'cancelled':('Tác vụ đã hủy','Không công bố kết quả của tác vụ đã hủy. Tạo đợt mới khi muốn chạy lại.'),
            }
            title,description = messages.get(current['status'],('Chưa có kết quả','Kiểm tra trạng thái tác vụ ở tab Xếp lịch.'))
            ui.status(title,description,'error' if current['status']=='failed' else 'neutral')
            return
        result = jobs.read_json(run/'result.json')
        ui.section('3','Kết quả xếp lịch','Xem lịch theo ngày, danh sách sinh viên và tải workbook đầy đủ.')
        ui.status(SOLVER.get(result['status'],result['status']),
                  'Tác vụ xử lý đã hoàn tất.' if result['status']=='no_feasible_solution' else 'Phương án đã vượt qua bước kiểm tra ràng buộc của hệ thống.',
                  'success' if result['status']=='optimal' else 'warning')
        cols = st.columns(3)
        objective = result.get('objective')
        cols[0].metric('Chi phí phương án',objective if isinstance(objective,(int,float)) else '—')
        cols[1].metric('Tổng thời gian (giây)',round(result.get('total_elapsed_seconds',0),1))
        cols[2].metric('Mã kết thúc',result.get('exitflag','—'),help='Mã do MATLAB trả về; xem giải thích trong thông báo solver.')
        with st.expander('Thông báo solver và thông tin kỹ thuật'):
            st.text(result.get('message','Không có thông báo bổ sung.'))
        if result['status']=='no_feasible_solution':
            st.warning('Chưa có nghiệm để xuất. Xem thông báo để phân biệt hết thời gian và bài toán vô nghiệm.'); return
        file = run/'output'/'KetQua_LienKet.xlsx'
        if not file.exists():
            st.error('Không tìm thấy workbook kết quả.'); return
        councils = pd.read_excel(file,sheet_name='LichHoiDong')
        students = pd.read_excel(file,sheet_name='PhanCongSV',dtype={'Mã SV':str})
        config = jobs.read_json(run/'config.json')
        mapping = dict(zip(config['days_arr'],dates))
        for table in (councils,students):
            table['Ngày'] = table['Ngày'].map(mapping)
        councils['Tên hội đồng'] = councils['Hội đồng'].map(dict(enumerate(core['council_labels'],1)))
        day = st.selectbox('Lọc ngày',['Tất cả']+dates,key='filter_'+run.name)
        st.markdown('#### Lịch hội đồng')
        st.caption(f'{len(councils)} hội đồng trong toàn bộ đợt. Bộ lọc chỉ thay đổi bảng xem, file tải về vẫn chứa đầy đủ kết quả.')
        st.dataframe(councils if day=='Tất cả' else councils[councils['Ngày']==day],hide_index=True,width='stretch')
        st.markdown('#### Phân công sinh viên')
        st.dataframe(students if day=='Tất cả' else students[students['Ngày']==day],hide_index=True,width='stretch')
        display = io.BytesIO()
        with pd.ExcelWriter(display,engine='openpyxl') as writer:
            councils.to_excel(writer,sheet_name='LichHoiDong',index=False)
            students.to_excel(writer,sheet_name='PhanCongSV',index=False)
            for sheet in writer.book:
                for row in sheet:
                    for cell in row:
                        if isinstance(cell.value,str): cell.data_type='s'
        st.markdown('#### Tải kết quả')
        download,raw = st.columns(2)
        with download:
            st.download_button('Tải Excel với ngày thực tế',display.getvalue(),file_name='LichHoiDong.xlsx',
                               mime='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',key='download_'+run.name,type='primary')
            st.caption('Dùng để xem, chia sẻ và in lịch hội đồng.')
        with raw:
            st.download_button('Tải kết quả MATLAB gốc (chỉ số ngày)',file.read_bytes(),file_name=file.name,key='raw_'+run.name)
            st.caption('Dùng để đối chiếu với kết quả của mô hình.')
    results()

chat_ui.render(run)
