"""Docked chat with local conversation archive and per-session selection."""
from datetime import datetime
import time
from zoneinfo import ZoneInfo

import streamlit as st

from services import chat, chat_provider, chat_store
from services.chat_context import build_context
from services.chat_knowledge import error_summary


def reset_error():
    st.session_state.pop('chat_input_error', None)


def remember_error(error, scope='new'):
    st.session_state['chat_input_error'] = {'scope': scope, 'topic': error_summary(error)}


def sync_scope(scope):
    if st.session_state.get('chat_scope') != scope:
        reset_error()
        st.session_state['chat_scope'] = scope


def toggle_panel():
    st.session_state['chat_panel_open'] = not st.session_state.get('chat_panel_open', False)


def select_thread(scope, thread):
    st.session_state.setdefault('chat_active_threads', {})[scope] = thread or ''
    st.session_state['chat_history_'+scope] = thread or ''
    if thread:
        st.query_params['chat'] = thread
    else:
        st.query_params.pop('chat', None)


def choose_history(scope):
    select_thread(scope, st.session_state['chat_history_'+scope])


def render(run=None):
    scope = run.name if run else 'new'
    sync_scope(scope)
    error = st.session_state.get('chat_input_error', {})
    context = build_context(run, error.get('topic') if error.get('scope') == scope else None)
    conversations = st.session_state.setdefault('chat_conversations', {})
    active = st.session_state.setdefault('chat_active_threads', {})
    storage_error = None
    try:
        if scope not in active:
            thread = st.query_params.get('chat', '')
            # Preserve messages already present in a session running the older UI.
            if not thread and conversations.get(scope):
                thread = chat_store.append(scope, None, conversations[scope])
            active[scope] = thread
        threads = chat_store.list_threads(scope)
        if active[scope] and not any(t['id'] == active[scope] for t in threads):
            select_thread(scope, '')
        thread = active[scope]
        history = chat_store.load(scope, thread) if thread else []
        if thread:
            st.query_params['chat'] = thread
        else:
            st.query_params.pop('chat', None)
    except (OSError, ValueError, chat_store.sqlite3.Error):
        storage_error = 'Không đọc được lịch sử đã lưu. Hãy thử tải lại trang; dữ liệu chat cũ chưa bị xóa.'
        threads, thread = [], active.get(scope, '')
        history = conversations.get(scope, [])
    conversations[scope] = history
    # Bound the in-memory cache only; older conversations remain in the archive.
    conversations[scope] = conversations.pop(scope)
    while len(conversations) > 5:
        del conversations[next(iter(conversations))]
    opened = st.session_state.get('chat_panel_open', False)
    st.markdown('<style>.st-key-chat_panel {display:' + ('flex' if opened else 'none') + ';}'
                '@media(min-width:1200px){[data-testid="stMain"]{padding-right:'
                + ('442px' if opened else '52px') + ';}}</style>', unsafe_allow_html=True)
    with st.container(key='chat_activity_rail'):
        st.button('Trợ lý hướng dẫn', icon=':material/smart_toy:', help='Mở / đóng trợ lý hướng dẫn',
                  key='chat_toggle', on_click=toggle_panel, type='primary' if opened else 'secondary')
    with st.container(key='chat_panel'):
        with st.container(key='chat_panel_header'):
            title, close = st.columns([5, 1])
            with title:
                st.markdown('**Trợ lý hướng dẫn**')
                st.caption('Hỗ trợ lập lịch hội đồng')
            with close:
                st.button('Đóng trợ lý', icon=':material/close:', key='chat_close',
                          help='Đóng trợ lý', on_click=toggle_panel)
        if context.get('has_run'):
            st.caption(f"Đợt đang xem: {scope[:8]} · trạng thái: {context.get('status') or 'chưa xác minh'}")
        st.button('Đoạn chat mới', icon=':material/add:', key='chat_new_'+scope,
                  on_click=select_thread, args=(scope, ''))
        titles = {t['id']: (datetime.fromtimestamp(t['updated'], ZoneInfo('Asia/Ho_Chi_Minh')).strftime('%d/%m %H:%M')
                            + ' · ' + t['title']) for t in threads}
        options = [''] + list(titles)
        if st.session_state.get('chat_history_'+scope) not in options:
            st.session_state['chat_history_'+scope] = thread if thread in options else ''
        elif 'chat_history_'+scope not in st.session_state:
            st.session_state['chat_history_'+scope] = thread
        st.selectbox('Lịch sử trò chuyện', options, format_func=lambda key: titles.get(key, 'Đoạn chat mới'),
                     key='chat_history_'+scope, on_change=choose_history, args=(scope,))
        if st.button('Xóa cuộc trò chuyện', key='chat_clear_'+scope):
            try:
                if thread:
                    chat_store.delete(scope, thread)
                # The selection widget already exists in this run; reset it on the next run.
                active[scope] = ''
                st.session_state.pop('chat_history_'+scope, None)
                st.query_params.pop('chat', None)
                conversations[scope] = []
                st.rerun()
            except (OSError, chat_store.sqlite3.Error):
                st.error('Chưa xóa được cuộc trò chuyện. Hãy thử lại.')
        if storage_error:
            st.warning(storage_error)
        if len(history) >= chat_store.MAX_MESSAGES:
            st.info('Hội thoại đã đủ 200 lượt. Chọn Đoạn chat mới để tiếp tục; lịch sử cũ vẫn được giữ.')
        use_ai = False
        if chat_provider.configured():
            use_ai = st.checkbox('Dùng AI: cho phép gửi câu hỏi và các lượt đã dùng AI của đợt này tới OpenAI',
                                 value=False, key='chat_ai_'+scope)
            st.caption('Chỉ kèm số liệu tổng hợp của đợt. Không nhập tên, mã cá nhân hoặc dữ liệu nhạy cảm nếu không muốn gửi chúng. Bỏ chọn để dùng FAQ tại máy.')
        else:
            st.caption('● FAQ tại máy · Chỉ hướng dẫn')
        chosen = None
        # Suggestions live in the scroll area so history controls never push out the composer.
        transcript = st.container(key='chat_transcript')
        if not history:
            with transcript, st.container(key='chat_suggestions'):
                st.markdown('Bạn cần hỗ trợ gì?')
                for i, label in enumerate(chat.suggestions(context)):
                    if st.button(label, key=f'chat_suggest_{scope}_{i}', width='stretch'):
                        chosen = label
        # Placeholder keeps the transcript above the input even after handling submit.
        question = st.chat_input('Nhập câu hỏi về lập lịch hội đồng', max_chars=chat_provider.MAX_QUESTION,
                                 key='chat_input_'+scope, disabled=bool(storage_error) or len(history) >= chat_store.MAX_MESSAGES) or chosen
        if question:
            calls = st.session_state.get('chat_ai_calls', 0)
            now = time.monotonic()
            allowed = calls < chat_provider.MAX_AI_CALLS and now-st.session_state.get('chat_ai_last', -10) >= 3
            if use_ai and not allowed:
                st.info('Đã chạm giới hạn lượt AI hoặc gửi quá nhanh; câu hỏi này dùng FAQ tại máy.')
            if use_ai and allowed:
                # Increment before I/O; errors and reruns cannot reset the budget.
                st.session_state['chat_ai_calls'] = calls+1
                st.session_state['chat_ai_last'] = now
            with st.spinner('Đang trả lời…'):
                result = chat.answer(question, context, history[-chat_provider.MAX_HISTORY:], use_ai=use_ai and allowed)
            exchange = [{'role': 'user', 'content': question[:chat_provider.MAX_QUESTION], 'shared': result['shared']},
                        {'role': 'assistant', **result}]
            history.extend(exchange)
            try:
                thread = chat_store.append(scope, thread or None, exchange)
                active[scope] = thread
                st.query_params['chat'] = thread
                # Refresh history choices after saving; chat_input is a one-shot event.
                st.session_state.pop('chat_history_'+scope, None)
                st.rerun()
            except (OSError, ValueError, chat_store.sqlite3.Error):
                st.error('Chưa lưu được lượt chat này vào máy. Nội dung vẫn hiện trong phiên hiện tại; đừng tải lại trang.')
        with transcript:
            if not history:
                st.write('Xin chào! Bạn cần hỗ trợ bước nào của việc lập lịch hội đồng?')
            for item in history:
                with st.chat_message(item['role']):
                    # Plain text for untrusted user/model output avoids external Markdown images.
                    if item.get('mode') == 'AI' or item['role'] == 'user':
                        st.text(item['content'])
                    else:
                        st.markdown(item['content'])
                    if item['role'] == 'assistant':
                        st.caption(item['mode']+' · Hướng dẫn sử dụng hệ thống')
