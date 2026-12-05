"""Anonymous daily browser counts and 120-second visible-page presence.

No IP, user agent, referrer, identity or trading data is stored. This is an
approximate client-reported browser counter, not authenticated people or an audit.
Only the private operations process reads aggregates; the public route accepts writes.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from contextlib import closing
import os
from pathlib import Path
import re
import sqlite3
import time

ORIGIN = 'https://ingforme82-commits.github.io'
# 11/30: trlab.net(11/19 이전) 와 www 도 허용 — POST /presence 의 Origin 이 이 중 하나여야 기록
ORIGINS = frozenset({'https://trlab.net', 'https://www.trlab.net', ORIGIN})
WINDOW = 120
KST = timezone(timedelta(hours=9))


# 12/5 운영자: 유입 채널·새 창(세션)·사람만·재방문까지. 값은 정해진 분류 이름만(주소·검색어 원문은 받지 않음).
SOURCES = frozenset({'direct', 'internal', 'naver', 'google', 'search', 'blog', 'kakao', 'telegram', 'yt', 'sns',
                     'qr', 'clip', 'threads', 'meetup', 'en', 'other'})
SESSION_DAYS, VISITOR_DAYS = 90, 400


def _hex(v):
    return isinstance(v, str) and re.fullmatch('[a-f0-9]{32}', v) is not None


def valid(payload):
    """예전 {browser,page} 또는 12/5 {browser,page,session,src,human}."""
    if not isinstance(payload, dict):
        return False
    keys = set(payload)
    if keys == {'browser', 'page'}:
        return _hex(payload['browser']) and _hex(payload['page'])
    return (keys == {'browser', 'page', 'session', 'src', 'human'} and all(_hex(payload[k]) for k in ('browser', 'page', 'session'))
            and payload['src'] in SOURCES and payload['human'] in (0, 1) and type(payload['human']) is int)


def connect(path: Path):
    if path.is_symlink():
        raise ValueError('Visitor database symlink rejected')
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if not path.exists():
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            os.close(fd)
        except FileExistsError:
            pass
    connection = sqlite3.connect(path, timeout=3)
    connection.execute('PRAGMA busy_timeout=3000')
    connection.executescript('''
        CREATE TABLE IF NOT EXISTS days(day TEXT PRIMARY KEY, visits INTEGER NOT NULL DEFAULT 0, views INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS browsers(day TEXT, browser TEXT, PRIMARY KEY(day,browser));
        CREATE TABLE IF NOT EXISTS pages(day TEXT, page TEXT, browser TEXT, seen REAL, PRIMARY KEY(day,page));
        CREATE INDEX IF NOT EXISTS presence_seen ON pages(seen);
        CREATE TABLE IF NOT EXISTS sessions(session TEXT PRIMARY KEY, day TEXT, browser TEXT, src TEXT, human INTEGER, first REAL, last REAL);
        CREATE INDEX IF NOT EXISTS sessions_day ON sessions(day);
        CREATE TABLE IF NOT EXISTS visitors(browser TEXT PRIMARY KEY, first_day TEXT, last_day TEXT, days INTEGER);
    ''')
    return connection


def heartbeat(path: Path, payload, now=None):
    if not valid(payload):
        raise ValueError('Invalid presence payload')
    now = time.time() if now is None else now
    date = datetime.fromtimestamp(now, KST)
    day = date.date().isoformat()
    with closing(connect(path)) as db, db:
        db.execute('INSERT OR IGNORE INTO days(day) VALUES (?)', (day,))
        new_browser = db.execute('INSERT OR IGNORE INTO browsers VALUES (?,?)', (day, payload['browser'])).rowcount
        # A page id has a fixed browser owner. A conflicting replay cannot change it.
        new_page = db.execute('INSERT OR IGNORE INTO pages VALUES (?,?,?,?)', (day, payload['page'], payload['browser'], now)).rowcount
        db.execute('UPDATE pages SET seen=? WHERE day=? AND page=? AND browser=?', (now, day, payload['page'], payload['browser']))
        db.execute('UPDATE days SET visits=visits+?, views=views+? WHERE day=?', (new_browser, new_page, day))
        if 'session' in payload:
            _session(db, payload, day, now)
        db.execute('DELETE FROM browsers WHERE day < ?', ((date.date() - timedelta(days=30)).isoformat(),))
        db.execute('DELETE FROM pages WHERE day < ?', ((date.date() - timedelta(days=2)).isoformat(),))


def summary(path: Path, now=None):
    now = time.time() if now is None else now
    if not path.is_file() or path.is_symlink():
        return {'available': False, 'online': None, 'today': None, 'total_visits': None, 'reason': 'NO_COLLECTION_YET'}
    try:
        with closing(sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True, timeout=2)) as db:
            day = datetime.fromtimestamp(now, KST).date().isoformat()
            today = db.execute('SELECT visits,views FROM days WHERE day=?', (day,)).fetchone()
            totals = db.execute('SELECT COALESCE(SUM(visits),0), COALESCE(SUM(views),0), MIN(day) FROM days').fetchone()
            online = db.execute('SELECT COUNT(DISTINCT browser) FROM pages WHERE day=? AND seen>=? AND seen<=?', (day, now-WINDOW, now)).fetchone()[0]
            last = db.execute('SELECT MAX(seen) FROM pages').fetchone()[0]
            days = db.execute('SELECT day,visits,views FROM days ORDER BY day DESC LIMIT 7').fetchall()
        return {'available': True, 'online': online, 'window_seconds': WINDOW,
                'today': {'day': day, 'browsers': today[0] if today else 0, 'pageviews': today[1] if today else 0},
                'total_visits': totals[0], 'total_pageviews': totals[1], 'since': totals[2],
                'last_received_at': last, 'days': [{'day': row[0], 'browsers': row[1], 'pageviews': row[2]} for row in days],
                'approximate': True, 'unique_people_verified': False}
    except (OSError, sqlite3.Error):
        return {'available': False, 'online': None, 'today': None, 'total_visits': None, 'reason': 'READ_FAILED'}


def _session(db, payload, day, now):
    """새 창(세션) 1번 = 방문 1회. 사람 표시(클릭·스크롤·키 입력)는 한 번 켜지면 유지. 재방문은 다른 날 같은 브라우저."""
    sid, browser = payload['session'], payload['browser']
    row = db.execute('SELECT browser FROM sessions WHERE session=?', (sid,)).fetchone()
    if row is None:
        db.execute('INSERT INTO sessions VALUES (?,?,?,?,?,?,?)', (sid, day, browser, payload['src'], payload['human'], now, now))
    elif row[0] == browser:
        db.execute('UPDATE sessions SET last=?, human=MAX(human,?) WHERE session=?', (now, payload['human'], sid))
    if payload['human']:
        v = db.execute('SELECT last_day FROM visitors WHERE browser=?', (browser,)).fetchone()
        if v is None:
            db.execute('INSERT INTO visitors VALUES (?,?,?,1)', (browser, day, day))
        elif v[0] < day:
            db.execute('UPDATE visitors SET last_day=?, days=days+1 WHERE browser=?', (day, browser))
    cut = datetime.fromisoformat(day).date()
    db.execute('DELETE FROM sessions WHERE day < ?', ((cut - timedelta(days=SESSION_DAYS)).isoformat(),))
    db.execute('DELETE FROM visitors WHERE last_day < ?', ((cut - timedelta(days=VISITOR_DAYS)).isoformat(),))


CHANNEL_SQL = """
SELECT s.day, COUNT(*), SUM(s.human),
       COUNT(DISTINCT CASE WHEN s.human=1 THEN s.browser END),
       COUNT(DISTINCT CASE WHEN s.human=1 AND v.first_day=s.day THEN s.browser END),
       COUNT(DISTINCT CASE WHEN s.human=1 AND v.first_day<s.day THEN s.browser END)
