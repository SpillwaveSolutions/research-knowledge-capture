#!/usr/bin/env python3
"""rkc_sections: per-report section retrieval over archived dumps (0.3.0, 0.3.1).

Fixture reports are Northstar / Lumenfield fiction. Two reports disagree on
the weekly false-alert count, so a disagreement question must reach both.
"""
from __future__ import annotations

import hashlib
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

from rkc_sections import find_sections, load_sources, main, named_sources, strip_refs  # noqa: E402

LUMEN = """# Lumenfield civic loop review

## 1. Summary

The Lumenfield detector raised 14 false civic alerts per week in October.[^g1]
See the [council minutes](https://example.org/minutes) for the vote.

## 2. Detector tuning

Operators lowered the sensitivity to 0.72 after the autumn storms.

## Sources used in the report

- [lumenfield.example — detector notes](<https://example.org/detector>)
- [northstar.example — alerts](<https://example.org/alerts>)

[^g1]: Council dashboard, October 2026.
"""

NORTH = """# Northstar alert audit

## Findings

Northstar's audit counted 11 false civic alerts per week for the Lumenfield detector.
The audit used the September export.

## Method

Three analysts reviewed every alert by hand.
"""

OTHER = """# Harbor transit memo

## Ridership

Harbor ferries carried 2,400 riders a day in August.
"""

PROFILES = """# Claude field notes

## Overview

The Lumenfield detector firmware is reviewed below with the other stations.

## Station profiles

**Lumenfield detector: civic loop.** The detector watches the civic loop and
pages the night desk. It is the busiest station in the network by far.

The release train moves fast: commit `ab12cd3` landed on December 4 and
tagged the new firmware.

**Harbor gauge: tide watch.** The gauge reads tide height every minute.
"""


def _write_source(root: Path, slug: str, vendor: str, filename: str, title: str, text: str) -> None:
    digest = hashlib.sha256(text.encode()).hexdigest()
    asset = root / "research" / "source-assets" / digest / "original.md"
    asset.parent.mkdir(parents=True, exist_ok=True)
    asset.write_text(text, encoding="utf-8")
    src = root / "research" / "sources" / f"source.loop-policy.{slug}.md"
    src.parent.mkdir(parents=True, exist_ok=True)
    src.write_text(
        "---\n"
        "type: SourceDocument\n"
        f"id: source.loop-policy.{slug}\n"
        f"title: {title}\n"
        "status: proposed\n"
        f"vendor: {vendor}\n"
        "source_kind: deep_research\n"
        f"source_hash: sha256:{digest}\n"
        f"asset_path: research/source-assets/{digest}/original.md\n"
        f"original_filename: {filename}\n"
        "---\n\nArchived dump (fiction).\n",
        encoding="utf-8",
    )


class SectionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name).resolve()
        _write_source(self.root, "LUMEN", "gemini", "gemini.md", "Lumenfield review", LUMEN)
        _write_source(self.root, "NORTH", "grok", "grok-build.md", "Northstar audit", NORTH)
        _write_source(self.root, "HARBOR", "chatgpt", "chatgpt.md", "Harbor memo", OTHER)
        _write_source(self.root, "NOTES", "claude", "claude-research.md", "Field notes", PROFILES)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_strip_refs_keeps_line_count_and_drops_noise(self):
        out = strip_refs(LUMEN)
        self.assertEqual(len(out.split("\n")), len(LUMEN.split("\n")))
        self.assertNotIn("https://", out)
        self.assertNotIn("[^g1]", out)
        self.assertNotIn("detector notes", out)  # reference list is gone
        self.assertIn("lowered the sensitivity to 0.72", out)  # content after it stays

    def test_sections_cite_real_asset_lines(self):
        for src in load_sources(self.root):
            lines = (self.root / src.asset_path).read_text(encoding="utf-8").split("\n")
            for sec in src.sections:
                self.assertEqual(sec.text, "\n".join(lines[sec.start_line - 1:sec.end_line]).strip())

    def test_reference_section_is_not_returned(self):
        card = find_sections(self.root, "lumenfield detector notes alerts example", top_k=10)
        self.assertTrue(all("detector notes" not in r["text"] for r in card["results"]))

    def test_attribution_reads_only_the_named_report(self):
        card = find_sections(self.root, "How many false civic alerts per week, per Gemini?")
        self.assertEqual(card["mode"], "top-k")
        self.assertEqual(card["named"], ["source.loop-policy.LUMEN"])
        self.assertTrue(card["results"])
        self.assertTrue(all(r["source"] == "source.loop-policy.LUMEN" for r in card["results"]))
        self.assertIn("14 false civic alerts", card["results"][0]["text"])

    def test_two_named_reports_on_an_agree_question_read_both(self):
        card = find_sections(self.root, "Do Gemini and Grok Build agree on the weekly false alert count?")
        self.assertEqual(card["mode"], "per-report")
        self.assertEqual(set(card["named"]), {"source.loop-policy.LUMEN", "source.loop-policy.NORTH"})
        text = "\n".join(r["text"] for r in card["results"])
        self.assertIn("14 false civic alerts", text)
        self.assertIn("11 false civic alerts", text)
        self.assertTrue(all(r["source"] != "source.loop-policy.HARBOR" for r in card["results"]))

    def test_unnamed_disagreement_reads_every_report(self):
        card = find_sections(self.root, "How many false civic alerts per week, and do the reports agree?",
                             per_report=1)
        self.assertEqual(card["mode"], "per-report")
        by_src = {r["source"] for r in card["results"]}
        self.assertIn("source.loop-policy.LUMEN", by_src)
        self.assertIn("source.loop-policy.NORTH", by_src)
        self.assertLessEqual(len(card["results"]), 3)

    def test_named_source_needs_attribution(self):
        sources = load_sources(self.root)
        self.assertEqual(named_sources("What did Gemini's report say?", sources)[0].id, "source.loop-policy.LUMEN")
        self.assertEqual(named_sources("What is a gemini?", sources), [])

    def test_per_report_zero_turns_the_mode_off(self):
        card = find_sections(self.root, "Do the reports agree on false civic alerts?", per_report=0)
        self.assertEqual(card["mode"], "top-k")

    def test_cli_json(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = main(["Do Gemini and Grok Build agree on false alerts?", "--root", str(self.root), "--json"])
        self.assertEqual(rc, 0)
        data = json.loads(buf.getvalue())
        self.assertEqual(data["mode"], "per-report")
        self.assertTrue(all(":" in r["path"] for r in data["results"]))

    def test_section_keeps_its_block_subject_and_facet_breaks_ties(self):
        # 0.3.1: the commit paragraph never names Lumenfield, but its block's bold
        # lead-in does; the facet "commit" puts it ahead of the overview.
        q = "Do Claude Research and Gemini agree on the Lumenfield detector firmware commit?"
        card = find_sections(self.root, q, per_report=1, cap=120)
        notes = [r for r in card["results"] if r["source"] == "source.loop-policy.NOTES"]
        self.assertEqual(len(notes), 1)
        self.assertIn("ab12cd3", notes[0]["text"])
        old = find_sections(self.root, q, per_report=1, cap=120, anchor_ctx=False, facet=False)
        old_notes = [r for r in old["results"] if r["source"] == "source.loop-policy.NOTES"]
        self.assertNotIn("ab12cd3", old_notes[0]["text"])

    def test_exclude_skips_sections_already_read(self):
        q = "How many false civic alerts per week, per Gemini?"
        first = find_sections(self.root, q, top_k=1)
        seen = first["results"][0]["path"]
        again = find_sections(self.root, q, top_k=5, exclude={seen})
        self.assertTrue(all(r["path"] != seen for r in again["results"]))
        buf = io.StringIO()
        with redirect_stdout(buf):
            main([q, "--root", str(self.root), "--json", "--exclude", seen])
        self.assertTrue(all(r["path"] != seen for r in json.loads(buf.getvalue())["results"]))

    def test_sample_knowledge_runs(self):
        card = find_sections(REPO / "sample-knowledge", "false civic alerts")
        self.assertGreaterEqual(card["sources"], 1)
        self.assertTrue(card["results"])



class RootAndStatsTests(unittest.TestCase):
    """RKC#60 and #406."""

    def test_bad_root_errors_instead_of_reading_sample(self):
        import subprocess
        bad = Path(tempfile.mkdtemp())
        for script in ("rkc_sections.py", "rkc_search.py", "rkc_validate.py", "rkc_pack.py"):
            args = ["q"] if script in ("rkc_sections.py", "rkc_search.py") else (["x"] if script == "rkc_pack.py" else [])
            proc = subprocess.run([sys.executable, str(Path(__file__).resolve().parents[1] / "scripts" / script), *args,
                                   "--root", str(bad)], capture_output=True, text=True)
            self.assertEqual(proc.returncode, 1, (script, proc.stdout, proc.stderr))
            self.assertIn("knowledge root not found", proc.stderr, script)
            self.assertNotIn("sample-knowledge/research", proc.stdout, script)

    def test_knowledge_root_never_returns_sample(self):
        from rkc_common import knowledge_root, plugin_root
        bad = Path(tempfile.mkdtemp())
        self.assertEqual(knowledge_root(bad), bad)
        self.assertNotEqual(knowledge_root(bad), plugin_root() / "sample-knowledge")

    def test_stop_words_dropped(self):
        from rkc_sections import tokens
        self.assertEqual(tokens("what if the pstack version is"), ["pstack", "version"])


class FacetPrefixTests(unittest.TestCase):
    """Facets are word prefixes, but "start" is not "star" and "committee"
    is not "commit"."""

    def test_facet_keys_skip_other_words(self):
        from rkc_sections import facet_terms
        self.assertEqual(facet_terms("When did the project start?", [], []), [])
        self.assertEqual(facet_terms("Who sits on the committee?", [], []), [])
        self.assertIn("star", facet_terms("How many stars does it have?", [], []))
        self.assertIn("commit", facet_terms("Which commits landed?", [], []))

    def test_facet_prefix_match_skips_other_words(self):
        from rkc_sections import _has_word
        self.assertFalse(_has_word("we started in may", "star", prefix=True))
        self.assertFalse(_has_word("the committee met", "commit", prefix=True))
        self.assertTrue(_has_word("it has 40 stars", "star", prefix=True))
        self.assertTrue(_has_word("three commits", "commit", prefix=True))
        self.assertTrue(_has_word("created in 2024", "creat", prefix=True))


if __name__ == "__main__":
    unittest.main()
