#!/usr/bin/env python3
"""Opt-in derived ranking in RKC packs (planning-board #370). Synthetic data only."""
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import rkc_common as c
import rkc_pack

FOLDERS = {"Claim": "claims", "Evidence": "evidence", "Finding": "findings"}


class DerivedRank(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.old = os.environ.pop("OKF_RANK", None)

    def tearDown(self):
        shutil.rmtree(self.root)
        os.environ.pop("OKF_RANK", None)
        if self.old is not None:
            os.environ["OKF_RANK"] = self.old

    def node(self, typ, nid, links=(), **extra):
        path = self.root / "research" / FOLDERS[typ] / f"{nid}.md"
        fm = {"type": typ, "id": nid, "title": nid, "status": "draft",
              "links": [{"rel": rel, "target": tgt} for rel, tgt in links], **extra}
        c.write_okf(path, fm, f"# {nid}\n")

    def build(self):
        # claim.a asserts high confidence but is stale and contradicted;
        # claim.b is lower confidence, fresh, and supported twice.
        self.node("Claim", "claim.a", confidence=0.95, stale_after="2020-01-01T00:00:00Z")
        self.node("Claim", "claim.b", confidence=0.5)
        self.node("Evidence", "evidence.1", [("supports", "claim.b")])
        self.node("Evidence", "evidence.2", [("supports", "claim.b"), ("contradicts", "claim.a")])
        self.node("Finding", "finding.root", [("asserts", "claim.a"), ("asserts", "claim.b")])

    def order(self):
        res = rkc_pack.pack(self.root, "finding.root", max_hops=1, max_nodes=20)
        return res, [n["id"] for n in res["nodes"]]

    def test_default_keeps_asserted_order(self):
        self.build()
        res, ids = self.order()
        self.assertEqual(res["rank"], "asserted")
        self.assertLess(ids.index("claim.a"), ids.index("claim.b"))

    def test_derived_prefers_fresh_supported(self):
        self.build()
        os.environ["OKF_RANK"] = "derived"
        res, ids = self.order()
        self.assertEqual(res["rank"], "derived")
        self.assertEqual(ids[0], "finding.root")
        self.assertLess(ids.index("claim.b"), ids.index("claim.a"))

    def test_derived_keeps_bound(self):
        self.build()
        os.environ["OKF_RANK"] = "derived"
        res = rkc_pack.pack(self.root, "finding.root", max_hops=1, max_nodes=2)
        self.assertEqual(len(res["nodes"]), 2)
        self.assertTrue(res["truncated"])


if __name__ == "__main__":
    unittest.main()
