"""Small presentation helpers shared by the scheduling screens."""
from html import escape
from pathlib import Path

import streamlit as st


def load_styles():
    st.markdown('<style>'+Path(__file__).with_name('styles.css').read_text(encoding='utf-8')+'</style>',
                unsafe_allow_html=True)


def section(number, title, description=''):
    st.markdown(f'<div class="section-heading"><span class="section-number">{escape(str(number))}</span>'
                f'<div><h3>{escape(title)}</h3><p>{escape(description)}</p></div></div>',unsafe_allow_html=True)


def status(label, description, tone='neutral'):
    tone = tone if tone in ('neutral','info','success','warning','error') else 'neutral'
    st.markdown(f'<div class="run-status {tone}" role="status"><strong>{escape(label)}</strong>'
                f'<p>{escape(description)}</p></div>',unsafe_allow_html=True)


def saved_notice(run_id):
    key = 'notice_'+run_id
    message = st.session_state.pop(key,None)
    if message:
        st.success(message)
