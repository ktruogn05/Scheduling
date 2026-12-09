"""Multiple independent dates in a native Streamlit month calendar."""
import calendar
from datetime import datetime
from zoneinfo import ZoneInfo

import streamlit as st

PREFIX = 'schedule_calendar_'


def reset():
    for key in list(st.session_state):
        if key.startswith(PREFIX):
            del st.session_state[key]


def toggle(day):
    selected = set(st.session_state.get(PREFIX+'selected', []))
    if day in selected:
        selected.remove(day)
    elif len(selected) < 60:
        selected.add(day)
    st.session_state[PREFIX+'selected'] = sorted(selected)


def move_month(offset):
    index = st.session_state[PREFIX+'year']*12 + st.session_state[PREFIX+'month']-1 + offset
    year, month = divmod(index, 12)
    st.session_state[PREFIX+'year'] = year
    st.session_state[PREFIX+'month'] = month+1


def render():
    today = datetime.now(ZoneInfo('Asia/Ho_Chi_Minh')).date()
    for name, value in [('year',today.year), ('month',today.month), ('selected',[])]:
        st.session_state.setdefault(PREFIX+name, value)
    selected = st.session_state[PREFIX+'selected']
    st.markdown('**Ngày tổ chức**')
    st.caption('Nhấn vào ngày để chọn hoặc bỏ chọn. Có thể chọn các ngày không liền nhau và ở nhiều tháng (tối đa 60 ngày).')
    st.markdown('''<style>
    .st-key-date_calendar {max-width: 640px;}
    .st-key-date_calendar [data-testid="stHorizontalBlock"] {flex-wrap: nowrap !important; gap: .3rem;}
    .st-key-date_calendar [data-testid="stColumn"] {min-width: 0 !important;}
    .st-key-date_calendar button {padding: .25rem; min-height: 2.5rem;}
    </style>''', unsafe_allow_html=True)
    with st.container(key='date_calendar', border=True):
        previous, month, year, following = st.columns([1,3,3,1])
        current_year = st.session_state[PREFIX+'year']
        current_month = st.session_state[PREFIX+'month']
        previous.button('‹', key=PREFIX+'previous', help='Tháng trước', width='stretch',
                        disabled=current_year==2000 and current_month==1,
                        on_click=move_month, args=(-1,))
        month.selectbox('Tháng', range(1,13), key=PREFIX+'month', format_func=lambda m:f'{m:02}')
        year.selectbox('Năm', range(2000,2101), key=PREFIX+'year')
        following.button('›', key=PREFIX+'next', help='Tháng sau', width='stretch',
                         disabled=current_year==2100 and current_month==12,
                         on_click=move_month, args=(1,))
        for col, name in zip(st.columns(7), ['T2','T3','T4','T5','T6','T7','CN']):
            col.markdown(f'<div style="text-align:center">{name}</div>', unsafe_allow_html=True)
        for week in calendar.Calendar(firstweekday=0).monthdayscalendar(current_year,current_month):
            for col, day in zip(st.columns(7),week):
                if not day:
                    col.write('')
                    continue
                value = f'{current_year:04}-{current_month:02}-{day:02}'
                chosen = value in selected
                col.button(str(day), key=PREFIX+'day_'+value, width='stretch',
                           type='primary' if chosen else 'secondary',
                           help=f'{"Bỏ chọn" if chosen else "Chọn"} {day:02}/{current_month:02}/{current_year}',
                           disabled=len(selected)>=60 and not chosen,
                           on_click=toggle, args=(value,))
    if selected:
        st.caption(f'Đã chọn {len(selected)} ngày: '+', '.join('/'.join(reversed(d.split('-'))) for d in selected))
        st.button('Bỏ chọn tất cả ngày', key=PREFIX+'clear', on_click=lambda:st.session_state.update({PREFIX+'selected':[]}))
    else:
        st.caption('Chưa chọn ngày tổ chức.')
    return list(selected)
