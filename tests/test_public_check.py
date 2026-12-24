"""Exercise the publication check on disposable, staged Git trees."""

import hashlib
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

CHECK = Path(__file__).resolve().parents[1] / "public_check.py"


class PublicCheckTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.git("init", "-q")
        self.write("README.md", b"# Example\n")
        self.write("PUBLIC.sha256", self.digest("README.md"))
        self.git("add", ".")
        self.check(True)

    def git(self, *args):
        subprocess.run(["git", *args], cwd=self.root, check=True, capture_output=True)

    def write(self, path, data):
        (self.root / path).write_bytes(data)

    def digest(self, path):
        value = hashlib.sha256((self.root / path).read_bytes()).hexdigest()
        return f"{value}  {path}\n".encode()

    def check(self, ok):
        result = subprocess.run([sys.executable, str(CHECK)], cwd=self.root, capture_output=True)
        self.assertEqual(result.returncode, 0 if ok else 1, result.stderr)
        self.assertNotIn(b"Canary", result.stdout + result.stderr)

    def test_batch_keeps_empty_duplicate_and_multiline_blobs_separate(self):
        paths = ["README.md", "empty.md", "same.md", "words.md"]
        self.write("empty.md", b"")
        self.write("same.md", b"# Example\n")
        self.write("words.md", b"first line\n" * 20000 + b"no trailing newline")
        self.write("PUBLIC.sha256", b"".join(self.digest(p) for p in paths))
        self.git("add", ".")
        self.write("words.md", b"unstaged")
        self.check(True)
        self.git("add", "words.md")
        self.check(False)

    def test_unreviewed_edits_even_without_recognizable_patterns(self):
        for change in (b"Canary", b"12.34", b"New note"):
            with self.subTest(change=change):
                self.write("README.md", change)
                self.git("add", "README.md")
                self.write("README.md", b"# Example\n")
                self.check(False)  # A clean working copy can hide staged data.

    def test_unlisted_file_and_link(self):
        self.write("Canary.py", b"")
        self.git("add", "Canary.py")
        self.check(False)
        self.git("rm", "-qf", "Canary.py")
        (self.root / "link.py").symlink_to("README.md")
        self.git("add", "link.py")
        self.check(False)

    def test_markers_even_with_updated_digest(self):
        for line in (b"Canary Excavation " + b"Ltd.", b"Town " + b"of Canary", b"RFP-" + b"2026-1234",
                     b"Tender No. " + b"2026-041", b"RFP No. " + b"12345",
                     b"Canary Construction " + b"Limited to supply", b"Canary Paving " + b"Co",
                     b"| Item " + b"| Unit price |", b"Canary Paving " + b"Co.", b"| Trade " + b"| Rate |",
                     b"Canary" + b"@example.invalid", b"trade," + b"rate\nCanary,80.00"):
            with self.subTest(line=line):
                self.write("README.md", line)
                self.write("PUBLIC.sha256", self.digest("README.md"))
                self.git("add", ".")
                self.check(False)

    def test_opaque_data_even_with_new_digest(self):
        for path in ("rates.csv", "Plan.pdf", "export.db", "secrets.json",
                     "tests/record_examples.json", "tests/progress_examples.json", "tests/identity_examples.json",
                     "tests/room_examples.json", "tests/part_examples.json", "tests/pricing_examples.json",
                     "tests/book_examples.json", "tests/book_combined_examples.json",
                     "tests/measure_examples.json", "tests/score_examples.json",
                     "other.sql", "other.mjs"):
            with self.subTest(path=path):
                (self.root / path).parent.mkdir(exist_ok=True)
                self.write(path, b"Canary")
                self.write("PUBLIC.sha256", self.digest("README.md") + self.digest(path))
                self.git("add", ".")
                self.check(False)
                self.git("rm", "-qf", path)

    def test_listed_rules_files_only(self):
        for path, ok in (("rules/lump_sum_parts.json", True), ("rules/standard_items.json", True),
                         ("rules/other.json", False)):
            with self.subTest(path=path):
                (self.root / "rules").mkdir(exist_ok=True)  # git rm drops the emptied folder.
                self.write(path, b'{"parts": []}\n')
                self.write("PUBLIC.sha256", self.digest("README.md") + self.digest(path))
                self.git("add", ".")
                self.check(ok)
                self.git("rm", "-qf", path)

    def test_unexpected_manifest_contents(self):
        for extra in (b"# Canary\n", self.digest("README.md"), b"\n"):
            self.write("PUBLIC.sha256", self.digest("README.md") + extra)
            self.git("add", ".")
            self.check(False)

    def test_plain_description(self):
        self.write("README.md", b"The example is limited to CAD.")
        self.write("PUBLIC.sha256", self.digest("README.md"))
        self.git("add", ".")
        self.check(True)
