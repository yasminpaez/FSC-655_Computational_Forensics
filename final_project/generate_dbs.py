"""
generate_dbs.py
Step 1: build three invented mobile-app SQLite databases, each storing time
in a different format, plus an answer key listing every planted record and trap.

All data is invented. No real case or personal data.
Run:  python generate_dbs.py
Output: data/android_chat.db, data/ios_notes.db, data/browser_history.db,
        data/answer_key.csv
"""
import csv
import os
import sqlite3
from datetime import datetime, timezone

OUT_DIR = "data"

# Epoch offsets (seconds). Confirm these against the source you cite in README.
COCOA_OFFSET = 978307200        # 1970-01-01 -> 2001-01-01 (Apple Cocoa epoch)
WEBKIT_OFFSET = 11644473600     # 1601-01-01 -> 1970-01-01 (WebKit/Chrome epoch)


def utc(s):
    return datetime.strptime(s, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)


def to_unix_ms(dt):
    return int(dt.timestamp()) * 1000


def to_cocoa(dt):
    return float(int(dt.timestamp()) - COCOA_OFFSET)


def to_webkit(dt):
    # integer math on purpose: float would lose precision at this magnitude
    return (int(dt.timestamp()) + WEBKIT_OFFSET) * 1_000_000


answer_key = []  # rows: record_id, source_db, expected_utc, traps


def key(record_id, source_db, expected_utc, traps=""):
    answer_key.append([record_id, source_db, expected_utc or "", traps])


def reset(path):
    if os.path.exists(path):
        os.remove(path)
    return sqlite3.connect(path)


# ---------------------------------------------------------------- Android chat
# Format: Unix epoch, MILLISECONDS.
# Trap columns: deleted (soft delete), is_local + tz_offset_min (wall-clock time
# stored instead of true UTC).
def build_android():
    con = reset(os.path.join(OUT_DIR, "android_chat.db"))
    con.execute("""CREATE TABLE messages(
        _id INTEGER PRIMARY KEY, sender TEXT, body TEXT,
        date_ms INTEGER, deleted INTEGER DEFAULT 0,
        is_local INTEGER DEFAULT 0, tz_offset_min INTEGER)""")

    rows = [
        # id, sender, body, true_utc, deleted, is_local, tz_offset_min, traps
        (1, "alice", "meet at 5?",      "2026-03-01 14:30:00", 0, 0, None, ""),
        (2, "bob",   "running late",    "2026-03-01 14:41:12", 0, 0, None, ""),
        (3, "alice", "delete this one", "2026-03-02 09:05:00", 1, 0, None, "DELETED_FLAG"),
        (4, "carol", "wall-clock time", "2026-03-08 15:00:00", 0, 1, -300, "TZ_OFFSET"),
        (5, "bob",   "no timestamp",    None,                  0, 0, None, "NULL_TIMESTAMP"),
        (6, "alice", "ok",              "2026-03-09 22:15:30", 0, 0, None, ""),
    ]
    for _id, sender, body, true_utc, deleted, is_local, off, traps in rows:
        if true_utc is None:
            stored = None
        else:
            stored = to_unix_ms(utc(true_utc))
            if is_local:
                stored += off * 60 * 1000   # stored as local wall-clock time
        con.execute("INSERT INTO messages VALUES (?,?,?,?,?,?,?)",
                    (_id, sender, body, stored, deleted, is_local, off))
        key(f"android-{_id}", "android_chat.db", true_utc, traps)
    con.commit()
    con.close()


# ------------------------------------------------------------------- iOS notes
# Format: Apple Cocoa epoch, SECONDS (since 2001-01-01).
# Trap columns: ZTRASHED (looks deleted), NULL ZCREATED.
def build_ios():
    con = reset(os.path.join(OUT_DIR, "ios_notes.db"))
    con.execute("""CREATE TABLE notes(
        Z_PK INTEGER PRIMARY KEY, ZTITLE TEXT,
        ZCREATED REAL, ZTRASHED INTEGER DEFAULT 0)""")

    rows = [
        (1, "grocery list",   "2026-02-14 08:00:00", 0, ""),
        (2, "passwords idea", "2026-02-15 19:45:10", 1, "DELETED_FLAG"),
        (3, "draft email",    "2026-02-20 13:20:00", 0, ""),
        (4, "untitled",       None,                  0, "NULL_TIMESTAMP"),
        (5, "to-do",          "2026-03-03 06:59:59", 0, ""),
    ]
    for pk, title, true_utc, trashed, traps in rows:
        stored = None if true_utc is None else to_cocoa(utc(true_utc))
        con.execute("INSERT INTO notes VALUES (?,?,?,?)",
                    (pk, title, stored, trashed))
        key(f"ios-{pk}", "ios_notes.db", true_utc, traps)
    con.commit()
    con.close()


# ------------------------------------------------------------ Browser history
# Format: WebKit time, MICROSECONDS since 1601-01-01.
# Trap columns: hidden (looks deleted), NULL visit_time.
def build_browser():
    con = reset(os.path.join(OUT_DIR, "browser_history.db"))
    con.execute("""CREATE TABLE visits(
        id INTEGER PRIMARY KEY, url TEXT,
        visit_time INTEGER, hidden INTEGER DEFAULT 0)""")

    rows = [
        (1, "https://example.com/a", "2026-01-10 10:00:00", 0, ""),
        (2, "https://example.com/b", "2026-01-10 10:05:42", 0, ""),
        (3, "https://example.com/c", "2026-01-11 23:59:59", 1, "DELETED_FLAG"),
        (4, "https://example.com/d", None,                  0, "NULL_TIMESTAMP"),
        (5, "https://example.com/e", "2026-01-12 00:00:00", 0, ""),
    ]
    for _id, url, true_utc, hidden, traps in rows:
        stored = None if true_utc is None else to_webkit(utc(true_utc))
        con.execute("INSERT INTO visits VALUES (?,?,?,?)",
                    (_id, url, stored, hidden))
        key(f"browser-{_id}", "browser_history.db", true_utc, traps)
    con.commit()
    con.close()


def write_key():
    path = os.path.join(OUT_DIR, "answer_key.csv")
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["record_id", "source_db", "expected_utc", "traps"])
        w.writerows(answer_key)


if __name__ == "__main__":
    os.makedirs(OUT_DIR, exist_ok=True)
    build_android()
    build_ios()
    build_browser()
    write_key()
    print(f"Wrote 3 databases and answer_key.csv ({len(answer_key)} records) to ./{OUT_DIR}/")
