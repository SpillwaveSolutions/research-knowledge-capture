#!/usr/bin/env python3
"""Tests for okf_conformance.py. Synthetic bundles only."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOOL = HERE / "okf_conformance.py"

GOOD = '---\ntype: Note\ntitle: "Good note"\n---\n\n# Good note\n'
BAD = "---\ntype: Note\ntitle: Grok Bot: Broken\n---\n\n# Broken\n"
ROOT = '---\nokf_version: "0.3"\ntitle: "Test bundle"\n---\n\n# Test bundle\n'


def run(*args, cwd):
    return subprocess.run([sys.executable, str(TOOL), *args], capture_output=True, text=True, cwd=cwd)


class ConformanceTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.bundle = self.dir / "bundle"
        self.bundle.mkdir()
        (self.bundle / "index.md").write_text(ROOT)
        (self.bundle / "good.md").write_text(GOOD)
        self.baseline = self.dir / "baseline.json"

    def tearDown(self):
        self.tmp.cleanup()

    def test_clean_bundle_passes(self):
        run("bundle", "--baseline", str(self.baseline), "--update", cwd=self.dir)
        r = run("bundle", "--baseline", str(self.baseline), cwd=self.dir)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_new_error_fails_and_baselined_error_passes(self):
        run("bundle", "--baseline", str(self.baseline), "--update", cwd=self.dir)
        (self.bundle / "bad.md").write_text(BAD)
        r = run("bundle", "--baseline", str(self.baseline), cwd=self.dir)
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("new error in bundle: bad.md E002", r.stdout)
        run("bundle", "--baseline", str(self.baseline), "--update", cwd=self.dir)
        data = json.loads(self.baseline.read_text())
        self.assertIn("bad.md E002", data["bundles"]["bundle"]["errors"])
        r = run("bundle", "--baseline", str(self.baseline), cwd=self.dir)
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_fixed_finding_is_reported(self):
        (self.bundle / "bad.md").write_text(BAD)
        run("bundle", "--baseline", str(self.baseline), "--update", cwd=self.dir)
        (self.bundle / "bad.md").write_text(GOOD)
        r = run("bundle", "--baseline", str(self.baseline), cwd=self.dir)
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("fixed in bundle: bad.md E002", r.stdout)

    def test_file_mode_blocks_only_the_touched_file(self):
        (self.bundle / "bad.md").write_text(BAD)
        r = run("bundle", "--file", str(self.bundle / "good.md"), cwd=self.dir)
        self.assertEqual(r.returncode, 0, r.stdout)
        r = run("bundle", "--file", str(self.bundle / "bad.md"), cwd=self.dir)
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("E002", r.stdout)
        r = run("bundle", "--file", str(self.bundle / "bad.md"), "--report-only", cwd=self.dir)
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("E002", r.stdout)

    def test_file_mode_honors_the_baseline(self):
        (self.bundle / "bad.md").write_text(BAD)
        run("bundle", "--baseline", str(self.baseline), "--update", cwd=self.dir)
        r = run("bundle", "--file", str(self.bundle / "bad.md"), "--baseline", str(self.baseline), cwd=self.dir)
        self.assertEqual(r.returncode, 0, r.stdout)
        (self.bundle / "worse.md").write_text(BAD)
        r = run("bundle", "--file", str(self.bundle / "worse.md"), "--baseline", str(self.baseline), cwd=self.dir)
        self.assertEqual(r.returncode, 1, r.stdout)

    def test_vendored_validator_is_the_pinned_copy(self):
        import hashlib

        digest = hashlib.sha256((HERE / "validate.py").read_bytes()).hexdigest()
        self.assertEqual(digest, "7f92df7d6a2118a5b7e5c388aa97de48f6ad31b942abc9e2fc7d344830661f49")


if __name__ == "__main__":
    unittest.main()
