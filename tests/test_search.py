#!/usr/bin/env python3
"""rkc_search: whole-word AND seeds ranked by whole-tree BM25, type filter, limit, json."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPTS = REPO / "scripts"
sys.path.insert(0, str(SCRIPTS))

from rkc_search import find_rg, main, search  # noqa: E402

SAMPLE = REPO / "sample-knowledge"
FIND = "finding.loop-policy.01J8X000000000000000000005"
QID = "question.loop-policy.01J8X000000000000000000004"
SUBJ = "subject.loop-policy.01J8X000000000000000000001"


class ExactFormTests(unittest.TestCase):
    """#406 lab score (L4): a query word that occurs as written in the tree is
    matched as written, so "tooling" no longer matches every "tool" page."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        d = self.tmp / "research" / "claims"
        d.mkdir(parents=True)
        pages = {"c1": ("Tooling audit", "The tooling budget doubled."),
                 "c2": ("Tool choice", "Pick one tool per team."),
                 "c3": ("Tools list", "Tools we reviewed.")}
        for cid, (title, body) in pages.items():
            (d / f"{cid}.md").write_text(
                f"---\ntype: Claim\nid: claim.{cid}\ntitle: {title}\n---\n\n{body}\n", encoding="utf-8")

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmp, True)

    def ids(self, q):
        return [r["id"] for r in search(self.tmp, q, use_rg=False, limit=10)[0]]

    def test_exact_word_matches_as_written(self):
        self.assertEqual(self.ids("tooling"), ["claim.c1"])

    def test_word_absent_as_written_still_stems(self):
        # "tool" is not shortened by the stemmer, so it keeps matching every form.
        self.assertEqual(sorted(self.ids("tool")), ["claim.c1", "claim.c2", "claim.c3"])


class SearchUnitTests(unittest.TestCase):
    def test_and_terms_hit_finding(self):
        results, engine = search(SAMPLE, "false civic alerts", use_rg=False, limit=5)
        self.assertEqual(engine, "scan")
        ids = {r["id"] for r in results}
        self.assertIn(FIND, ids)
        self.assertTrue(all(r["score"] > 0 for r in results))

    def test_type_filter_finding_only(self):
        results, _engine = search(
            SAMPLE, "lumenfield", types=["Finding"], use_rg=False, limit=5
        )
        self.assertTrue(results)
        self.assertTrue(all(r["type"] == "Finding" for r in results))

    def test_finding_seed_in_top_three(self):
        # BM25 (#406) ranks by content, not by a title-weighted count, so the
        # ResearchQuestion that repeats the words can outrank the Finding. The
        # seed type order (SEED_RANK) still breaks exact ties.
        results, _engine = search(SAMPLE, "false civic alerts", use_rg=False, limit=5)
        types = [r["type"] for r in results]
        self.assertIn("Finding", types[:3])

    def test_limit(self):
        results, _engine = search(SAMPLE, "lumenfield", use_rg=False, limit=2)
        self.assertLessEqual(len(results), 2)

    def test_empty_query(self):
        results, engine = search(SAMPLE, "   ", use_rg=False)
        self.assertEqual(results, [])
        self.assertEqual(engine, "scan")

    def test_unknown_terms(self):
        results, _engine = search(SAMPLE, "xyzzy-no-such-token", use_rg=False)
        self.assertEqual(results, [])

    def test_rejects_pkc_question_type(self):
        results, _engine = search(
            SAMPLE, "false-alert", types=["Question"], use_rg=False
        )
        self.assertEqual(results, [])


