"""Background controller. The OS lock serializes MATLAB across browser sessions."""
import os
from pathlib import Path
import subprocess
import sys
import time
import traceback

import psutil
from services.jobs import ROOT, RUNS, now, read_json, save_json, stop_tree


def try_lock(handle):
    handle.seek(0)
    if os.name == 'nt':
        import msvcrt
        msvcrt.locking(handle.fileno(),msvcrt.LK_NBLCK,1)
    else:
        import fcntl
        fcntl.flock(handle,fcntl.LOCK_EX|fcntl.LOCK_NB)


def main(run):
    run = Path(run).resolve()
    if run.parent != RUNS.resolve():
        raise ValueError('Run must be inside the application runs folder')
    status = read_json(run/'state.json')
    status.update(pid=os.getpid(),process_created=psutil.Process().create_time())
    def update(**changes):
        status.update(changes)
        save_json(run/'state.json',status)
    update(status='queued')
    child = None
    try:
        with (RUNS/'matlab.lock').open('a+b') as lock:
            if lock.seek(0,2)==0:
                lock.write(b'0'); lock.flush()
            while True:
                if (run/'cancel').exists():
                    update(status='cancelled',finished_at=now()); return
                try:
                    try_lock(lock)
                    break
                except OSError:
                    time.sleep(1)
            config = read_json(run/'config.json')
            update(status='running',started_at=now())
            with (run/'logs'/'matlab.log').open('w',encoding='utf-8') as log:
                child = subprocess.Popen([sys.executable,str(ROOT/'matlab_runner.py'),str(run)],
                                         cwd=ROOT,stdout=log,stderr=subprocess.STDOUT,
                                         creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
                start = time.monotonic()
                while child.poll() is None:
                    if (run/'cancel').exists():
                        stop_tree(child)
                        update(status='cancelled',finished_at=now()); return
                    if time.monotonic()-start > float(config['max_time'])+600:
                        stop_tree(child)
                        update(status='failed',message='Vượt thời gian toàn tác vụ (thời gian giải + 600 giây).',finished_at=now()); return
                    time.sleep(1)
            if child.returncode != 0 or not (run/'result.json').exists():
                raise RuntimeError('MATLAB không hoàn tất. Xem nhật ký MATLAB bên dưới.')
            result = read_json(run/'result.json')
            if result['status'] == 'error':
                raise RuntimeError(result.get('message','Lỗi MATLAB'))
            if result['status'] in ('optimal','feasible_not_proven_optimal'):
                import pandas as pd
                from services.verify import verify_result
                payload = read_json(run/'draft.json')
                checked = verify_result(run/'output'/'KetQua_LienKet.xlsx',payload['core'],config,
                                        pd.read_csv(run/'availability.csv',dtype=str,keep_default_na=False))
                save_json(run/'verification.json',checked)
            update(status='succeeded',solver_status=result['status'],finished_at=now())
    except Exception as exc:
        traceback.print_exc()
        update(status='failed',message=str(exc),finished_at=now())
    finally:
        if child is not None and child.poll() is None:
            stop_tree(child)


if __name__ == '__main__':
    main(sys.argv[1])
