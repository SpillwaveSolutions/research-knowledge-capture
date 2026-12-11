#!/usr/bin/env python3
"""Mirror RKC typed edges as body links (planning-board #369).

OKF-only readers follow body links, not frontmatter ``links`` (OKF v0.3
section 6.1). Each edge's id is resolved to its file and written as a
``## Related`` body line. Only lines are added. Ingest and extract run this
automatically; run it by hand once on an existing bundle.

    rkc_edges.py --root knowledge            # apply
    rkc_edges.py --root knowledge --check    # exit 1 when a mirror is missing
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from rkc_common import knowledge_root, mirror_edges, missing_root


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", type=Path, default=None)
    ap.add_argument("--check", action="store_true", help="report only; exit 1 when a mirror is missing")
    args = ap.parse_args()
    root = knowledge_root(args.root)
    if missing_root(root):
        return 1
    report = mirror_edges(root, apply=not args.check)
    print(json.dumps({**report, "applied": not args.check}, indent=2))
    return 1 if args.check and report["changed"] else 0


if __name__ == "__main__":
    sys.exit(main())