FROM sessions s LEFT JOIN visitors v ON v.browser=s.browser
WHERE s.day>=? GROUP BY s.day ORDER BY s.day"""


def channels(path: Path, days: int = 14, now=None):
    """운영(CMO)용: 날짜별 새 창·사람 창·새/재방문 브라우저·유입 채널, 30일 재방문율.
    사람 = 클릭·스크롤·키 입력이 한 번이라도 있던 창. 자동 브라우저(webdriver)는 브라우저가 아예 보내지 않는다."""
    now = time.time() if now is None else now
    today = datetime.fromtimestamp(now, KST).date()
    start = (today - timedelta(days=days - 1)).isoformat()
    with closing(sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True, timeout=2)) as db:
        per = db.execute(CHANNEL_SQL, (start,)).fetchall()
        src = db.execute('SELECT day, src, COUNT(*) FROM sessions WHERE day>=? AND human=1 GROUP BY day, src', (start,)).fetchall()
        since = (today - timedelta(days=30)).isoformat()
        new30, back30 = db.execute('SELECT COUNT(*), SUM(days>=2) FROM visitors WHERE first_day>=?', (since,)).fetchone()
    by = {}
    for d, s, n in src:
        by.setdefault(d, {})[s] = n
    return {'days': [{'day': d, 'windows': w, 'human_windows': h or 0, 'human_browsers': hb, 'new': nb, 'returning': rb,
                      'sources': by.get(d, {})} for d, w, h, hb, nb, rb in per],
            'return_rate_30d': {'new_browsers': new30, 'came_back': back30 or 0},
            'note': '브라우저 기준(같은 사람의 다른 기기·브라우저는 따로 셈). 12/5 이전 기록에는 창·채널 정보가 없다.'}


if __name__ == '__main__':
    import json
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import keystore
    print(json.dumps(channels(keystore.state_dir() / 'visitors.sqlite3', int(sys.argv[1]) if len(sys.argv) > 1 else 14),
                     ensure_ascii=False, indent=1))