class SearchCliTests(unittest.TestCase):
    def test_json_shape(self):
        rc = main(
            [
                "false-alert",
                "--root",
                str(SAMPLE),
                "--engine",
                "scan",
                "--limit",
                "5",
                "--json",
            ]
        )
        self.assertEqual(rc, 0)

    def test_json_payload(self):
        proc = subprocess.run(
            [
                sys.executable,
                str(SCRIPTS / "rkc_search.py"),
                "false civic alerts",
                "--root",
                str(SAMPLE),
                "--engine",
                "scan",
                "--type",
                "ResearchQuestion,Finding",
                "--json",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["query"], "false civic alerts")
        self.assertEqual(data["engine"], "scan")
        self.assertLessEqual(data["count"], 5)
        types = {r["type"] for r in data["results"]}
        self.assertTrue(types <= {"ResearchQuestion", "Finding"})
        self.assertTrue({QID, FIND} & {r["id"] for r in data["results"]})

    def test_rejects_question_alias(self):
        proc = subprocess.run(
            [
                sys.executable,
                str(SCRIPTS / "rkc_search.py"),
                "loop-policy",
                "--root",
                str(SAMPLE),
                "--type",
                "Question",
                "--json",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 2)
        self.assertIn("ResearchQuestion", proc.stderr)

    def test_pack_summary_cli(self):
        proc = subprocess.run(
            [
                sys.executable,
                str(SCRIPTS / "rkc_pack.py"),
                SUBJ,
                "--root",
                str(SAMPLE),
                "--summary",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("## Pack summary", proc.stdout)
        self.assertIn("hops=2", proc.stdout)
        self.assertIn("Finding=", proc.stdout)
        self.assertNotIn('"packer_version"', proc.stdout)


class SearchIsolationTests(unittest.TestCase):
    def test_does_not_write(self):
        tmp = Path(tempfile.mkdtemp())
        # search is read-only; a missing tree just yields no hits
        results, _engine = search(tmp, "loop-policy", use_rg=False)
        self.assertEqual(results, [])
        self.assertEqual(list(tmp.iterdir()), [])


FAKE_RG = REPO / "tests" / "fixtures" / "fake_rg.py"
RG_VARS = ("RKC_RG_PATH", "OKF_RG_PATH", "SECOND_BRAIN_RG_PATH")


class SearchEngineParityTests(unittest.TestCase):
    """The rg rung is the production default when ripgrep is present. It must
    return exactly what the scan rung returns, and it must be testable without
    a real ripgrep on PATH."""

    def setUp(self):
        self._saved = {k: os.environ.get(k) for k in RG_VARS}
        for k in RG_VARS:
            os.environ.pop(k, None)
        FAKE_RG.chmod(0o755)
        os.environ["RKC_RG_PATH"] = str(FAKE_RG)

    def tearDown(self):
        for k, v in self._saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def test_find_rg_honors_override(self):
        self.assertEqual(Path(find_rg()).resolve(), FAKE_RG.resolve())

    def test_find_rg_fails_closed_on_unusable_override(self):
        # Set-but-unusable disables rg; it must not fall through to PATH.
        os.environ["RKC_RG_PATH"] = "/definitely/not/a/real/rg-binary"
        self.assertIsNone(find_rg())

    def test_rg_matches_scan(self):
        # rg only lists files; the AND, the type filter, and every score are
        # computed in Python for both rungs.
        for q in ("loop-policy", "false civic alerts", "lumenfield", "detector loop"):
            with self.subTest(q=q):
                scan, scan_engine = search(SAMPLE, q, use_rg=False, limit=25)
                accel, rg_engine = search(SAMPLE, q, use_rg=True, limit=25)
                self.assertEqual((scan_engine, rg_engine), ("scan", "rg"))
                self.assertEqual([h["path"] for h in accel], [h["path"] for h in scan])
                self.assertEqual([h["score"] for h in accel], [h["score"] for h in scan])

    def test_titleless_stem_match_is_invisible_on_both_engines(self):
        # Filenames are not content. A node with no `title` whose filename
        # matched the query used to be a scan hit but never an rg hit.
        tmp = Path(tempfile.mkdtemp())
        d = tmp / "research" / "findings"
        d.mkdir(parents=True)
        (d / "zebra-note.md").write_text(
            "---\ntype: Finding\nid: finding.other.001\ndescription: nothing relevant\nstatus: draft\n---\n\nbody about giraffes\n",
            encoding="utf-8",
        )
        (d / "hit.md").write_text(
            "---\ntype: Finding\nid: finding.other.002\ntitle: Zebra crossing\nstatus: draft\n---\n\nplain\n",
            encoding="utf-8",
        )
        scan, _ = search(tmp, "zebra", use_rg=False)
        accel, engine = search(tmp, "zebra", use_rg=True)
        self.assertEqual(engine, "rg")
        self.assertEqual([h["path"] for h in scan], ["/research/findings/hit.md"])
        self.assertEqual([h["path"] for h in accel], [h["path"] for h in scan])
        self.assertEqual([h["score"] for h in accel], [h["score"] for h in scan])

    def test_symlinked_root_agrees_across_engines(self):
        # Issue #35. rg prints resolved paths. An unresolved root did not
        # match them, so _rel fell through to a full absolute path and the
        # two engines disagreed. /var -> /private/var on macOS does this to
        # every tempfile root; a symlinked checkout or bind mount is the same
        # shape on Linux, which is why CI never saw it.
        real = Path(tempfile.mkdtemp())
        d = real / "research" / "findings"
        d.mkdir(parents=True)
        (d / "hit.md").write_text(
            "---\ntype: Finding\nid: finding.other.003\ntitle: Zebra crossing\nstatus: draft\n---\n\nplain\n",
            encoding="utf-8",
        )
        link = Path(tempfile.mkdtemp()) / "via-symlink"
        link.symlink_to(real, target_is_directory=True)

        scan, _ = search(link, "zebra", use_rg=False)
        accel, engine = search(link, "zebra", use_rg=True)
        self.assertEqual(engine, "rg")
        self.assertEqual([h["path"] for h in scan], ["/research/findings/hit.md"])
        self.assertEqual([h["path"] for h in accel], [h["path"] for h in scan])

    def test_scan_parses_each_file_once(self):
        import rkc_common
        import rkc_search

        calls = {"n": 0}
        real = rkc_common.parse_okf

        def counting(path):
            calls["n"] += 1
            return real(path)

        rkc_common.parse_okf = counting
        rkc_search.parse_okf = counting
        try:
            n_files = sum(1 for _ in rkc_common.iter_okf(SAMPLE))
            calls["n"] = 0
            search(SAMPLE, "loop-policy", use_rg=False)
            self.assertEqual(calls["n"], n_files)
        finally:
            rkc_common.parse_okf = real
            rkc_search.parse_okf = real


class WholeWordStatsTests(unittest.TestCase):
    """#406: whole words, stop words, whole-tree statistics, trust keys inert."""

    def _tree(self, trust: str) -> Path:
        tmp = Path(tempfile.mkdtemp())
        d = tmp / "research" / "findings"
        d.mkdir(parents=True)
        rows = {
            "a": ("Retry budget", "Keep the retry budget at three calls."),
            "b": ("Catalog sync", "Sync the catalog and dialog strings nightly."),
            "c": ("Retry policy", "Retry budget, retry budget, retry with backoff."),
        }
        for slug, (title, body) in rows.items():
            (d / f"{slug}.md").write_text(
                f"---\ntype: Finding\nid: finding.x.{slug}\ntitle: {title}\n{trust}---\n\n{body}\n",
                encoding="utf-8",
            )
        return tmp

    def test_substrings_and_stop_words_match_nothing(self):
        t = self._tree("verified: false\nstatus: draft\n")
        for q in ("log", "if the", "verified", "draft"):
            self.assertEqual(search(t, q, use_rg=False)[0], [], q)

    def test_trust_frontmatter_is_inert(self):
        old = self._tree("verified: false\ngenerated: true\nstatus: draft\n")
        new = self._tree("generated:\n  by: rkc/ingest\n  at: 2026-12-08T00:00:00Z\nstatus: stable\n")
        for q in ("what if the retry budget changes", "retry budget"):
            a, _ = search(old, q, use_rg=False)
            b, _ = search(new, q, use_rg=False)
            self.assertEqual([(h["path"], h["score"]) for h in a], [(h["path"], h["score"]) for h in b], q)

    def test_type_filter_does_not_change_scores(self):
        t = self._tree("")
        all_, _ = search(t, "retry budget", use_rg=False)
        only, _ = search(t, "retry budget", types=["Finding"], use_rg=False)
        self.assertEqual([(h["path"], h["score"]) for h in all_], [(h["path"], h["score"]) for h in only])


class StemmingWholeWordTests(unittest.TestCase):
    """Porter2 stemming on index and query; "if" never matches notify/diff."""

    PAIRS = [("table", "tables"), ("pipeline", "pipelines"), ("class", "classes"),
             ("process", "processes"), ("create", "created"), ("query", "queries"),
             ("source", "sources"), ("release", "released"), ("use", "used"),
             ("run", "running"), ("status", "statuses"), ("schedule", "scheduled")]

    def test_frozen_porter2_stems(self):
        import okf_stem
        frozen = {"queries": "queri", "query": "queri", "released": "releas", "tables": "tabl",
                  "classes": "class", "processes": "process", "created": "creat", "used": "use",
                  "running": "run", "notify": "notifi", "diff": "diff", "logging": "log"}
        for word, want in frozen.items():
            self.assertEqual(okf_stem.stem(word), want, word)

    def test_inflections_share_one_token(self):
        from rkc_common import word_tokens
        for a, b in self.PAIRS:
            self.assertEqual(word_tokens(a), word_tokens(b), (a, b))
        # identifiers stay whole next to their stemmed parts
        toks = word_tokens("anthropics/skills v0.15.51 agent-skills")
        for t in ("anthropics/skills", "v0.15.51", "agent-skills", "skill", "agent"):
            self.assertIn(t, toks, t)

    def _tree(self) -> Path:
        tmp = Path(tempfile.mkdtemp())
        d = tmp / "research" / "findings"
        d.mkdir(parents=True)
        rows = {"a": ("Notifier", "We notify owners and diff the tables nightly."),
                "b": ("Gate", "Run the gate if the pipeline was created.")}
        for slug, (title, body) in rows.items():
            (d / f"{slug}.md").write_text(
                f"---\ntype: Finding\nid: finding.x.{slug}\ntitle: {title}\n---\n\n{body}\n", encoding="utf-8")
        return tmp

    def test_if_never_matches_notify_or_diff(self):
        t = self._tree()
        for q in ("if", "ie", "tif"):
            self.assertEqual(search(t, q, use_rg=False)[0], [], q)

    def test_search_matches_inflected_forms(self):
        t = self._tree()
        self.assertEqual([h["path"] for h in search(t, "table", use_rg=False)[0]], ["/research/findings/a.md"])
        self.assertEqual([h["path"] for h in search(t, "pipelines", use_rg=False)[0]], ["/research/findings/b.md"])


if __name__ == "__main__":
    unittest.main()
