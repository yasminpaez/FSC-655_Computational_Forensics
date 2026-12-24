"""
parse_dbs.py
Steps 2 and 3: read the three invented SQLite databases, convert every
timestamp to UTC, flag the trap records, and merge everything into
one timeline CSV.

Run:  python3 parse_dbs.py   (after generate_dbs.py)
Output: data/timeline.csv
"""
import os
import sqlite3
from datetime import datetime, timedelta, timezone

import pandas as pd

from format_detector import detect

DATA_DIR = "data"

# Epoch offsets (seconds). Confirm against the source you cite in the README.
COCOA_OFFSET = 978307200        # 1970-01-01 -> 2001-01-01
WEBKIT_OFFSET = 11644473600     # 1601-01-01 -> 1970-01-01

UNIX_EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)


# ------------------------------------------------------------ format converters
def from_unix_ms(ms):
    return UNIX_EPOCH + timedelta(milliseconds=ms)


def from_cocoa(seconds):
    return UNIX_EPOCH + timedelta(seconds=seconds + COCOA_OFFSET)


def from_webkit(microseconds):
    # integer math first so we don't lose precision on a 17-digit number
    unix_seconds = microseconds // 1_000_000 - WEBKIT_OFFSET
    return UNIX_EPOCH + timedelta(seconds=unix_seconds)


def convert_detected(value):
    """FORMAT DETECTOR + CONVERT: receives only the raw number (no database
    name), names its format from its size, and converts it to UTC.
    Returns (utc datetime or None, list of flags). If two formats fit, or none
    does, the time is left empty and the record is flagged instead of guessed.
    The three converters above are kept for the labeled cross-check in
    test_detector.py."""
    result = detect(value)
    if result["status"] == "NAMED":
        return result["utc"], []
    return None, ["FORMAT_" + result["status"]]


def fmt(dt):
    """UTC datetime -> 'YYYY-MM-DD HH:MM:SS', or '' if there is no time."""
    return "" if dt is None else dt.strftime("%Y-%m-%d %H:%M:%S")


def make_row(record_id, source_db, dt, flags):
    return {
        "record_id": record_id,
        "source_db": source_db,
        "utc_time": fmt(dt),
        "flags": ";".join(sorted(flags)),
    }


# ----------------------------------------------------------------- per-database
def parse_android():
    con = sqlite3.connect(os.path.join(DATA_DIR, "android_chat.db"))
    rows = []
    for _id, date_ms, deleted, is_local, off in con.execute(
        "SELECT _id, date_ms, deleted, is_local, tz_offset_min FROM messages"
    ):
        flags = []
        dt = None
        if date_ms is None:
            flags.append("NULL_TIMESTAMP")
        else:
            dt, extra = convert_detected(date_ms)
            flags += extra
            if is_local and dt is not None:
                # stored value was local wall-clock time; undo the offset
                dt = dt - timedelta(minutes=off)
                flags.append("TZ_OFFSET")
        if deleted:
            flags.append("DELETED_FLAG")
        rows.append(make_row(f"android-{_id}", "android_chat.db", dt, flags))
    con.close()
    return rows


def parse_ios():
    con = sqlite3.connect(os.path.join(DATA_DIR, "ios_notes.db"))
    rows = []
    for pk, created, trashed in con.execute(
        "SELECT Z_PK, ZCREATED, ZTRASHED FROM notes"
    ):
        flags = []
        dt = None
        if created is None:
            flags.append("NULL_TIMESTAMP")
        else:
            dt, extra = convert_detected(created)
            flags += extra
        if trashed:
            flags.append("DELETED_FLAG")
        rows.append(make_row(f"ios-{pk}", "ios_notes.db", dt, flags))
    con.close()
    return rows


def parse_browser():
    con = sqlite3.connect(os.path.join(DATA_DIR, "browser_history.db"))
    rows = []
    for _id, visit_time, hidden in con.execute(
        "SELECT id, visit_time, hidden FROM visits"
    ):
        flags = []
        dt = None
        if visit_time is None:
            flags.append("NULL_TIMESTAMP")
        else:
            dt, extra = convert_detected(visit_time)
            flags += extra
        if hidden:
            flags.append("DELETED_FLAG")
        rows.append(make_row(f"browser-{_id}", "browser_history.db", dt, flags))
    con.close()
    return rows


# ------------------------------------------------------------------------ merge
def build_timeline():
    all_rows = parse_android() + parse_ios() + parse_browser()
    df = pd.DataFrame(all_rows)
    # sort by time; records with no timestamp go last
    df["_missing"] = df["utc_time"] == ""
    df = df.sort_values(["_missing", "utc_time", "record_id"]).drop(columns="_missing")
    return df


if __name__ == "__main__":
    timeline = build_timeline()
    out_path = os.path.join(DATA_DIR, "timeline.csv")
    timeline.to_csv(out_path, index=False)
    print(f"Wrote {len(timeline)} records to {out_path}")
