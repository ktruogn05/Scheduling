"""Verify calendar clicks and seven-column layout in a real browser."""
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
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        wrapper = root/'app.py'
        wrapper.write_text('import sys,runpy\nfrom pathlib import Path\n'
            f'sys.path.insert(0,{str(WEB)!r})\nfrom services import jobs\n'
            f'jobs.RUNS=Path({str(root/"runs")!r})\n'
            f'runpy.run_path({str(WEB/"app.py")!r},run_name="__main__")\n',encoding='utf-8')
        with (root/'server.log').open('w',encoding='utf-8') as log:
            server = subprocess.Popen([sys.executable,'-m','streamlit','run',str(wrapper),
                '--server.address=127.0.0.1',f'--server.port={port}','--server.headless=true',
                '--browser.gatherUsageStats=false'],stdout=log,stderr=log,
                env=dict(os.environ,CHAT_AI_ENABLED='false'),
                creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
            try:
                base=f'http://127.0.0.1:{port}'
                deadline=time.monotonic()+40
                while True:
                    try:
                        with urlopen(base+'/_stcore/health',timeout=1): break
                    except OSError:
                        if time.monotonic()>deadline: raise RuntimeError('Server startup timeout')
                        time.sleep(.2)
                with sync_playwright() as p:
                    browser=p.chromium.launch(headless=True)
                    try:
                        for name,width in [('desktop',1440),('mobile',390)]:
                            page=browser.new_page(viewport={'width':width,'height':1000})
                            page.goto(base)
                            cal=page.locator('.st-key-date_calendar')
                            expect(cal).to_be_visible(timeout=30000)
                            day=cal.get_by_role('button',name='15',exact=True)
                            day.click()
                            expect(page.get_by_text('Đã chọn 1 ngày:',exact=False)).to_be_visible()
                            day.click()
                            expect(page.get_by_text('Chưa chọn ngày tổ chức.',exact=True)).to_be_visible()
                            boxes=[cal.get_by_role('button',name=str(d),exact=True).bounding_box() for d in range(1,8)]
                            assert len({round(b['x']) for b in boxes})==7, 'Days must occupy seven columns'
                            assert max(b['x']+b['width'] for b in boxes)<=width, 'Calendar overflows viewport'
                            page.screenshot(path=str(WEB/'test-artifacts'/f'calendar-{name}.png'),full_page=True)
                            page.close()
                            print(name+': OK',flush=True)
                    finally:
                        browser.close()
            finally:
                server.terminate()
                server.wait(timeout=15)


if __name__=='__main__':
    main()
