#!/usr/bin/env python3
"""OKF v0.3 lifecycle in RKC (planning-board #366). Synthetic data only."""
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import rkc_common as c  # noqa: E402
import rkc_pack  # noqa: E402
import rkc_validate  # noqa: E402


class Lifecycle(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        (self.root / "research" / "claims").mkdir(parents=True)

    def tearDown(self):
        shutil.rmtree(self.root)

    def write(self, nid, status, **extra):
        path = self.root / "research" / "claims" / f"{nid}.md"
        c.write_okf(path, {"type": "Claim", "id": nid, "title": nid, "status": status, **extra}, f"# {nid}\n")
        return path

    def test_review_words_move_to_x_rkc_review(self):
        for word, okf in (("accepted", "stable"), ("reviewed", "stable"), ("rejected", "deprecated"),
                          ("superseded", "deprecated"), ("draft", "draft")):
            fm, _ = c.parse_okf(self.write(f"claim.x.{word}", word))
            self.assertEqual(fm["status"], okf, word)
            self.assertEqual(c.review_state(fm), word)
            self.assertEqual(fm.get(c.REVIEW_KEY), None if word == "draft" else word)

    def test_protection_survives_the_move(self):
        fm, _ = c.parse_okf(self.write("claim.x.1", "accepted"))
        self.assertTrue(c.is_protected(fm))
        self.assertTrue(c.is_protected({"status": "reviewed"}))  # unmigrated node
        self.assertFalse(c.is_protected({"status": "stable"}))

    def test_back_to_draft_clears_the_review_word(self):
        path = self.write("claim.x.2", "reviewed")
        fm, body = c.parse_okf(path)
        fm["status"] = "draft"
        c.write_okf(path, fm, body)
        fm, _ = c.parse_okf(path)
        self.assertEqual((fm["status"], c.review_state(fm)), ("draft", "draft"))

    def test_pack_reports_the_review_word_and_ranks_by_it(self):
        self.write("claim.x.a", "accepted")
        self.write("claim.x.d", "draft")
        nodes, _, _ = rkc_pack.load_graph(self.root)
        ranked = sorted(nodes.values(), key=rkc_pack.sort_key)
        self.assertEqual([n["id"] for n in ranked], ["claim.x.a", "claim.x.d"])

    def test_validate_checks_superseded_by(self):
        self.write("claim.x.old", "superseded", superseded_by="/research/claims/claim.x.missing.md")
        errs = rkc_validate.validate(self.root)
        self.assertTrue(any("superseded_by does not resolve" in e for e in errs), errs)
        self.write("claim.x.new", "draft")
        self.write("claim.x.old", "superseded", superseded_by="/research/claims/claim.x.new.md")
        errs = rkc_validate.validate(self.root)
        self.assertFalse(any("superseded_by" in e or "invalid status" in e for e in errs), errs)


if __name__ == "__main__":
    unittest.main()
