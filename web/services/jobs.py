"""Persistent run folders; one independent controller process per queued job."""
from __future__ import annotations
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import sys
import uuid

import psutil

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT/'runs'


def now():
    return datetime.now(timezone.utc).isoformat()


def save_json(path, value):
    path = Path(path)
    temp = path.with_name(path.name+'.'+uuid.uuid4().hex+'.tmp')
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False), encoding='utf-8')
    os.replace(temp, path)


def read_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def create_run(title):
    RUNS.mkdir(exist_ok=True)
    run = RUNS/uuid.uuid4().hex
    for folder in ['uploads','input','output','logs']:
        (run/folder).mkdir(parents=True, exist_ok=True)
    save_json(run/'state.json', dict(id=run.name,title=title or 'Đợt xếp lịch',status='draft',created_at=now()))
    return run


def state(run):
    value = read_json(Path(run)/'state.json')
    owner = Path(run)/'process.json'
    if not value.get('pid') and owner.exists():
        value.update(read_json(owner))
    if value['status'] in ('queued','running') and value.get('pid'):
        try:
            proc = psutil.Process(value['pid'])
            alive = abs(proc.create_time()-value['process_created']) < 1
        except psutil.Error:
            alive = False
        if not alive:
            value.update(status='failed',message='Tiến trình đã dừng bất thường. Tạo lần chạy mới từ dữ liệu đã lưu.')
            # Read-only recovery avoids racing a controller's final atomic write.
    return value


def list_runs():
    if not RUNS.exists():
        return []
    result = []
    for run in RUNS.iterdir():
        if run.is_dir() and (run/'state.json').exists():
            try:
                result.append((run,state(run)))
            except (OSError,ValueError):
                continue
    return sorted(result,key=lambda x:x[1]['created_at'],reverse=True)


def submit(run, config, dates, engine_mode='auto'):
    run = Path(run).resolve()
    # Atomic exclusive marker prevents duplicate launches on reruns/double clicks.
    with (run/'submitted').open('x') as handle:
        handle.write(now())
    try:
        save_json(run/'config.json', config)
        save_json(run/'metadata.json', dict(dates=dates,engine_mode=engine_mode))
        value = read_json(run/'state.json')
        value.update(status='queued',submitted_at=now())
        save_json(run/'state.json',value)
        with (run/'logs'/'controller.log').open('w',encoding='utf-8') as log:
            proc = subprocess.Popen([sys.executable,str(ROOT/'worker.py'),str(run)],cwd=ROOT,
                                    stdout=log,stderr=subprocess.STDOUT,
                                    creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
            # Separate ownership file avoids racing the worker's state transitions.
            save_json(run/'process.json',dict(pid=proc.pid,process_created=psutil.Process(proc.pid).create_time()))
    except Exception as exc:
        value = read_json(run/'state.json')
        value.update(status='failed',message=str(exc))
        save_json(run/'state.json',value)
        raise


def request_cancel(run):
    (Path(run)/'cancel').touch()


def stop_tree(proc):
    try:
        parent = psutil.Process(proc.pid)
        children = parent.children(recursive=True)
        for child in reversed(children):
            try:
                child.kill()
            except psutil.Error:
                pass
        parent.kill()
        psutil.wait_procs(children+[parent],timeout=5)
    except psutil.NoSuchProcess:
        pass
