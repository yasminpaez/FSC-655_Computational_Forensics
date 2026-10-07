#!/usr/bin/env bash
# End-to-end demo of a mock incident: acquire evidence, verify it,
# tamper with it, and show that the tool catches the change.
set -u
cd "$(dirname "$0")"
DB=demo.db
T="python3 evidence_tracker.py --db $DB"
rm -rf demo_evidence "$DB" demo_report.md

echo "== 1. Create mock evidence from a 'compromised' host =="
mkdir -p demo_evidence/var_log
printf 'Oct  1 03:12:44 web01 sshd[811]: Failed password for root from 203.0.113.7\n' > demo_evidence/var_log/auth.log
printf '203.0.113.7 - - [01/Oct/2026:03:13:02] "GET /wp-admin HTTP/1.1" 200\n' > demo_evidence/var_log/access.log
head -c 100000 /dev/urandom > demo_evidence/memdump.raw
ls -lR demo_evidence

echo; echo "== 2. Open case and acquire (generate hashes, store in DB) =="
$T add-case IR-2026-001 --title "Suspicious SSH logins on web01"
$T acquire IR-2026-001 demo_evidence --examiner "Analyst" --desc "Triage collection"

echo; echo "== 3. Cross-check one hash with the standard Linux tool =="
sha256sum demo_evidence/var_log/auth.log

echo; echo "== 4. Verify untouched evidence (expect all PASS) =="
$T verify IR-2026-001 --examiner "Analyst"

echo; echo "== 5. Simulate tampering: edit one log, delete another =="
printf 'cleaned\n' >> demo_evidence/var_log/auth.log
rm demo_evidence/var_log/access.log
$T verify IR-2026-001 --examiner "Analyst"

echo; echo "== 6. Chain of custody for item #1 =="
$T custody 1

echo; echo "== 7. Check custody log integrity, then tamper with the DB directly =="
$T check-log
python3 -c "import sqlite3; c=sqlite3.connect('$DB'); c.execute(\"UPDATE custody_log SET examiner='someone else' WHERE id=1\"); c.commit()"
$T check-log

echo; echo "== 8. Generate report =="
$T report IR-2026-001 --out demo_report.md
cat demo_report.md
