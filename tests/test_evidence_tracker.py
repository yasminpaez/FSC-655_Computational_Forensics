"""
Verification tests for evidence_tracker.py

Run with:   python3 -m unittest discover -v tests
"""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import evidence_tracker as et  # noqa: E402


class HashCorrectnessTests(unittest.TestCase):
    """Is the hash function itself correct? Checked against independent sources."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def write(self, name, data):
        path = os.path.join(self.tmp, name)
        with open(path, "wb") as f:
            f.write(data)
        return path

    def test_known_answer_abc(self):
        # Published test vectors: RFC 1321 (MD5), FIPS 180 / NIST examples (SHA)
        size, md5, sha1, sha256 = et.hash_file(self.write("abc.txt", b"abc"))
        self.assertEqual(size, 3)
        self.assertEqual(md5, "900150983cd24fb0d6963f7d28e17f72")
        self.assertEqual(sha1, "a9993e364706816aba3e25717850c26c9cd0d89d")
        self.assertEqual(
            sha256,
            "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad")

    def test_known_answer_empty_file(self):
        _, md5, sha1, sha256 = et.hash_file(self.write("empty", b""))
        self.assertEqual(md5, "d41d8cd98f00b204e9800998ecf8427e")
        self.assertEqual(sha1, "da39a3ee5e6b4b0d3255bfef95601890afd80709")
        self.assertEqual(
            sha256,
            "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855")

    def test_large_file_spanning_many_chunks(self):
        # 3.5 MiB forces several read() calls; compare to hashing all at once
        import hashlib
        data = os.urandom(int(3.5 * et.CHUNK_SIZE))
        _, md5, _, sha256 = et.hash_file(self.write("big.bin", data))
        self.assertEqual(md5, hashlib.md5(data).hexdigest())
        self.assertEqual(sha256, hashlib.sha256(data).hexdigest())

    @unittest.skipUnless(shutil.which("sha256sum") and shutil.which("md5sum"),
                         "coreutils not installed")
    def test_matches_linux_coreutils(self):
        path = self.write("sample.bin", os.urandom(200_000))
        _, md5, sha1, sha256 = et.hash_file(path)
        for tool, ours in (("md5sum", md5), ("sha1sum", sha1),
                           ("sha256sum", sha256)):
            out = subprocess.run([tool, path], capture_output=True, text=True,
                                 check=True).stdout.split()[0]
            self.assertEqual(ours, out, tool)


class WorkflowTests(unittest.TestCase):
    """Does the acquire -> verify workflow detect changes to evidence?"""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.evidence_dir = os.path.join(self.tmp, "evidence")
        os.makedirs(os.path.join(self.evidence_dir, "logs"))
        self.files = {}
        for rel, content in (("auth.log", b"Failed password for root\n"),
                             ("logs/access.log", b"GET /admin 200\n"),
                             ("memdump.raw", os.urandom(50_000))):
            p = os.path.join(self.evidence_dir, rel)
            with open(p, "wb") as f:
                f.write(content)
            self.files[rel] = os.path.abspath(p)
        self.conn = et.connect(os.path.join(self.tmp, "test.db"))
        et.add_case(self.conn, "IR-TEST", "unit test case")
        self.ids = et.acquire(self.conn, "IR-TEST", self.evidence_dir, "tester")

    def tearDown(self):
        self.conn.close()
        shutil.rmtree(self.tmp)

    def results(self):
        return {ev["path"]: r for ev, r in et.verify(self.conn, "IR-TEST", "tester")}

    def test_acquires_all_files_recursively(self):
        self.assertEqual(len(self.ids), 3)

    def test_reacquire_does_not_duplicate(self):
        self.assertEqual(et.acquire(self.conn, "IR-TEST", self.evidence_dir, "t"), [])

    def test_untouched_evidence_passes(self):
        self.assertEqual(set(self.results().values()), {"PASS"})

    def test_single_byte_change_fails(self):
        path = self.files["memdump.raw"]
        with open(path, "r+b") as f:
            f.seek(1234)
            b = f.read(1)
            f.seek(1234)
            f.write(bytes([b[0] ^ 0x01]))  # flip one bit
        res = self.results()
        self.assertEqual(res[path], "FAIL")
        self.assertEqual(res[self.files["auth.log"]], "PASS")

    def test_appended_data_fails(self):
        with open(self.files["auth.log"], "ab") as f:
            f.write(b"attacker covering tracks\n")
        self.assertEqual(self.results()[self.files["auth.log"]], "FAIL")

    def test_deleted_file_is_missing(self):
        os.remove(self.files["logs/access.log"])
        self.assertEqual(self.results()[self.files["logs/access.log"]], "MISSING")

    def test_timestamp_change_alone_still_passes(self):
        # Hashes cover content, not metadata: touching the file must not FAIL
        os.utime(self.files["auth.log"], (0, 0))
        self.assertEqual(self.results()[self.files["auth.log"]], "PASS")

    def test_verifications_are_recorded(self):
        self.results()
        n = self.conn.execute("SELECT COUNT(*) FROM verifications").fetchone()[0]
        self.assertEqual(n, 3)


class CustodyLogTests(unittest.TestCase):
    """Is direct tampering with the database's custody log detected?"""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        p = os.path.join(self.tmp, "a.txt")
        with open(p, "w") as f:
            f.write("evidence")
        self.conn = et.connect(os.path.join(self.tmp, "t.db"))
        et.add_case(self.conn, "C1")
        et.acquire(self.conn, "C1", p, "alice")
        et.verify(self.conn, "C1", "bob")
        et.verify(self.conn, "C1", "carol")

    def tearDown(self):
        self.conn.close()
        shutil.rmtree(self.tmp)

    def test_clean_log_is_intact(self):
        self.assertEqual(et.check_log(self.conn), [])

    def test_edited_entry_detected(self):
        self.conn.execute("UPDATE custody_log SET examiner='mallory' WHERE id=2")
        self.assertTrue(et.check_log(self.conn))

    def test_deleted_entry_detected(self):
        self.conn.execute("DELETE FROM custody_log WHERE id=2")
        self.assertTrue(et.check_log(self.conn))


if __name__ == "__main__":
    unittest.main()
