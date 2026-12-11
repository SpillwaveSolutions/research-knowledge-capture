#!/usr/bin/env python3
"""planning-board #406 IF-reference probe: a ticket reference (IF-123) is one
token matched whole; its letter part is not dropped as the stop word "if" and
its number alone is not evidence (PR-123, "if 123 rows")."""
from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

from rkc_common import word_tokens  # noqa: E402

PAGES = {
    "if-ref": ("Payment retry rollout for IF-123", "IF-123 raises the payment gateway retry timeout from 5 to 15 seconds."),
    "if-word": ("Gateway fallback rule", "Retry the payment gateway call if it times out, and stop if it fails three times."),
    "if-substr": ("Notify verified users of config diff", "Notify verified users when the configuration diff is ready. Specify the identifier."),
    "if-near-id": ("Refund export IF-1234", "IF-1234 adds a nightly refund export. It does not touch payment retries."),
    "other-ref": ("Docs fix PR-123", "PR-123 fixes a typo in the README."),
    "if-split": ("Batch row check", "Reject the batch if 123 rows or more fail validation."),
}


class ReferenceTokenUnit(unittest.TestCase):
    def test_reference_is_one_token(self):
        self.assertEqual(word_tokens("IF-123"), ["if-123"])
        self.assertNotIn("123", word_tokens("What does IF-123 change?"))
        self.assertNotIn("if-123", word_tokens("IF-1234 and PR-123"))
        self.assertIn("agent-skills", word_tokens("agent-skills"))  # other identifiers unchanged
        self.assertIn("agent", word_tokens("agent-skills"))


class ReferenceSections(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.d = self.tmp / "knowledge"
        shutil.copytree(REPO / "sample-knowledge", self.d)
        text = "# Probe research dump\n\n" + "\n\n".join(f"## {t}\n\n{b}" for t, b in PAGES.values()) + "\n"
        h = hashlib.sha256(text.encode()).hexdigest()
        a = self.d / "research/source-assets" / h
        a.mkdir(parents=True)
        (a / "original.md").write_text(text)
        (self.d / "research/sources" / f"source.probe.{h[:8]}.md").write_text(
            f"---\ntype: SourceDocument\nid: source.probe.{h[:8]}\ntitle: Probe Payments Report\nstatus: stable\n"
            f"vendor: probe\nsource_kind: deep_research\nsource_hash: \"sha256:{h}\"\n"
            f"asset_path: research/source-assets/{h}/original.md\nx-rkc-review: accepted\n---\n\nProbe dump.\n")

    def sections(self, q):
        p = subprocess.run([sys.executable, str(REPO / "scripts/rkc_sections.py"), q, "--root", str(self.d), "--json"],
                           capture_output=True, text=True, check=True)
        j = json.loads(p.stdout)
        secs = j.get("sections", j.get("results", j if isinstance(j, list) else []))
        out = []
        for s in secs:
            blob = json.dumps(s)
            out.append(next((pid for pid, (t, _b) in PAGES.items() if t in blob), "other"))
        return out

    def test_reference_found_first_and_matched_whole(self):
        for q in ("IF-123", "What does IF-123 change?", "IF-123 payment retry timeout"):
            got = self.sections(q)
            self.assertTrue(got and got[0] == "if-ref", (q, got))
        got = self.sections("IF-123")
        for bad in ("other-ref", "if-split", "if-near-id", "if-word", "if-substr"):
            self.assertNotIn(bad, got)

    def test_plain_if_and_absent_reference_return_nothing_from_probe(self):
        for q in ("if", "IF-999"):
            got = [x for x in self.sections(q) if x != "other"]
            self.assertEqual(got, [], q)


if __name__ == "__main__":
    unittest.main()
