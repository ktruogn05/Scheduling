"""Run the new web reader on all supplied screenshots; save timings and evidence."""
from pathlib import Path
from datetime import date, timedelta
import json
import sys
import time
import tempfile

WEB = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WEB))
from services import images


def main():
    paths = sorted((WEB.parent/'lecturer_schedule_OCR_v04'/'screenshots').glob('*.png'))
    core = dict(lecturers=[dict(code=p.stem, name=p.stem) for p in paths])
    dates = [(date(2026,9,28)+timedelta(days=i)).isoformat() for i in range(7)]
    with tempfile.TemporaryDirectory() as cache:
        start = time.perf_counter()
        frame, manifests, events, errors = images.scan(paths, core, dates, cache_dir=cache,
            progress=lambda done,total,name: print(f'{done}/{total}: {name}', flush=True))
        elapsed = time.perf_counter()-start
        assert not errors, errors
        start = time.perf_counter()
        cached = images.scan(paths, core, dates, cache_dir=cache)
        cache_elapsed = time.perf_counter()-start
    assert not errors, errors
    assert len(manifests) == len(paths)
    assert cached[0].equals(frame) and cached[1:] == (manifests, events, errors)
    # PU0033 independently checked against the original calendar screenshot.
    row = frame.set_index('Mã GV').loc['PU0033']
    expected = [('UNKNOWN','BUSY'), ('BUSY','UNKNOWN'), ('UNKNOWN','UNKNOWN'),
                ('BUSY','BUSY'), ('BUSY','BUSY'), ('UNKNOWN','BUSY'), ('UNKNOWN','BUSY')]
    for day, pair in zip(dates, expected):
        assert (row[f'{day} Sáng'], row[f'{day} Chiều']) == pair, day
    report = dict(images=len(paths), events=len(events), seconds=round(elapsed,3),
                  cached_seconds=round(cache_elapsed,3), errors=errors,
                  busy_cells=int((frame.iloc[:,2:]=='BUSY').sum().sum()),
                  unknown_cells=int((frame.iloc[:,2:]=='UNKNOWN').sum().sum()),
                  manifests=manifests, detected_events=events)
    target = WEB/'test-artifacts'/'session_geometry_report.json'
    target.parent.mkdir(exist_ok=True)
    target.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k not in ('manifests','detected_events')},ensure_ascii=False))


if __name__ == '__main__':
    main()
