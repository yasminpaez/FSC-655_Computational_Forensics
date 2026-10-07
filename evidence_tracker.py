#!/usr/bin/env python3
"""
Evidence Integrity Tracker
==========================
A small incident-response / digital-forensics tool that:

  1. GENERATES hashes (MD5, SHA-1, SHA-256) of evidence files at acquisition time
  2. STORES the evidence record and a chain-of-custody log in a SQLite database
  3. CHECKS whether the evidence is still intact by re-hashing and comparing

Only the Python standard library is used (hashlib, sqlite3, argparse), so it runs
on any Linux distribution (Ubuntu, Kali, etc.), macOS or Windows with Python 3.8+.

Usage examples:
    python3 evidence_tracker.py add-case IR-2026-001 --title "Phishing incident"
    python3 evidence_tracker.py acquire IR-2026-001 ./evidence --examiner "Y. Paez"
    python3 evidence_tracker.py list IR-2026-001
    python3 evidence_tracker.py verify IR-2026-001 --examiner "Y. Paez"
    python3 evidence_tracker.py custody 1
    python3 evidence_tracker.py check-log
    python3 evidence_tracker.py report IR-2026-001 --out report.md
"""

import argparse
import hashlib
import os
import sqlite3
import sys
from datetime import datetime, timezone

DEFAULT_DB = "evidence.db"
CHUNK_SIZE = 1024 * 1024  # read files 1 MiB at a time so large images don't fill RAM
GENESIS_HASH = "0" * 64   # "previous hash" for the very first custody log entry

SCHEMA = """
CREATE TABLE IF NOT EXISTS cases (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    case_number  TEXT UNIQUE NOT NULL,
    title        TEXT,
    created_at   TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS evidence (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    case_id      INTEGER NOT NULL REFERENCES cases(id),
    path         TEXT NOT NULL,
    size_bytes   INTEGER NOT NULL,
    md5          TEXT NOT NULL,
    sha1         TEXT NOT NULL,
    sha256       TEXT NOT NULL,
    acquired_at  TEXT NOT NULL,
    examiner     TEXT NOT NULL,
    description  TEXT,
    UNIQUE (case_id, path)
);

CREATE TABLE IF NOT EXISTS verifications (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    evidence_id  INTEGER NOT NULL REFERENCES evidence(id),
    verified_at  TEXT NOT NULL,
    examiner     TEXT NOT NULL,
    result       TEXT NOT NULL CHECK (result IN ('PASS', 'FAIL', 'MISSING')),
    md5          TEXT,
    sha1         TEXT,
    sha256       TEXT
);

-- Chain-of-custody log. Each row stores the SHA-256 of the previous row
-- (prev_hash) and of itself (entry_hash), forming a hash chain. If anyone
-- edits or deletes a row directly in the database, check-log will detect it.
CREATE TABLE IF NOT EXISTS custody_log (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    evidence_id  INTEGER REFERENCES evidence(id),
    timestamp    TEXT NOT NULL,
    action       TEXT NOT NULL,
    examiner     TEXT NOT NULL,
    notes        TEXT,
    prev_hash    TEXT NOT NULL,
    entry_hash   TEXT NOT NULL
);
"""


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def utc_now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def hash_file(path):
    """Return (size, md5, sha1, sha256) for a file, reading it in one pass."""
    md5, sha1, sha256 = hashlib.md5(), hashlib.sha1(), hashlib.sha256()
    size = 0
    with open(path, "rb") as f:
        while True:
            chunk = f.read(CHUNK_SIZE)
            if not chunk:
                break
            size += len(chunk)
            md5.update(chunk)
            sha1.update(chunk)
            sha256.update(chunk)
    return size, md5.hexdigest(), sha1.hexdigest(), sha256.hexdigest()


def iter_files(path):
    """Yield every regular file under path (or path itself if it is a file)."""
    if os.path.isfile(path):
        yield os.path.abspath(path)
        return
    for root, dirs, files in os.walk(path):
        dirs.sort()
        for name in sorted(files):
            full = os.path.join(root, name)
            if os.path.isfile(full) and not os.path.islink(full):
                yield os.path.abspath(full)


def connect(db_path):
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(SCHEMA)
    return conn


def get_case(conn, case_number):
    row = conn.execute(
        "SELECT * FROM cases WHERE case_number = ?", (case_number,)
    ).fetchone()
    if row is None:
        sys.exit(f"error: case '{case_number}' not found (create it with add-case)")
    return row


def log_entry_hash(prev_hash, evidence_id, timestamp, action, examiner, notes):
    data = "|".join(
        [prev_hash, str(evidence_id), timestamp, action, examiner, notes or ""]
    )
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


