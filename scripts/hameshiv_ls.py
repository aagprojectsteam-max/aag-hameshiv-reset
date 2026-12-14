#!/usr/bin/env python3
"""גישה ל-localStorage של המשיב (hameshiv.com) בתוך אוצריא.

המונה והמזהה של "המשיב" יושבים ב-localStorage של הדומיין hameshiv.com:
  guestId   - מזהה האורח
  guestAsks - {"date":"YYYY-M-D","used":N}
שניהם נשמרים כ-BLOB בקידוד UTF-16LE (בלי BOM) בטבלת ItemTable.

שימוש:
  hameshiv_ls.py show            # הצג ערכים נוכחיים
  hameshiv_ls.py reset [--keep-id]  # אפס מונה (ובברירת מחדל גם מזהה חדש)
  hameshiv_ls.py check           # בדוק מול השרת אם נשארו שאלות

חשוב: השרת סופר את 10 השאלות החינמיות לפי כתובת ה-IP של הלקוח, ולא לפי
guestId. לכן `reset` לבדו לא מחזיר מכסה כשהרשת ניצלה אותה — צריך גם לצאת
דרך IP אחר (ראו hameshiv_proxy.py).
"""
import argparse
import datetime
import glob
import json
import os
import shutil
import socket
import sqlite3
import sys
import urllib.error
import urllib.request
import uuid

STORE = os.path.expanduser('~/.local/share/org.otzaria.Otzaria/storage')
BACKUP_ROOT = os.path.expanduser('~/TEMPORARY')

API = 'https://hameshiv.com/api/stream-token'
PROXY = 'http://127.0.0.1:11090'


def find_db():
    """מאתר את ה-sqlite של hameshiv.com.

    origin הוא פורמט בינארי של WebKit (מחרוזות UTF-8 עם prefix של אורך),
    לכן מחפשים בייטים גולמיים. גיבוי: קובץ שמכיל את מפתח guestAsks.
    """
    pat = os.path.join(STORE, '*', '*', 'LocalStorage', 'localstorage.sqlite3')
    for db in sorted(glob.glob(pat)):
        origin = os.path.join(os.path.dirname(os.path.dirname(db)), 'origin')
        if os.path.exists(origin):
            raw = open(origin, 'rb').read()
            if b'hameshiv' in raw or 'hameshiv'.encode('utf-16-le') in raw:
                return db
    for db in sorted(glob.glob(pat)):
        try:
            con = sqlite3.connect('file:%s?mode=ro' % db, uri=True)
            hit = con.execute("select 1 from ItemTable where key='guestAsks'").fetchone()
            con.close()
        except Exception:
            hit = None
        if hit:
            return db
    return None


def decode(v):
    if isinstance(v, (bytes, bytearray)):
        try:
            return v.decode('utf-16-le')
        except Exception:
            return repr(v)
    return None if v is None else str(v)


def connect(db):
    con = sqlite3.connect(db)
    con.execute('pragma journal_mode=wal')
    return con


def get(con, key):
    row = con.execute('select value from ItemTable where key=?', (key,)).fetchone()
    return None if row is None else decode(row[0])


def put(con, key, text):
    con.execute('insert into ItemTable(key,value) values(?,?)',
                (key, text.encode('utf-16-le')))


def today_str():
    """האתר שומר תאריך לא מרופד: 2026-12-3"""
    d = datetime.date.today()
    return '%d-%d-%d' % (d.year, d.month, d.day)


def cmd_show(db):
    con = connect(db)
    print('db:', db)
    for k in ('guestId', 'guestAsks'):
        print('%-10s => %s' % (k, get(con, k)))
    con.close()


def probe(guest_id, proxy=None):
    """שואל את השרת אם אפשר לקבל טוקן — כלומר אם נשארה מכסה ל-IP הזה.

    מחזיר (ok, detail). 429 guest_quota_exhausted = המכסה של הרשת נגמרה.
    """
    req = urllib.request.Request(
        API, data=b'{}', method='POST',
        headers={'X-Guest-Id': guest_id, 'Content-Type': 'application/json'})
    if proxy:
        opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({'http': proxy, 'https': proxy}))
    else:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(req, timeout=20) as r:
            return True, 'ok'
    except urllib.error.HTTPError as e:
        try:
            detail = json.loads(e.read().decode('utf-8')).get('detail', '')
        except Exception:
            detail = ''
        return False, detail or ('http_%d' % e.code)
    except (urllib.error.URLError, socket.timeout, OSError) as e:
        return False, 'network: %s' % e


def cmd_check(db, proxy=None):
    con = connect(db)
    guest_id = get(con, 'guestId')
    con.close()
    if not guest_id:
        sys.exit('אין guestId — המשיב עוד לא הופעל באוצריא')
    ok, detail = probe(guest_id, proxy)
    print(json.dumps({'guestId': guest_id, 'proxy': proxy,
                      'ok': ok, 'detail': detail}, ensure_ascii=False))
    return 0 if ok else 1


def cmd_reset(db, keep_id=False, keep_date=False):
    con = connect(db)
    old = {k: get(con, k) for k in ('guestId', 'guestAsks')}

    stamp = datetime.datetime.now().strftime('%Y%m%d-%H%M%S')
    bdir = os.path.join(BACKUP_ROOT, 'hameshiv-reset-' + stamp)
    os.makedirs(bdir, exist_ok=True)
    shutil.copy2(db, os.path.join(bdir, 'localstorage.sqlite3'))
    with open(os.path.join(bdir, 'values.json'), 'w', encoding='utf-8') as f:
        json.dump(old, f, ensure_ascii=False, indent=2)

    new_id = old['guestId'] if keep_id else str(uuid.uuid4())
    try:
        prev = json.loads(old['guestAsks'] or '{}')
    except Exception:
        prev = {}
    new_asks = json.dumps({
        'date': prev.get('date') if keep_date and prev.get('date') else today_str(),
        'used': 0,
    }, separators=(',', ':'))

    put(con, 'guestId', new_id)
    put(con, 'guestAsks', new_asks)
    con.commit()
    con.execute('pragma wal_checkpoint(TRUNCATE)')
    con.close()

    print(json.dumps({
        'backup': bdir,
        'guestId': {'old': old['guestId'], 'new': new_id},
        'guestAsks': {'old': old['guestAsks'], 'new': new_asks},
    }, ensure_ascii=False, indent=2))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('action', choices=['show', 'reset', 'check'])
    ap.add_argument('--keep-id', action='store_true', help='השאר את המזהה, אפס רק את המונה')
    ap.add_argument('--keep-date', action='store_true', help='השאר את תאריך המונה')
    ap.add_argument('--proxy', help='פרוקסי לבדיקת המכסה (למשל http://127.0.0.1:11090)')
    ap.add_argument('--db', help='נתיב מפורש ל-localstorage.sqlite3 (לבדיקות)')
    a = ap.parse_args()

    db = a.db or find_db()
    if not db:
        sys.exit('לא נמצא localStorage של hameshiv.com (האם המשיב הופעל פעם אחת באוצריא?)')

    if a.action == 'show':
        cmd_show(db)
    elif a.action == 'check':
        sys.exit(cmd_check(db, a.proxy))
    else:
        cmd_reset(db, keep_id=a.keep_id, keep_date=a.keep_date)


if __name__ == '__main__':
    main()