#!/usr/bin/env python3
"""Typed edges mirrored as body links in RKC (planning-board #369). Synthetic data only."""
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
import okf_edges as e  # noqa: E402
import rkc_common as c  # noqa: E402
import rkc_pack  # noqa: E402

FOLDERS = {"Claim": "claims", "Evidence": "evidence", "Finding": "findings"}


class EdgeMirror(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        (self.root / "research").mkdir()

    def tearDown(self):
        shutil.rmtree(self.root)

    def node(self, typ, nid, links=(), key="target", body=None):
        path = self.root / "research" / FOLDERS[typ] / f"{nid}.md"
        fm = {"type": typ, "id": nid, "title": nid, "status": "draft",
              "links": [{"rel": rel, key: tgt} for rel, tgt in links]}
        c.write_okf(path, fm, body or f"# {nid}\n")
        return path

    def build(self):
        self.node("Evidence", "evidence.x.1")
        self.node("Evidence", "evidence.x.2")
        self.node("Claim", "claim.x.1", [("evidenced_by", "evidence.x.1"), ("evidenced_by", "evidence.x.2")])
        self.node("Claim", "claim.x.2", [("evidenced_by", "evidence.x.2")], key="to")
        return self.node("Finding", "finding.x.1", [("asserts", "claim.x.1"), ("asserts", "claim.x.2")])

    def test_writer_emits_target_and_to(self):
        path = self.node("Claim", "claim.x.9", [("evidenced_by", "evidence.x.1")])
        fm, _ = c.parse_okf(path)
        self.assertEqual(fm["links"], [{"rel": "evidenced_by", "target": "evidence.x.1", "to": "evidence.x.1"}])

    def test_okf_only_reader_reaches_every_edge_after_mirror(self):
        self.build()
        report = c.mirror_edges(self.root)
        self.assertEqual(report["unresolved"], 0)
        self.assertEqual(len(report["changed"]), 3)
        by_id = {fm["id"]: "/" + p.relative_to(self.root).as_posix() for p, fm, _ in c.iter_okf(self.root)}
        for path, fm, body in c.iter_okf(self.root):
            rel = "/" + path.relative_to(self.root).as_posix()
            wanted = {by_id[c.link_target(link)] for link in fm.get("links") or []}
            self.assertLessEqual(wanted, e.body_link_targets(body, rel), rel)
        self.assertEqual(c.mirror_edges(self.root)["changed"], [])

    def test_rewrite_keeps_mirror_and_generated_at(self):
        self.build()
        c.mirror_edges(self.root)
        path = self.root / "research" / "claims" / "claim.x.1.md"
        before = path.read_text()
        time.sleep(1.1)
        self.node("Claim", "claim.x.1", [("evidenced_by", "evidence.x.1"), ("evidenced_by", "evidence.x.2")])
        self.assertEqual(path.read_text(), before)

    def test_pack_and_recall_read_the_to_key(self):
        self.build()
        nodes, out, inbound = rkc_pack.load_graph(self.root)
        self.assertIn(("evidenced_by", "evidence.x.2"), [(r, t) for r, t, _ in out["claim.x.2"]])

    def test_validate_mirror_flag_and_edges_cli(self):
        self.build()
        cmd = [sys.executable, str(ROOT / "scripts" / "rkc_validate.py"), "--root", str(self.root), "--mirror"]
        self.assertIn("without a body link", subprocess.run(cmd, capture_output=True, text=True).stdout)
        check = [sys.executable, str(ROOT / "scripts" / "rkc_edges.py"), "--root", str(self.root)]
        self.assertEqual(subprocess.run([*check, "--check"], capture_output=True).returncode, 1)
        out = subprocess.run(check, capture_output=True, text=True, check=True)
        self.assertEqual(len(json.loads(out.stdout)["changed"]), 3)
        self.assertEqual(subprocess.run([*check, "--check"], capture_output=True).returncode, 0)
        self.assertNotIn("without a body link", subprocess.run(cmd, capture_output=True, text=True).stdout)


if __name__ == "__main__":
    unittest.main()
