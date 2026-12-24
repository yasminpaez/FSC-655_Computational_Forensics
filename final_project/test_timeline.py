"""
test_timeline.py
Step 4: compare data/timeline.csv to data/answer_key.csv and print PASS or FAIL.

A record passes only if BOTH are true:
  1. its UTC time matches the answer key (blank = no timestamp), and
  2. its flags match the planted traps exactly.

Run:  python3 test_timeline.py   (after generate_dbs.py and parse_dbs.py)
Exit code is 0 if every record passes, 1 otherwise.
"""
import sys

import pandas as pd

KEY_PATH = "data/answer_key.csv"
TIMELINE_PATH = "data/timeline.csv"


def load(path):
    # read everything as text so blanks stay blank instead of becoming NaN
    return pd.read_csv(path, dtype=str, keep_default_na=False)


def main():
    key = load(KEY_PATH)
    timeline = load(TIMELINE_PATH)
    found = timeline.set_index("record_id")

    failures = 0

    for _, row in key.iterrows():
        rid = row["record_id"]
        expected_time = row["expected_utc"]
        expected_flags = row["traps"]

        if rid not in found.index:
            print(f"FAIL  {rid}: record missing from timeline")
            failures += 1
            continue

        got_time = found.loc[rid, "utc_time"]
        got_flags = found.loc[rid, "flags"]
        problems = []

        if got_time != expected_time:
            problems.append(
                f"time expected '{expected_time or '(none)'}' got '{got_time or '(none)'}'"
            )
        if got_flags != expected_flags:
            problems.append(
                f"flags expected '{expected_flags or '(none)'}' got '{got_flags or '(none)'}'"
            )

        if problems:
            print(f"FAIL  {rid}: " + "; ".join(problems))
            failures += 1
        else:
            note = f"  [{expected_flags}]" if expected_flags else ""
            print(f"PASS  {rid}{note}")

    # records in the timeline that are not in the answer key
    extras = sorted(set(found.index) - set(key["record_id"]))
    for rid in extras:
        print(f"FAIL  {rid}: not in answer key (unexpected record)")
        failures += 1

    total = len(key)
    print("-" * 50)
    if failures == 0:
        print(f"RESULT: PASS  ({total}/{total} planted records correct, all traps flagged)")
        return 0
    print(f"RESULT: FAIL  ({failures} problem(s) across {total} planted records)")
    return 1


if __name__ == "__main__":
    sys.exit(main())
