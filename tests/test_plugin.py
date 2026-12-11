#!/usr/bin/env python3
"""Plugin packaging lockstep across hosts."""
from __future__ import annotations

import json
import re
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
VERSION = "0.4.0"
NAME = "research-knowledge-capture"


class PluginPackagingTests(unittest.TestCase):
    def test_manifest_versions_stay_in_lockstep(self) -> None:
        claude = json.loads((REPO / ".claude-plugin/plugin.json").read_text())
        codex = json.loads((REPO / ".codex-plugin/plugin.json").read_text())
        cursor = json.loads((REPO / ".cursor-plugin/plugin.json").read_text())
        root = json.loads((REPO / "plugin.json").read_text())
        claude_market = json.loads((REPO / ".claude-plugin/marketplace.json").read_text())
        grok = json.loads((REPO / ".grok-plugin/marketplace.json").read_text())
        root_market = json.loads((REPO / "marketplace.json").read_text())
        found = {
            claude["version"],
            codex["version"],
            cursor["version"],
            root["version"],
            claude_market["plugins"][0]["version"],
            grok["version"],
            grok["plugins"][0]["version"],
            root_market["plugins"][0]["version"],
        }
        self.assertEqual(found, {VERSION})

    def test_names_match(self) -> None:
        for path in (
            "plugin.json",
            ".claude-plugin/plugin.json",
            ".codex-plugin/plugin.json",
            ".cursor-plugin/plugin.json",
        ):
            data = json.loads((REPO / path).read_text())
            self.assertEqual(data["name"], NAME, path)

    def test_agent_plugins_schema(self) -> None:
        root = json.loads((REPO / "plugin.json").read_text())
        self.assertTrue(root["$schema"].startswith("https://agent-plugins.org/"))

    def test_codex_skills_resolve(self) -> None:
        manifest = json.loads((REPO / ".codex-plugin/plugin.json").read_text())
        self.assertTrue((REPO / manifest["skills"]).is_dir())

    def test_cursor_pointers_resolve(self) -> None:
        manifest = json.loads((REPO / ".cursor-plugin/plugin.json").read_text())
        self.assertTrue((REPO / manifest["skills"]).is_dir())
        self.assertTrue((REPO / manifest["rules"]).is_dir())
        self.assertTrue((REPO / manifest["commands"]).is_dir())

    def test_skill_frontmatter(self) -> None:
        names = set()
        for skill in sorted((REPO / "skills").glob("*/SKILL.md")):
            text = skill.read_text()
            match = re.match(r"^---\n(.*?)\n---", text, re.S)
            self.assertIsNotNone(match, skill)
            block = match.group(1)
            self.assertRegex(block, r"(?m)^name: [a-z0-9-]+$")
            self.assertRegex(block, r"(?m)^description: .+$")
            names.add(re.search(r"(?m)^name: ([a-z0-9-]+)$", block).group(1))
        self.assertIn("research-retrieve", names)
        self.assertIn("research-search", names)

    def test_agent_frontmatter(self) -> None:
        names = set()
        agents = list((REPO / "agents").glob("*.md"))
        self.assertGreaterEqual(len(agents), 2)
        for agent in agents:
            text = agent.read_text()
            match = re.match(r"^---\n(.*?)\n---", text, re.S)
            self.assertIsNotNone(match, agent)
            block = match.group(1)
            self.assertRegex(block, r"(?m)^name: [a-z0-9-]+$")
            self.assertRegex(block, r"(?m)^description: .+$")
            names.add(re.search(r"(?m)^name: ([a-z0-9-]+)$", block).group(1))
        self.assertIn("research-retriever", names)
        self.assertIn("research-capturer", names)


class OkfDeclarationTests(unittest.TestCase):
    @staticmethod
    def _frontmatter(text: str) -> dict:
        """The root frontmatter as key: raw value, so the checks never read the body."""
        m = re.match(r"\A---\n(.*?)\n---\n", text, re.S)
        assert m, "root index.md has no frontmatter"
        return dict(line.split(": ", 1) for line in m.group(1).splitlines() if ": " in line)

    def test_368_sample_root_declares_okf_0_3(self) -> None:
        """#368: the sample bundle root declares "0.3", quoted, with an SPDX license."""
        fm = self._frontmatter((REPO / "sample-knowledge/index.md").read_text())
        self.assertEqual(fm["okf_version"], '"0.3"')
        self.assertEqual(fm["license"], "MIT")
        registry = json.loads((REPO / "schemas/okf-concepts/registry.json").read_text())
        self.assertEqual(registry["okf_version"], "0.3")

    def test_368_ingest_writes_a_declared_root(self) -> None:
        """#368 review 2: ingest into a tree with no root index.md writes one."""
        import sys
        import tempfile

        sys.path.insert(0, str(REPO / "scripts"))
        from rkc_ingest import ingest_file  # noqa: PLC0415

        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "dump.md"
            src.write_text("# Synthetic dump\n\nNorthstar is a fictional detector.\n")
            fresh = Path(tmp) / "fresh"
            ingest_file(src, fresh, "grok", "synthetic")
            fm = self._frontmatter((fresh / "index.md").read_text())
            self.assertEqual(fm["okf_version"], '"0.3"')
            self.assertEqual(fm["license"], "MIT")
            # A tree that already holds notes gets "0.2"; the migration raises it.
            old = Path(tmp) / "old"
            (old / "notes").mkdir(parents=True)
            (old / "notes" / "n.md").write_text("---\ntitle: N\n---\n")
            ingest_file(src, old, "grok", "synthetic")
            self.assertEqual(self._frontmatter((old / "index.md").read_text())["okf_version"], '"0.2"')
            # An existing root is never touched, also by a new source that reaches the writer.
            before = (fresh / "index.md").read_bytes()
            other = Path(tmp) / "other.md"
            other.write_text("# Second synthetic dump\n\nLumenfield is a fictional lab.\n")
            ingest_file(other, fresh, "claude", "synthetic")
            self.assertEqual((fresh / "index.md").read_bytes(), before)
            # A replay of an ingested source still writes a missing root (#368 review 4).
            (fresh / "index.md").unlink()
            ingest_file(src, fresh, "grok", "synthetic")
            self.assertTrue((fresh / "index.md").is_file())


    def test_368_review3_skipped_or_failed_ingest_writes_no_root(self) -> None:
        """#368 review 3: the root is written after the hash and the empty-source skip."""
        import sys
        import tempfile

        sys.path.insert(0, str(REPO / "scripts"))
        from rkc_ingest import ingest_file  # noqa: PLC0415

        with tempfile.TemporaryDirectory() as tmp:
            empty = Path(tmp) / "empty.md"
            empty.write_text("")
            tree = Path(tmp) / "tree"
            out = ingest_file(empty, tree, "grok", "synthetic")
            self.assertIn("skipped", out)
            self.assertFalse((tree / "index.md").exists())
            with self.assertRaises(OSError):
                ingest_file(Path(tmp) / "missing.md", tree, "grok", "synthetic")
            self.assertFalse((tree / "index.md").exists())


if __name__ == "__main__":
    unittest.main()