def add_custody(conn, evidence_id, action, examiner, notes=""):
    last = conn.execute(
        "SELECT entry_hash FROM custody_log ORDER BY id DESC LIMIT 1"
    ).fetchone()
    prev_hash = last["entry_hash"] if last else GENESIS_HASH
    ts = utc_now()
    entry_hash = log_entry_hash(prev_hash, evidence_id, ts, action, examiner, notes)
    conn.execute(
        "INSERT INTO custody_log (evidence_id, timestamp, action, examiner, notes,"
        " prev_hash, entry_hash) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (evidence_id, ts, action, examiner, notes, prev_hash, entry_hash),
    )


# --------------------------------------------------------------------------- #
# Core operations (also used by the tests)
# --------------------------------------------------------------------------- #
def add_case(conn, case_number, title=""):
    conn.execute(
        "INSERT INTO cases (case_number, title, created_at) VALUES (?, ?, ?)",
        (case_number, title, utc_now()),
    )
    conn.commit()


def acquire(conn, case_number, path, examiner, description=""):
    """Hash every file under path and record it as evidence. Returns new ids."""
    case = get_case(conn, case_number)
    new_ids = []
    for file_path in iter_files(path):
        exists = conn.execute(
            "SELECT id FROM evidence WHERE case_id = ? AND path = ?",
            (case["id"], file_path),
        ).fetchone()
        if exists:
            print(f"skip (already acquired as #{exists['id']}): {file_path}")
            continue
        size, md5, sha1, sha256 = hash_file(file_path)
        cur = conn.execute(
            "INSERT INTO evidence (case_id, path, size_bytes, md5, sha1, sha256,"
            " acquired_at, examiner, description) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (case["id"], file_path, size, md5, sha1, sha256, utc_now(), examiner,
             description),
        )
        add_custody(conn, cur.lastrowid, "ACQUIRED", examiner,
                    f"sha256={sha256}")
        new_ids.append(cur.lastrowid)
    conn.commit()
    return new_ids


def verify(conn, case_number, examiner, evidence_id=None):
    """Re-hash evidence and compare to the acquisition hashes.

    Returns a list of (evidence_row, result) where result is PASS/FAIL/MISSING.
    """
    case = get_case(conn, case_number)
    sql = "SELECT * FROM evidence WHERE case_id = ?"
    params = [case["id"]]
    if evidence_id is not None:
        sql += " AND id = ?"
        params.append(evidence_id)
    results = []
    for ev in conn.execute(sql + " ORDER BY id", params).fetchall():
        if not os.path.isfile(ev["path"]):
            result, md5, sha1, sha256 = "MISSING", None, None, None
        else:
            _, md5, sha1, sha256 = hash_file(ev["path"])
            match = (md5 == ev["md5"] and sha1 == ev["sha1"]
                     and sha256 == ev["sha256"])
            result = "PASS" if match else "FAIL"
        conn.execute(
            "INSERT INTO verifications (evidence_id, verified_at, examiner, result,"
            " md5, sha1, sha256) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (ev["id"], utc_now(), examiner, result, md5, sha1, sha256),
        )
        add_custody(conn, ev["id"], f"VERIFIED_{result}", examiner,
                    f"sha256={sha256}" if sha256 else "file not found")
        results.append((ev, result))
    conn.commit()
    return results


def check_log(conn):
    """Walk the custody hash chain. Returns list of problems (empty = intact)."""
    problems = []
    prev_hash = GENESIS_HASH
    for row in conn.execute("SELECT * FROM custody_log ORDER BY id"):
        if row["prev_hash"] != prev_hash:
            problems.append(f"entry #{row['id']}: chain broken "
                            f"(an earlier entry was deleted or altered)")
        expected = log_entry_hash(row["prev_hash"], row["evidence_id"],
                                  row["timestamp"], row["action"],
                                  row["examiner"], row["notes"])
        if expected != row["entry_hash"]:
            problems.append(f"entry #{row['id']}: contents were modified")
        prev_hash = row["entry_hash"]
    return problems


# --------------------------------------------------------------------------- #
# Command-line interface
# --------------------------------------------------------------------------- #
def cmd_add_case(conn, args):
    try:
        add_case(conn, args.case_number, args.title)
    except sqlite3.IntegrityError:
        sys.exit(f"error: case '{args.case_number}' already exists")
    print(f"Created case {args.case_number}")


def cmd_acquire(conn, args):
    if not os.path.exists(args.path):
        sys.exit(f"error: path not found: {args.path}")
    ids = acquire(conn, args.case_number, args.path, args.examiner, args.desc)
    for eid in ids:
        ev = conn.execute("SELECT * FROM evidence WHERE id = ?", (eid,)).fetchone()
        print(f"#{ev['id']:<4} {ev['sha256']}  {ev['path']}")
    print(f"Acquired {len(ids)} file(s) into case {args.case_number}")


