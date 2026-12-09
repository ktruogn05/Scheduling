"""Optional real-browser check: python tests/smoke_chat_browser.py.

Requires Playwright and Chromium. Uses temporary run storage and no AI/MATLAB.
Screenshots are written under web/test-artifacts/ for visual inspection.
"""
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
from urllib.request import urlopen

from playwright.sync_api import sync_playwright, expect

WEB = Path(__file__).resolve().parents[1]


def main():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
    with tempfile.TemporaryDirectory(prefix='scheduler-chat-') as folder:
        temporary = Path(folder)
        wrapper = temporary/'app.py'
        wrapper.write_text(
            'import sys, runpy\nfrom pathlib import Path\n'
            f'sys.path.insert(0, {str(WEB)!r})\n'
            'from services import jobs\n'
            f'jobs.RUNS = Path({str(temporary / "runs")!r})\n'
            f'runpy.run_path({str(WEB / "app.py")!r}, run_name="__main__")\n', encoding='utf-8')
        env = dict(os.environ, CHAT_AI_ENABLED='false')
        with (temporary/'server.log').open('w', encoding='utf-8') as log:
            server = subprocess.Popen([sys.executable, '-m', 'streamlit', 'run', str(wrapper),
                '--server.address=127.0.0.1', f'--server.port={port}', '--server.headless=true',
                '--browser.gatherUsageStats=false'], cwd=WEB, env=env, stdout=log, stderr=log,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
            try:
                base = f'http://127.0.0.1:{port}'
                deadline = time.monotonic()+25
                while True:
                    try:
                        with urlopen(base+'/_stcore/health', timeout=1) as response:
                            assert response.status == 200
                        break
                    except OSError:
                        if time.monotonic() > deadline or server.poll() is not None:
                            raise RuntimeError('Streamlit smoke server did not start')
                        time.sleep(.2)
                artifacts = WEB/'test-artifacts'
                artifacts.mkdir(exist_ok=True)
                checks = []
                with sync_playwright() as p:
                    browser = p.chromium.launch(headless=True)
                    try:
                        for name, width, height in [('desktop', 1440, 1000), ('mobile', 390, 844)]:
                            page = browser.new_page(viewport={'width': width, 'height': height})
                            page.goto(base)
                            toggle = page.locator('.st-key-chat_toggle button:visible')
                            expect(toggle).to_be_visible(timeout=20000)
                            assert toggle.bounding_box()['y'] < 150, 'Launcher must be visible on entry'
                            toggle.focus()
                            toggle.press('Enter')
                            field = page.get_by_placeholder('Nhập câu hỏi về lập lịch hội đồng')
                            expect(field).to_be_visible()
                            field.fill('Tôi cần tải file nào?')
                            field.press('Enter')
                            expect(page.get_by_test_id('stChatMessage')).to_have_count(2)
                            expect(page.get_by_test_id('stChatMessage').last).to_contain_text('hai Excel bắt buộc')
                            field.fill('Nhập ngày thế nào?')
                            field.press('Enter')
                            expect(page.get_by_test_id('stChatMessage')).to_have_count(4)
                            page.reload()
                            expect(toggle).to_be_visible()
                            toggle.click()
                            expect(field).to_be_visible()
                            expect(page.get_by_test_id('stChatMessage')).to_have_count(4)
                            page.get_by_role('button', name='Đoạn chat mới', exact=False).click()
                            expect(page.get_by_test_id('stChatMessage')).to_have_count(0)
                            field.fill('GVHD ngoài danh sách?')
                            field.press('Enter')
                            expect(page.get_by_test_id('stChatMessage')).to_have_count(2)
                            page.get_by_role('combobox', name='Lịch sử trò chuyện').click()
                            page.get_by_role('option').filter(has_text='Tôi cần tải file nào?').last.click()
                            expect(page.get_by_test_id('stChatMessage')).to_have_count(4)
                            page.locator('.st-key-chat_close button:visible').click()
                            expect(field).not_to_be_visible()
                            toggle.click()
                            expect(field).to_be_visible()
                            expect(page.get_by_test_id('stChatMessage')).to_have_count(4)
                            assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth'), 'Horizontal overflow'
                            field.scroll_into_view_if_needed()
                            input_box = field.bounding_box()
                            assert input_box['y'] > height-160, 'Composer must stay at bottom of dock'
                            assert input_box['y']+input_box['height'] <= height, 'Composer clipped'
                            transcript = page.locator('.st-key-chat_transcript')
                            assert transcript.bounding_box()['height'] > 200, 'Transcript should use remaining height'
                            page.screenshot(path=str(artifacts/f'chat-{name}.png'))
                            page.get_by_role('button', name='Xóa cuộc trò chuyện', exact=True).click()
                            expect(page.get_by_test_id('stChatMessage')).to_have_count(0)
                            close = page.locator('.st-key-chat_close button:visible')
                            close.focus()
                            close.press('Enter')
                            expect(field).not_to_be_visible()
                            create = page.get_by_role('button', name='Tạo đợt và kiểm tra dữ liệu', exact=True)
                            create.scroll_into_view_if_needed()
                            expect(create).to_be_visible()
                            assert page.get_by_test_id('stException').count() == 0
                            checks.append({'viewport': name, 'keyboard_chat': 'passed', 'clear': 'passed',
                                           'multiple_threads_reload_continue': 'passed',
                                           'horizontal_overflow': False, 'create_button_visible': True})
                            page.close()
                    finally:
                        browser.close()
                print(json.dumps(checks))
            finally:
                server.terminate()
                try:
                    server.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    server.kill()
                    server.wait(timeout=5)


if __name__ == '__main__':
    main()
