"""Scan screenshots and automatically export the availability matrix."""
from pathlib import Path
from datetime import date, timedelta
import argparse
import pandas as pd
from geometry_reader import detect, session_flags

ROOT = Path(__file__).resolve().parent
OUT = ROOT / 'output'
INPUT = ROOT / 'input'
IMAGE_COLUMNS = ['source_image', 'lecturer_id', 'week_monday', 'detected_event_count']
EVENT_COLUMNS = ['source_image', 'lecturer_id', 'week_monday', 'date',
                 'morning_busy', 'afternoon_busy', 'estimated_start']


def sync_lecturers(manifest):
    """Append newly detected IDs without replacing existing names or order."""
    path = INPUT / 'lecturers.csv'
    if path.exists():
        lecturers = pd.read_csv(path, dtype=str, keep_default_na=False)
        if 'lecturer_id' not in lecturers.columns:
            raise ValueError('lecturers.csv must contain lecturer_id')
        ids = lecturers.lecturer_id.tolist()
        if any(not value.strip() for value in ids) or len(set(ids)) != len(ids):
            raise ValueError('Lecturer IDs must be nonempty and unique')
    else:
        lecturers = pd.DataFrame(columns=['lecturer_id', 'lecturer_name'])
        ids = []
    detected = list(dict.fromkeys(row['lecturer_id'] for row in manifest))
    if any(not value.strip() for value in detected):
        raise ValueError('Cannot add an empty lecturer ID')
    added = [value for value in detected if value not in set(ids)]
    if added:
        rows = [{**dict.fromkeys(lecturers.columns, ''), 'lecturer_id': value}
                for value in added]
        lecturers = pd.concat([lecturers, pd.DataFrame(rows)], ignore_index=True)
    if added or not path.exists():
        INPUT.mkdir(parents=True, exist_ok=True)
        lecturers.to_csv(path, index=False, encoding='utf-8-sig')
    if added:
        print('Added lecturer IDs: '+', '.join(added))
    return lecturers


def scan():
    OUT.mkdir(exist_ok=True)
    (OUT / 'a_pij.csv').unlink(missing_ok=True)
    (OUT / 'axis_ticks.csv').unlink(missing_ok=True)
    imgs = sorted(p for p in (ROOT / 'screenshots').rglob('*')
                  if p.suffix.lower() in ('.png', '.jpg', '.jpeg', '.webp'))
    if not imgs:
        raise ValueError('No screenshots found')
    manifest, events = [], []
    for path in imgs:
        metadata, detected, _ = detect(path)
        if not metadata['lecturer_id'] or not metadata['week_monday']:
            raise ValueError(f'Cannot identify lecturer/week: {path.name}')
        if any(not event['date'] for event in detected):
            raise ValueError(f'Cannot identify event day: {path.name}')
        manifest.append(metadata)
        events.extend(detected)
        print(f'{path.name}: blocks={len(detected)}')
    sync_lecturers(manifest)
    pd.DataFrame(manifest, columns=IMAGE_COLUMNS).to_csv(
        OUT / 'image_review.csv', index=False, encoding='utf-8-sig')
    pd.DataFrame(events, columns=EVENT_COLUMNS).to_csv(
        OUT / 'detected_events.csv', index=False, encoding='utf-8-sig')
    build()


def availability_matrix(manifest, events, lecturers, mapping):
    ids = lecturers.lecturer_id.tolist()
    if not ids or '' in ids or len(set(ids)) != len(ids):
        raise ValueError('Lecturer IDs must be nonempty and unique')
    dates = [date.fromisoformat(value) for value in mapping.date]
    if not dates or dates != sorted(set(dates)):
        raise ValueError('Dates must be unique and chronological')
    if [int(value) for value in mapping.day_index] != list(range(len(dates))):
        raise ValueError('day_index must be 0..d_max')
    if manifest.empty or (manifest.lecturer_id == '').any() or (manifest.week_monday == '').any():
        raise ValueError('Missing image lecturer/week; run scan again')
    missing_ids = (set(manifest.lecturer_id) | set(events.lecturer_id)) - set(ids)
    if missing_ids:
        raise ValueError('Add missing lecturer IDs to input/lecturers.csv: '+', '.join(sorted(missing_ids)))
    weeks = set(zip(manifest.lecturer_id, manifest.week_monday))
    sources = {(r.source_image, r.lecturer_id, r.week_monday) for r in manifest.itertuples(index=False)}
    counts = events.groupby('source_image').size().to_dict()
    for row in manifest.itertuples(index=False):
        if int(row.detected_event_count) != counts.get(row.source_image, 0):
            raise ValueError(f'Event count mismatch: {row.source_image}')
    busy = set()
    for event in events.itertuples(index=False):
        event_date = date.fromisoformat(event.date)
        monday = (event_date - timedelta(days=event_date.weekday())).isoformat()
        if monday != event.week_monday or (event.source_image, event.lecturer_id, monday) not in sources:
            raise ValueError(f'Event does not match its image/week: {event.source_image}')
        morning,afternoon = session_flags(event.estimated_start)
        for session, value in ((1, morning), (2, afternoon)):
            if value == '1':
                busy.add((event.lecturer_id, event.date, session))
    rows = []
    for lecturer in ids:
        row = {'lecturer_id': lecturer}
        for index, day in enumerate(dates):
            monday = (day - timedelta(days=day.weekday())).isoformat()
            for session in (1, 2):
                available = ((lecturer, monday) in weeks and
                             (lecturer, day.isoformat(), session) not in busy)
                row[f'day{index}_session{session}'] = int(available)
        rows.append(row)
    return pd.DataFrame(rows)


def build():
    OUT.mkdir(exist_ok=True)
    out = OUT / 'a_pij.csv'
    out.unlink(missing_ok=True)
    def read(path):
        return pd.read_csv(path, dtype=str, keep_default_na=False)
    events = read(OUT / 'detected_events.csv')
    flags = [session_flags(value) for value in events.estimated_start]
    events['morning_busy'] = [pair[0] for pair in flags]
    events['afternoon_busy'] = [pair[1] for pair in flags]
    matrix = availability_matrix(read(OUT / 'image_review.csv'), events,
                                 read(INPUT / 'lecturers.csv'), read(INPUT / 'day_mapping.csv'))
    events[EVENT_COLUMNS].to_csv(OUT / 'detected_events.csv', index=False, encoding='utf-8-sig')
    matrix.to_csv(out, index=False, encoding='utf-8-sig')
    print(f'Exported {out}: {len(matrix)} lecturers; 0=busy, 1=free')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('command', choices=['scan', 'build'], nargs='?', default='scan')
    args = parser.parse_args()
    if args.command == 'scan':
        scan()
    else:
        build()
