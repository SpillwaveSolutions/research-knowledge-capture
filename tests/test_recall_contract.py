"""Four fixture-only recall checks. Set RECALL_PEER_ROOT to the companion checkout."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
FIXTURES = HERE / "tests" / "fixtures"
CORE = (HERE / "scripts/sbc_recall.py").is_file()
PEER = Path(os.environ["RECALL_PEER_ROOT"]) if "RECALL_PEER_ROOT" in os.environ else None
SUBJECTS = {"core": "amber relay", "rkc": "cobalt beacon"}
ARCHIVE = "research/source-assets/9df037ff64d9e89a6f41e7eaf5025e21dd24988684da4c46d980d7e51fe815c2/original.md"


class RecallContract(unittest.TestCase):
    def engine(self, route):
        engine = HERE if (route == "core") == CORE else PEER
        if engine is None:
            self.skipTest("Set RECALL_PEER_ROOT to run the companion plugin's case locally")
        return engine.resolve()

    def lookup(self, route, unit, bundle=None):
        engine = self.engine(route)
        bundle = bundle or FIXTURES / ("relay" if route == "core" else "rkc-live-relay")
        script = "sbc_recall.py" if route == "core" else "rkc_recall.py"
        skill = "sbc-retrieve" if route == "core" else "research-retrieve"
        shim = (engine / "commands" / f"{skill}.md").read_text()
        self.assertIn(skill, shim)
        instructions = (engine / "skills" / skill / "SKILL.md").read_text()
        if route == "rkc":
            self.assertIn("research-retriever", instructions)
            instructions = (engine / "agents/research-retriever.md").read_text()
        expected = f'python3 "${{CLAUDE_PLUGIN_ROOT}}/scripts/{script}" --root "$bundle" --subject "$subject" --unit "$unit"'
        self.assertIn(expected, instructions.splitlines())
        cmd = [sys.executable, str(engine / "scripts" / script), "--root", str(bundle),
               "--subject", SUBJECTS[route], "--unit", unit]
        raw = json.loads(subprocess.check_output([*cmd, "--json"], text=True))
        final = subprocess.check_output(cmd, text=True)
        return raw, final

    def supported(self, route, unit, source, sentence):
        raw, final = self.lookup(route, unit)
        self.assertEqual((raw["source"], raw["fit"], raw["next"]), (source, "high", "stay"))
        path, number = source.rsplit(":", 1)
        bundle = FIXTURES / ("relay" if route == "core" else "rkc-live-relay")
        self.assertEqual((bundle / path).read_text().splitlines()[int(number)-1], sentence)
        self.assertEqual(raw["answer"], sentence)
        scripts = self.engine(route) / "scripts"
        if route == "core":
            cmd = [sys.executable, str(scripts / "sbc_common.py"), "pack", "--bundle", str(bundle),
                   "--root", "/" + path, "--tiny", "--summary"]
            expected_summary = subprocess.check_output(cmd, text=True)
            hops, nodes, tokens, budget = map(int, re.search(r"hops=(\d+) nodes=(\d+) tokens=(\d+)/(\d+)", expected_summary).groups())
            self.assertEqual((hops, nodes, budget), (1, 1, 32000))
        else:
            cmd = [sys.executable, str(scripts / "rkc_pack.py"), raw["finding"], "--root", str(bundle)]
            observed = json.loads(subprocess.check_output(cmd, text=True))
            hops, nodes, tokens, budget = observed["max_hops"], len(observed["nodes"]), observed["tokens"], observed["token_budget"]
            self.assertEqual((hops, nodes, budget), (2, 3, 32000))
            self.assertEqual({n["id"] for n in observed["nodes"]}, {raw[k] for k in ("finding", "claim", "evidence")})
        self.assertEqual(raw["pack"], dict(hops=hops, nodes=nodes, tokens=tokens, budget=budget))
        self.assertEqual(final.splitlines(), [f"{sentence} ({source})", "Fit: high", "Next: stay",
                                             f"Pack: hops={hops} nodes={nodes} tokens={tokens}/{budget}"])

    def absent(self, route, next_step):
        raw, final = self.lookup(route, "satellites")
        self.assertEqual((raw["source"], raw["fit"], raw["next"], raw["pack"]), (None, "low", next_step, None))
        self.assertFalse({"seed", "subject", "claim", "evidence", "finding"} & raw.keys())
        self.assertRegex(raw["answer"], "could not verify")
        self.assertEqual(final.splitlines(), [raw["answer"], "Fit: low", f"Next: {next_step}"])
        self.assertNotRegex(raw["answer"], r"\d|evidence\.|subject\.")

    def test_core_supported(self):
        """How many evenings does the amber relay retain samples?"""
        self.supported("core", "evenings", "research/measurement.md:15", "The amber relay archives samples for 12 evenings.")

    def test_core_absent(self):
        """How many satellites does the amber relay use?"""
        self.absent("core", "deepen")

    def test_rkc_supported(self):
        """How many mornings does the cobalt beacon retain samples?"""
        self.supported("rkc", "mornings", ARCHIVE + ":3", "The cobalt beacon retains samples for nine mornings.")

    def test_rkc_absent(self):
        """How many satellites does the cobalt beacon use?"""
        self.absent("rkc", "need-layer1-search")

    def test_rkc_source_change_with_a_matching_quote(self):
        with tempfile.TemporaryDirectory() as tmp:
            bundle = Path(tmp) / "bundle"
            shutil.copytree(FIXTURES / "rkc-live-relay", bundle)
            with (bundle / ARCHIVE).open("a") as f:
                f.write("Unverified archive revision.\n")
            raw, final = self.lookup("rkc", "mornings", bundle)
            self.assertIsNone(raw["source"])
            self.assertEqual(raw["fit"], "low")
            self.assertEqual(raw["pack"]["nodes"], 3)
            self.assertNotIn("nine mornings", final)

    def test_core_conflicting_measurements(self):
        with tempfile.TemporaryDirectory() as tmp:
            bundle = Path(tmp) / "bundle"
            shutil.copytree(FIXTURES / "relay", bundle)
            with (bundle / "research/measurement.md").open("a") as f:
                f.write("The amber relay archives samples for 15 evenings.\n")
            raw, final = self.lookup("core", "evenings", bundle)
            self.assertEqual((raw["source"], raw["pack"], raw["fit"]), (None, None, "low"))
            self.assertNotRegex(final, "12|15")


if __name__ == "__main__":
    unittest.main()
