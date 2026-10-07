# Verification Account (DRAFT: rewrite in your own words)

> **Note for the author:** This is a scaffold. Re-run every check yourself on your
> Linux VM, paste in *your* output and screenshots, and explain things in your own voice.
> Your instructor wants to see how *you* confirmed the AI-generated code is correct.

## 1. Problem and AI usage

- **Problem:** In incident response, investigators must prove evidence was not altered between
  collection and analysis/court. This is done by recording cryptographic hashes at acquisition
  and re-checking them later, with a documented chain of custody.
- **AI tool used:** Claude Code (name the tool and version/date you used). Describe the prompts
  you gave, what it produced, and what you changed or questioned.

## 2. What "correct" means (claims to verify)

1. The hashes the tool computes are correct.
2. Unmodified evidence verifies as PASS.
3. Any content change, even 1 bit, is reported as FAIL. A deleted file is reported as MISSING.
4. Changing only metadata (timestamps) does **not** cause a false FAIL.
5. Tampering with the custody log in the database is detected.

## 3. How each claim was verified

| Claim | Method | Independent of the AI code? | Result |
|---|---|---|---|
| 1 | Known-answer tests using published vectors: `"abc"` and the empty string for MD5 (RFC 1321) and SHA-1/SHA-256 (NIST FIPS 180) | Yes, the values come from standards documents | PASS |
| 1 | Compared output with Linux `md5sum`, `sha1sum`, `sha256sum` on a random 200 KB file | Yes, a separate implementation (GNU coreutils) | PASS |
| 1 | 3.5 MiB file (forces multi-chunk reads) compared with one-shot hashing | Partly | PASS |
| 2 | Acquire, then verify unchanged files | n/a | all PASS |
| 3 | Flip a single bit in `memdump.raw`; append a line to `auth.log`; delete `access.log` | n/a | FAIL / FAIL / MISSING |
| 4 | `touch`/`os.utime` to change mtime only | n/a | PASS (as expected) |
| 5 | `UPDATE` one custody row and `DELETE` another directly via SQL | n/a | tampering detected |

Automated: `python3 -m unittest discover -v tests` gives **15 tests, all OK**.

Manual cross-check (from `demo.sh`, step 3): the tool's SHA-256 for `auth.log`
(`c28a18a5...6eff42e`) was identical to the output of `sha256sum demo_evidence/var_log/auth.log`.
*(Your hashes will differ because the demo creates new files each run. Paste your own.)*

**Suggested extra check to do yourself:** hash a file with a third tool (e.g. `certutil -hashfile file SHA256`
on Windows, `shasum -a 256` on macOS, or FTK Imager / Autopsy) and confirm it matches.

## 4. Problems found / changes made during verification

*(Write down anything you noticed, e.g. a bug, a confusing message, or a limitation. Graders value
honest findings. Examples you could investigate: symlinks are skipped; the same file acquired under
two different paths becomes two records; MD5/SHA-1 are cryptographically weak.)*

## 5. Limitations and threats to validity

- Tests were written with AI help too. That is why the known-answer vectors and `sha256sum` comparison
  matter: they come from sources outside the AI.
- The tool does not image disks or write-block. It assumes the files given to it are the evidence.
- An attacker with full DB access could rebuild the entire hash chain. Recording the final
  `entry_hash` out-of-band mitigates this.

## 6. Conclusion

*(Your own summary: Do you trust the result, and why?)*
