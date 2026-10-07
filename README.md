# Evidence Integrity Tracker (FSC-655 Midterm)

An incident-response tool that **generates hashes** of digital evidence, **stores** them
with a chain-of-custody log in a **SQLite database**, and later **checks whether the
evidence is still intact**.

| Step (from class) | What the tool does |
|---|---|
| Generate the hashes | `acquire` computes MD5, SHA-1 and SHA-256 of every file |
| Put the software | Single Python file, stdlib only; runs on any Linux VM |
| Check the evidence works or not | `verify` re-hashes and reports **PASS / FAIL / MISSING**; `check-log` detects tampering with the custody log itself |

## 1. Getting Linux

Any of these works:

- **Windows:** open PowerShell as admin, run `wsl --install`, reboot, then open "Ubuntu".
- **Windows or Mac (Intel):** install [VirtualBox](https://www.virtualbox.org/), then make a VM
  from the [Ubuntu Desktop ISO](https://ubuntu.com/download/desktop) or the
  [Kali Linux](https://www.kali.org/get-kali/) pre-built VirtualBox image (Kali ships with many forensics tools).
- **Mac (Apple Silicon):** use [UTM](https://mac.getutm.app/) with Ubuntu ARM64.

Inside Linux:

```bash
sudo apt update && sudo apt install -y python3 git sqlite3
git clone <this repo URL>
cd FSC-655_Computational_Forensics
```

## 2. Quick start

```bash
./demo.sh                                  # full mock incident, start to finish
python3 -m unittest discover -v tests      # run the verification tests
```

Manual use:

```bash
python3 evidence_tracker.py add-case IR-2026-001 --title "Phishing incident"
python3 evidence_tracker.py acquire  IR-2026-001 /path/to/evidence --examiner "Your Name"
python3 evidence_tracker.py list     IR-2026-001
python3 evidence_tracker.py verify   IR-2026-001 --examiner "Your Name"   # exit code 1 if anything fails
python3 evidence_tracker.py custody  1
python3 evidence_tracker.py check-log
python3 evidence_tracker.py report   IR-2026-001 --out report.md
```

Inspect the database directly: `sqlite3 evidence.db ".tables"` / `SELECT * FROM evidence;`

## 3. Database design

- `cases`: one row per incident
- `evidence`: path, size, MD5/SHA-1/SHA-256 at acquisition, examiner, time
- `verifications`: every re-check, its result and the hashes observed
- `custody_log`: every action. Each row stores the SHA-256 of the previous row, which forms a
  **hash chain**, so editing or deleting a row in the DB is detectable.

## 4. Verification

See [VERIFICATION.md](VERIFICATION.md).

## Limitations

- The tool hashes files that already exist. It is not an imager like `dd`/`dc3dd`/FTK Imager and does
  not write-block the source.
- MD5 and SHA-1 have known collision attacks and are kept only for compatibility with other tools.
  SHA-256 is the hash to rely on.
- Someone with write access could delete the whole DB, or rebuild the whole hash chain. For
  stronger protection, store a copy of the latest `entry_hash` somewhere separate
  (for example, print it in the case notes).
