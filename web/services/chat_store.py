"""Local chat archive for the trusted localhost application; UUIDs are not ACLs."""
from contextlib import contextmanager
import json
import re
import sqlite3
import time
import uuid

from . import jobs

RETENTION_DAYS = 30
MAX_MESSAGES = 400


@contextmanager
def database():
    jobs.RUNS.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(jobs.RUNS/'chat_history.sqlite3', timeout=5)
    db.row_factory = sqlite3.Row
    try:
        db.execute('PRAGMA foreign_keys=ON')
        db.execute('CREATE TABLE IF NOT EXISTS conversations '
                   '(id TEXT PRIMARY KEY, scope TEXT NOT NULL, title TEXT NOT NULL, updated REAL NOT NULL)')
        db.execute('CREATE TABLE IF NOT EXISTS messages '
                   '(seq INTEGER PRIMARY KEY AUTOINCREMENT, conversation TEXT NOT NULL '
                   'REFERENCES conversations(id) ON DELETE CASCADE, payload TEXT NOT NULL)')
        db.execute('DELETE FROM conversations WHERE updated < ?', (time.time()-RETENTION_DAYS*86400,))
        db.commit()
        yield db
        db.commit()
    finally:
        db.close()


def valid_scope(scope):
    if scope != 'new' and not re.fullmatch('[a-f0-9]{32}', scope):
        raise ValueError('Ngữ cảnh hội thoại không hợp lệ.')


def list_threads(scope):
    valid_scope(scope)
    with database() as db:
        return [dict(row) for row in db.execute(
            'SELECT id,title,updated FROM conversations WHERE scope=? ORDER BY updated DESC', (scope,))]


def load(scope, thread):
    valid_scope(scope)
    with database() as db:
        if not db.execute('SELECT 1 FROM conversations WHERE scope=? AND id=?', (scope, thread)).fetchone():
            raise ValueError('Không tìm thấy hội thoại trong ngữ cảnh hiện tại; có thể đã xóa hoặc hết hạn lưu.')
        return [json.loads(row[0]) for row in db.execute(
            'SELECT payload FROM messages WHERE conversation=? ORDER BY seq', (thread,))]


def append(scope, thread, exchange):
    """Atomically create/append one exchange; concurrent sessions never overwrite history."""
    valid_scope(scope)
    with database() as db:
        db.execute('BEGIN IMMEDIATE')
        if thread:
            if not db.execute('SELECT 1 FROM conversations WHERE scope=? AND id=?', (scope, thread)).fetchone():
                raise ValueError('Hội thoại đã bị xóa hoặc hết hạn; hãy tạo đoạn chat mới.')
        else:
            thread = uuid.uuid4().hex
            title = ' '.join(exchange[0]['content'].split())[:80]
            db.execute('INSERT INTO conversations VALUES(?,?,?,?)', (thread, scope, title, time.time()))
        count = db.execute('SELECT COUNT(*) FROM messages WHERE conversation=?', (thread,)).fetchone()[0]
        if count+len(exchange) > MAX_MESSAGES:
            raise ValueError('Hội thoại đã đủ 200 lượt. Hãy tạo đoạn chat mới; lịch sử cũ vẫn được giữ.')
        db.executemany('INSERT INTO messages(conversation,payload) VALUES(?,?)',
                       [(thread, json.dumps(item, ensure_ascii=False)) for item in exchange])
        db.execute('UPDATE conversations SET updated=? WHERE id=?', (time.time(), thread))
    return thread


def delete(scope, thread):
    valid_scope(scope)
    with database() as db:
        db.execute('DELETE FROM conversations WHERE scope=? AND id=?', (scope, thread))
