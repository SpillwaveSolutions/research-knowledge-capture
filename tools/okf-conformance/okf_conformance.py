#!/usr/bin/env python3
"""Run OKF's own v0.3 validator against a baseline.

The validator (validate.py, next to this file) is vendored unmodified from
open-knowledge-format at a pinned commit. See NOTICE.md.

Two modes:

  Baseline mode (CI):
      okf_conformance.py BUNDLE [BUNDLE ...] --baseline FILE [--update]
    Fails (exit 1) when a bundle has an error finding that the baseline does
    not list. Warnings are reported, never fatal. Findings that the baseline
    lists but the validator no longer reports are printed so the baseline can
    be tightened with --update.

  File mode (post-edit hook):
      okf_conformance.py BUNDLE --file PATH [--baseline FILE] [--report-only]
    Fails (exit 1) only when the touched file itself has an error finding.
    Existing findings in other files never block an edit. With --baseline,
    an error the baseline already lists for that file does not block either.
    With --report-only
    the errors are printed and the exit status is 0.

Exit status: 0 ok, 1 new errors, 2 setup problem (for example no PyYAML).
In file mode a setup problem prints a notice and exits 0, so a host without
PyYAML is not blocked.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
VALIDATOR = HERE / "validate.py"
PINNED = "open-knowledge-format/open-knowledge-format@527e81aff55992be21507e97004286789126f88c"


def run_validator(bundle: Path) -> dict | None:
    proc = subprocess.run(
        [sys.executable, str(VALIDATOR), str(bundle), "--json"],
        capture_output=True,
        text=True,
    )
    if proc.returncode == 2:
        sys.stderr.write(proc.stderr or proc.stdout)
        return None
    try:
        return json.loads(proc.stdout)
    except json.JSONDecodeError:
        sys.stderr.write(proc.stdout + proc.stderr)
        return None


def keys(report: dict, level: str) -> list[str]:
    return sorted(f"{f['path']} {f['code']}" for f in report["findings"] if f["level"] == level)


def bundle_key(bundle: Path) -> str:
    try:
        return bundle.resolve().relative_to(Path.cwd().resolve()).as_posix()
    except ValueError:
        return bundle.as_posix()


def file_mode(bundle: Path, touched: str, report_only: bool = False, baseline_path: Path | None = None) -> int:
    report = run_validator(bundle)
    if report is None:
        print("okf-conformance: skipped (validator could not run; install PyYAML to enable it)")
        return 0
    path = Path(touched)
    try:
        rel = path.resolve().relative_to(bundle.resolve()).as_posix()
    except ValueError:
        rel = touched
    mine = [f for f in report["findings"] if f["path"] == rel]
    known: set[str] = set()
    if baseline_path and baseline_path.exists():
        bundles = json.loads(baseline_path.read_text(encoding="utf-8")).get("bundles", {})
        known = set(bundles.get(bundle_key(bundle), {}).get("errors", []))
    errors = [f for f in mine if f["level"] == "error" and f"{f['path']} {f['code']}" not in known]
    for f in mine:
        print(f"okf-conformance: {f['path']}:{f['line']}: {f['level']} {f['code']} {f['message']}")
    if errors and report_only:
        print("okf-conformance: report only; set OKF_CONFORMANCE_ENFORCE=1 to fail on these errors")
        return 0
    return 1 if errors else 0


def baseline_mode(bundles: list[Path], baseline_path: Path, update: bool) -> int:
    baseline = {}
    if baseline_path.exists():
        baseline = json.loads(baseline_path.read_text(encoding="utf-8")).get("bundles", {})
    fresh: dict[str, dict[str, list[str]]] = {}
    status = 0
    for bundle in bundles:
        report = run_validator(bundle)
        if report is None:
            print(f"okf-conformance: validator could not run on {bundle}")
            return 2
        name = bundle_key(bundle)
        now = {"errors": keys(report, "error"), "warnings": keys(report, "warning")}
        fresh[name] = now
        known = baseline.get(name, {"errors": [], "warnings": []})
        print(
            f"okf-conformance: {name}: {report['errors']} errors, {report['warnings']} warnings, "
            f"{report['info']} info ({report['files_checked']} files)"
        )
        for level in ("errors", "warnings"):
            added = Counter(now[level]) - Counter(known.get(level, []))
            gone = Counter(known.get(level, [])) - Counter(now[level])
            for item in sorted(added.elements()):
                if level == "errors":
                    print(f"::error::okf-conformance: new error in {name}: {item}")
                    status = 1
                else:
                    print(f"::warning::okf-conformance: new warning in {name}: {item}")
            for item in sorted(gone.elements()):
                print(f"okf-conformance: fixed in {name}: {item} (run with --update to tighten the baseline)")
    if update:
        baseline_path.write_text(
            json.dumps({"validator": PINNED, "bundles": fresh}, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        print(f"okf-conformance: wrote {baseline_path}")
        return 0
    return status


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("bundles", nargs="+", type=Path)
    ap.add_argument("--baseline", type=Path)
    ap.add_argument("--update", action="store_true", help="rewrite the baseline from the current findings")
    ap.add_argument("--file", help="file mode: fail only on errors in this file")
    ap.add_argument("--report-only", action="store_true", help="file mode: print errors but exit 0")
    args = ap.parse_args(argv)
    if args.file:
        if len(args.bundles) != 1:
            ap.error("--file takes exactly one bundle")
        return file_mode(args.bundles[0], args.file, args.report_only, args.baseline)
    if not args.baseline:
        ap.error("--baseline is required unless --file is given")
    return baseline_mode(args.bundles, args.baseline, args.update)


if __name__ == "__main__":
    sys.exit(main())