def cmd_list(conn, args):
    case = get_case(conn, args.case_number)
    rows = conn.execute(
        "SELECT * FROM evidence WHERE case_id = ? ORDER BY id", (case["id"],)
    ).fetchall()
    print(f"Case {case['case_number']}: {case['title'] or ''}")
    for ev in rows:
        print(f"\n#{ev['id']}  {ev['path']}")
        print(f"   size   : {ev['size_bytes']} bytes")
        print(f"   md5    : {ev['md5']}")
        print(f"   sha1   : {ev['sha1']}")
        print(f"   sha256 : {ev['sha256']}")
        print(f"   acquired {ev['acquired_at']} by {ev['examiner']}")


def cmd_verify(conn, args):
    results = verify(conn, args.case_number, args.examiner, args.id)
    if not results:
        sys.exit("error: no matching evidence")
    for ev, result in results:
        print(f"[{result:^7}] #{ev['id']}  {ev['path']}")
    bad = sum(1 for _, r in results if r != "PASS")
    print(f"\n{len(results) - bad}/{len(results)} items verified intact")
    sys.exit(1 if bad else 0)


def cmd_custody(conn, args):
    rows = conn.execute(
        "SELECT * FROM custody_log WHERE evidence_id = ? ORDER BY id", (args.id,)
    ).fetchall()
    if not rows:
        sys.exit(f"error: no custody records for evidence #{args.id}")
    for r in rows:
        print(f"{r['timestamp']}  {r['action']:<17} {r['examiner']:<15} {r['notes']}")


def cmd_check_log(conn, args):
    problems = check_log(conn)
    if problems:
        print("CUSTODY LOG TAMPERING DETECTED:")
        for p in problems:
            print("  - " + p)
        sys.exit(1)
    count = conn.execute("SELECT COUNT(*) FROM custody_log").fetchone()[0]
    print(f"Custody log intact ({count} entries, hash chain valid)")


def cmd_report(conn, args):
    case = get_case(conn, args.case_number)
    lines = [f"# Evidence Integrity Report: {case['case_number']}", "",
             f"- **Title:** {case['title'] or ''}",
             f"- **Case opened:** {case['created_at']}",
             f"- **Report generated:** {utc_now()}", "",
             "| # | File | Size | SHA-256 (acquired) | Latest check |",
             "|---|------|------|--------------------|--------------|"]
    for ev in conn.execute("SELECT * FROM evidence WHERE case_id = ? ORDER BY id",
                           (case["id"],)):
        last = conn.execute(
            "SELECT result, verified_at FROM verifications WHERE evidence_id = ?"
            " ORDER BY id DESC LIMIT 1", (ev["id"],)
        ).fetchone()
        status = f"{last['result']} ({last['verified_at']})" if last else "not verified"
        lines.append(f"| {ev['id']} | `{os.path.basename(ev['path'])}` | "
                     f"{ev['size_bytes']} | `{ev['sha256']}` | {status} |")
    problems = check_log(conn)
    lines += ["", "## Chain of custody log",
              "Hash chain: **" + ("INTACT" if not problems else "TAMPERED") + "**"]
    lines += [f"- {p}" for p in problems]
    text = "\n".join(lines) + "\n"
    if args.out:
        with open(args.out, "w") as f:
            f.write(text)
        print(f"Report written to {args.out}")
    else:
        print(text)


def build_parser():
    p = argparse.ArgumentParser(description="Evidence Integrity Tracker")
    p.add_argument("--db", default=DEFAULT_DB, help="SQLite database file")
    sub = p.add_subparsers(dest="command", required=True)

    s = sub.add_parser("add-case", help="create a new case")
    s.add_argument("case_number")
    s.add_argument("--title", default="")
    s.set_defaults(func=cmd_add_case)

    s = sub.add_parser("acquire", help="hash and record a file or directory")
    s.add_argument("case_number")
    s.add_argument("path")
    s.add_argument("--examiner", required=True)
    s.add_argument("--desc", default="")
    s.set_defaults(func=cmd_acquire)

    s = sub.add_parser("list", help="list evidence and stored hashes")
    s.add_argument("case_number")
    s.set_defaults(func=cmd_list)

    s = sub.add_parser("verify", help="re-hash evidence and compare")
    s.add_argument("case_number")
    s.add_argument("--examiner", required=True)
    s.add_argument("--id", type=int, help="verify only this evidence id")
    s.set_defaults(func=cmd_verify)

    s = sub.add_parser("custody", help="show chain of custody for an item")
    s.add_argument("id", type=int)
    s.set_defaults(func=cmd_custody)

    s = sub.add_parser("check-log", help="detect tampering with the custody log")
    s.set_defaults(func=cmd_check_log)

    s = sub.add_parser("report", help="write a Markdown case report")
    s.add_argument("case_number")
    s.add_argument("--out")
    s.set_defaults(func=cmd_report)
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    conn = connect(args.db)
    try:
        args.func(conn, args)
    finally:
        conn.close()


if __name__ == "__main__":
    main()
