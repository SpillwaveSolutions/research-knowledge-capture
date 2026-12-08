#!/usr/bin/env python3
"""OKF v0.3 trust shapes in RKC (planning-board #365). Synthetic data only."""
import json
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import rkc_common as c  # noqa: E402


class TrustShapes(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.path = self.tmp / "claim.md"

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def legacy(self, **kw):
        fm = {"type": "Claim", "id": "claim.x.1", "title": "T", "status": "draft", "verified": False,
              "generated": True, "author": c.ACTOR, "timestamp": c._now_iso()}
        fm.update(kw)
        return fm

    def test_writer_stores_generated_not_booleans(self):
        c.write_okf(self.path, self.legacy(), "# T\n")
        fm, _ = c.parse_okf(self.path)
        self.assertEqual(set(fm["generated"]), {"by", "at"})
        self.assertEqual(fm["generated"]["by"], c.ACTOR)
        for key in ("verified", "author", "timestamp"):
            self.assertNotIn(key, fm)
        self.assertEqual(c.trust_tier(fm), "unverified")

    def test_same_meaning_keeps_generated_at_and_reviews(self):
        c.write_okf(self.path, self.legacy(), "# T\n")
        fm, body = c.parse_okf(self.path)
        fm["verified"] = [{"by": "human:someone", "at": fm["generated"]["at"]}]
        c.write_okf(self.path, fm, body)
        time.sleep(1.1)
        c.write_okf(self.path, self.legacy(), "# T\n")  # re-ingest, same content
        again, _ = c.parse_okf(self.path)
        self.assertEqual(again["generated"]["at"], fm["generated"]["at"])
        self.assertEqual(c.trust_tier(again), "human-reviewed")
        time.sleep(1.1)
        c.write_okf(self.path, self.legacy(title="T2"), "# T2\n")  # meaning changed
        changed, _ = c.parse_okf(self.path)
        self.assertNotEqual(changed["generated"]["at"], fm["generated"]["at"])
        self.assertEqual(len(changed["verified"]), 1, "the old review stays as history")
        self.assertEqual(c.trust_tier(changed), "unverified")

    def test_legacy_verified_true_is_machine_event(self):
        c.write_okf(self.path, self.legacy(verified=True), "# T\n")
        fm, _ = c.parse_okf(self.path)
        self.assertEqual(fm["verified"][0]["by"], c.MIGRATION_ACTOR)
        self.assertEqual(c.trust_tier(fm), "machine-confirmed")

    def test_protection_follows_events(self):
        self.assertTrue(c.is_protected({"verified": True}))
        self.assertTrue(c.is_protected({"verified": [{"by": "x/y", "at": "2026-01-01"}]}))
        self.assertFalse(c.is_protected({"verified": []}))
        self.assertTrue(c.is_protected({"status": "accepted"}))

    def test_pack_reports_tier(self):
        out = subprocess.run([sys.executable, str(ROOT / "scripts" / "rkc_pack.py"),
                              "subject.loop-policy.01J8X000000000000000000001", "--root", str(ROOT / "sample-knowledge")],
                             capture_output=True, text=True, check=True)
        nodes = {n["id"]: n for n in json.loads(out.stdout)["nodes"]}
        self.assertEqual(nodes["claim.loop-policy.01J8X000000000000000000006"]["trust"], "machine-confirmed")


if __name__ == "__main__":
    unittest.main()
