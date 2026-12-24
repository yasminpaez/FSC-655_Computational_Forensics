"""
test_detector.py
Checks the FORMAT DETECTOR on known answers, with the format labels hidden.

The detector sees only the raw number. The right answer comes from which
database the row lives in (the "label" the detector never sees):
  android_chat.db      -> Unix milliseconds
  ios_notes.db         -> Cocoa seconds
  browser_history.db   -> WebKit microseconds

For each of the 13 records that have a time it writes one row of
data/detector_table.csv (record, raw number, format chosen, right format,
flagged), and it also cross-checks the detector's UTC time against the
labeled converters from parse_dbs.py.

Run:  python3 test_detector.py [start_year end_year]
      default window comes from format_detector.py (2020 to 2030)
Exit code is 0 if every record is named correctly or flagged, 1 otherwise.
"""
import csv
import os
import sqlite3
import sys

import format_detector
from parse_dbs import DATA_DIR, from_cocoa, from_unix_ms, from_webkit

# (database, query, right format, right unit, labeled converter)
SOURCES = [
    ("android_chat.db", "SELECT 'android-' || _id, date_ms FROM messages",
     "Unix", "milliseconds", from_unix_ms),
    ("ios_notes.db", "SELECT 'ios-' || Z_PK, ZCREATED FROM notes",
     "Cocoa", "seconds", from_cocoa),
    ("browser_history.db", "SELECT 'browser-' || id, visit_time FROM visits",
     "WebKit", "microseconds", from_webkit),
]


def main():
    args = sys.argv[1:]
    start = int(args[0]) if len(args) == 2 else format_detector.WINDOW_START_YEAR
    end = int(args[1]) if len(args) == 2 else format_detector.WINDOW_END_YEAR
    print(f"Detector window: {start} to {end}")

    table = []
    problems = 0
    for db, query, right_fmt, right_unit, labeled in SOURCES:
        con = sqlite3.connect(os.path.join(DATA_DIR, db))
        for record_id, raw in con.execute(query):
            if raw is None:
                continue  # empty times never reach the detector
            raw_num = int(raw) if float(raw).is_integer() else raw
            result = format_detector.detect(raw_num, start, end)
            right = f"{right_fmt} {right_unit}"
            if result["status"] == "NAMED":
                chosen = f"{result['format']} {result['unit']}"
                flagged = "no"
                ok = chosen == right and result["utc"] == labeled(raw)
            else:
                chosen = "(none)"
                flagged = result["status"]
                ok = right in result["fits"] or result["status"] == "UNRECOGNIZED"
            status = "OK" if ok else "WRONG"
            if not ok:
                problems += 1
            print(f"{status:5} {record_id:12} raw={raw_num!s:>20}  chosen={chosen:22} "
                  f"right={right:22} flagged={flagged}")
            table.append([record_id, raw_num, chosen, right, flagged])
        con.close()

    out = os.path.join(DATA_DIR, "detector_table.csv")
    with open(out, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["record_id", "raw_number", "format_chosen", "right_format", "flagged"])
        w.writerows(table)

    print("-" * 50)
    if problems == 0:
        print(f"DETECTOR RESULT: PASS  ({len(table)}/{len(table)} dated records named correctly or flagged)")
        return 0
    print(f"DETECTOR RESULT: FAIL  ({problems} wrong of {len(table)})")
    return 1


if __name__ == "__main__":
    sys.exit(main())
