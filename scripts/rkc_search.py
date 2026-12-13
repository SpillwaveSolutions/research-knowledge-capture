#!/usr/bin/env python3
"""Thin git-native search over an RKC knowledge tree.

Ranking: BM25 (k1 1.5, b 0.75) over title, id, description, tags and body of
every RKC node, with whole word tokens and English stop words dropped. A node
must hold every query word (AND, whole words) to be a seed
(planning-board #406). Collection statistics come from every node in the tree,
so a node's score never depends on which other words the query holds. Lifecycle
and trust frontmatter (status, verified, generated, confidence) is not scored.

Engines: rg (lists the tree's Markdown files) or a Python scan. No content
prefilter, so both engines read the same files and give the same scores. No
Chroma, Kuzu or SQLite. Layer 1 (`research-graph`) may feed seeds later.

Usage:
  python3 scripts/rkc_search.py "false-alert 1.4" --root sample-knowledge
  python3 scripts/rkc_search.py loop-policy --type Finding,ResearchQuestion --json
  python3 scripts/rkc_search.py detector --engine scan --limit 5
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import shutil
import subprocess
import sys
from collections import Counter
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from rkc_common import OWNED_TYPES, REF_RE, SKIP_DIR_NAMES, STOP, is_ref, iter_okf, knowledge_root, parse_okf, review_state, stem, word_tokens

DEFAULT_LIMIT = 5
SEED_RANK = {
    "Finding": 0,
    "ResearchQuestion": 1,
    "Subject": 2,
    "Claim": 3,
    "Evidence": 4,
    "ResearchTask": 5,
    "SourceDocument": 6,
    "ResearchArea": 7,
}


def tokenize(q: str) -> list[str]:
    """Whole-word query tokens (stop words dropped, stemmed, identifiers whole)."""
    return word_tokens(q)


K1, B = 1.5, 0.75
# Field weights: a field's tokens repeat this many times in the BM25 document.
FIELD_REPEAT = {"title": 3, "id": 2, "description": 2, "tags": 1, "body": 1}


RG_ENV_VARS = ("RKC_RG_PATH", "OKF_RG_PATH", "SECOND_BRAIN_RG_PATH")


def find_rg() -> str | None:
    """rg on PATH, or an explicit override.

    An override that is set but unusable (missing, not executable, not on
    PATH) fails closed: rg is disabled rather than silently found on PATH.
    Operators and tests rely on that to turn rg off. Same rule as
    research-graph and PKC.
    """
    for var in RG_ENV_VARS:
        override = (os.environ.get(var) or "").strip()
        if not override:
            continue
        p = Path(override)
        if p.is_file() and os.access(p, os.X_OK):
            return str(p.resolve())
        found = shutil.which(override)
        if found:
            return found
        return None
    return shutil.which("rg")


def rg_list_files(root: Path, terms: list[str]) -> list[Path] | None:
    """Every Markdown node under research/ (an empty fixed-string pattern
    matches every file). ``terms`` is unused: a content prefilter would
    change the BM25 collection statistics (#406)."""
    rg = find_rg()
    research = root / "research"
    if not rg or not research.is_dir():
        return None
    cmd = [
        rg,
        "-l",
        "-i",
        "-F",
        "--glob",
        "*.md",
        "--glob",
        "!**/source-assets/**",
        "--glob",
        "!**/catalogs/**",
        "--glob",
        "!**/pr-summaries/**",
        "",
        str(research),
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    except OSError:
        return None
    if proc.returncode not in (0, 1):
        return None
    files: list[Path] = []
    for line in proc.stdout.splitlines():
        p = Path(line.strip())
        if p.is_file() and p.name.lower() not in {"index.md", "readme.md"}:
            if any(part in SKIP_DIR_NAMES for part in p.parts):
                continue
            files.append(p)
    return files


def scan_files(root: Path) -> list[Path]:
    return [path for path, _fm, _body in iter_okf(root)]


Candidate = tuple[Path, dict | None, str | None]


def _scan_candidates(root: Path) -> list[Candidate]:
    """One parse per file. iter_okf already parsed each file to yield it; the
    old code threw that away and parsed again in search() (measured 2.0x).
    Unparsable files are skipped, matching the rg path."""
    return [(p, fm, body) for p, fm, body in iter_okf(root, collect_errors=[])]


def candidate_files(
    root: Path,
    terms: list[str],
    *,
    use_rg: bool | None = None,
) -> tuple[list[Candidate], str]:
    """(path, fm, body) candidates. fm/body are None on the rg path (parsed
    lazily by the caller) and already parsed on the scan path."""
    if use_rg is False:
        return _scan_candidates(root), "scan"
    if use_rg is None and not find_rg():
        return _scan_candidates(root), "scan"
    hits = rg_list_files(root, terms)
    if hits is None:
        return _scan_candidates(root), "scan"
    return [(p, None, None) for p in hits], "rg"


def _rel(root: Path, path: Path) -> str:
    """Root-relative display path.

    `search()` resolves the root and both engines derive their paths from it,
    so this always succeeds. It used to catch ValueError and return the full
    absolute path instead: on a symlinked root the hits rg prints are resolved,
    an unresolved root does not match them, and the two engines then reported
    different paths for the same file. Returning a wrong path is worse than
    raising, because the caller cannot tell it apart from a real one.
    """
    return "/" + path.relative_to(root).as_posix()


def _snippet_words(query: str) -> list[str]:
    return [w for w in re.findall(r"[a-z0-9]+", query.lower()) if w not in STOP and len(w) > 1]


def _snippet(body: str, terms: list[str], width: int = 160) -> str:
    low = body.lower()
    pos = -1
    for t in terms:
        m = re.search(r"(?<![a-z0-9])" + re.escape(t), low)
        if m:
            pos = m.start()
            break
    if pos < 0:
        text = re.sub(r"\s+", " ", body).strip()
        return text[:width] + ("…" if len(text) > width else "")
    start = max(0, pos - 40)
    end = min(len(body), pos + width)
    frag = re.sub(r"\s+", " ", body[start:end]).strip()
    if start > 0:
        frag = "…" + frag
    if end < len(body):
        frag = frag + "…"
    return frag


def search(
    root: Path,
    query: str,
    *,
    types: list[str] | None = None,
    limit: int = DEFAULT_LIMIT,
    use_rg: bool | None = None,
) -> tuple[list[dict[str, Any]], str]:
    terms = tokenize(query)
    if not terms:
        return [], "scan"

    # rg prints resolved paths, so an unresolved root makes the rg and scan
    # engines disagree about every path (issue #35). /var is a symlink to
    # /private/var on macOS; a symlinked checkout or a bind mount does the
    # same. Resolve once here and both engines derive from the same root.
    root = root.resolve()

    type_filter = {t.lower() for t in (types or []) if t}
    files, engine = candidate_files(root, terms, use_rg=use_rg)

    # Every RKC node enters the collection statistics; the type filter applies
    # to the ranked list, so statistics never depend on the query.
    raw: list[tuple[Path, dict, str, dict[str, str]]] = []
    for path, fm, body in sorted(files, key=lambda c: c[0].as_posix()):
        if fm is None:
            try:
                fm, body = parse_okf(path)
            except Exception:
                continue
        if str(fm.get("type") or "") not in OWNED_TYPES:
            continue
        tags = fm.get("tags") or []
        texts = {
            "title": str(fm.get("title") or ""),
            "id": str(fm.get("id") or ""),
            "description": str(fm.get("description") or ""),
            "tags": " ".join(str(t) for t in (tags if isinstance(tags, list) else [tags])),
            "body": body or "",
        }
        raw.append((path, fm, body or "", texts))
    if not raw:
        return [], engine

    # A query word that the stemmer would shorten, and that occurs as written
    # somewhere in the tree, is matched as written (see word_tokens ``exact``).
    words = {w for w in re.findall(r"[a-z0-9]+", REF_RE.sub(" ", query).lower()) if w not in STOP}
    shortened = {w for w in words if stem(w) != w}
    exact: set[str] = set()
    if shortened:
        seen: set[str] = set()
        for _p, _fm, _b, texts in raw:
            seen.update(re.findall(r"[a-z0-9]+", REF_RE.sub(" ", " ".join(texts.values())).lower()))
        exact = shortened & seen
    terms = word_tokens(query, exact)

    nodes: list[tuple[Path, dict, str, dict[str, list[str]]]] = [
        (path, fm, body, {f: word_tokens(t, exact) for f, t in texts.items()})
        for path, fm, body, texts in raw
    ]

    docs = [[t for f, toks in fields.items() for t in toks * FIELD_REPEAT[f]] for _p, _fm, _b, fields in nodes]
    n = len(docs)
    avgdl = (sum(len(d) for d in docs) / n) or 1.0
    df: Counter = Counter()
    for d in docs:
        df.update(set(d))
    # AND applies to plain words; identifier tokens (a-b, x.y) only add score.
    # A reference (IF-123) is required too: it is the whole point of the query.
    qset_all = {t for t in terms if not re.search(r"[._/-]", t) or is_ref(t)}
    qterms = [t for t in terms if df.get(t)]
    qset = set(qterms)
    results: list[dict[str, Any]] = []
    for (path, fm, body, fields), doc in zip(nodes, docs):
        ctype = str(fm.get("type") or "")
        if type_filter and ctype.lower() not in type_filter:
            continue
        tf = Counter(t for t in doc if t in qset)
        # Seed search keeps AND semantics on whole words: every query word
        # (stop words aside) must be in the node. Scores use whole-tree stats.
        if any(not tf.get(t) for t in qset_all):
            continue
        score = 0.0
        for t in qterms:
            f = tf.get(t, 0)
            if f:
                idf = math.log(1 + (n - df[t] + 0.5) / (df[t] + 0.5))
                score += idf * f * (K1 + 1) / (f + K1 * (1 - B + B * len(doc) / avgdl))
        hits = [name for name, toks in fields.items() if set(toks) & set(qterms)]
        results.append(
            {
                "id": fm.get("id") or path.stem,
                "path": _rel(root, path),
                "type": ctype,
                "title": fm.get("title") or path.stem,
                "description": fm.get("description") or "",
                "status": review_state(fm),
                "score": round(score, 4),
                "hits": sorted(hits),
                "snippet": _snippet(body or str(fm.get("description") or ""), _snippet_words(query)),
            }
        )

    results.sort(
        key=lambda r: (-r["score"], SEED_RANK.get(r["type"], 9), r["title"] or "")
    )
    return results[: max(0, limit)], engine


def render(results: list[dict[str, Any]], query: str, engine: str) -> str:
    lines = [f"# Search: {query}", "", f"{len(results)} hit(s) · engine {engine}", ""]
    if not results:
        lines.append("_No matches. Try `--engine scan`, fewer terms, or need-layer1-search._")
        return "\n".join(lines) + "\n"
    for r in results:
        lines.append(f"## [{r['title']}]({r['path']}) · `{r['type']}` · score {r['score']}")
        lines.append("")
        lines.append(f"`{r['id']}`")
        if r.get("description"):
            lines.append("")
            lines.append(str(r["description"]))
        if r.get("snippet"):
            lines.append("")
            lines.append(f"> {r['snippet']}")
        lines.append("")
        lines.append(f"_hits: {', '.join(r['hits'])}_")
        lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="RKC full-text search (rg → scan)")
    ap.add_argument("query", help="Search question or terms (BM25, whole words)")
    ap.add_argument("--root", type=Path, default=None)
    ap.add_argument("--type", dest="types", default=None, help="Comma-separated RKC types")
    ap.add_argument("--limit", type=int, default=DEFAULT_LIMIT)
    ap.add_argument("--json", action="store_true")
    ap.add_argument(
        "--engine",
        choices=("auto", "rg", "scan"),
        default="auto",
        help="Force a retrieval rung. Missing rg is not an error.",
    )
    args = ap.parse_args(argv)

    kr = knowledge_root(args.root)
    if not (kr / "research").is_dir():
        print(f"error: knowledge root not found: {kr}", file=sys.stderr)
        return 1

    use_rg: bool | None
    if args.engine == "scan":
        use_rg = False
    elif args.engine == "rg":
        use_rg = True
        if not find_rg():
            print(
                "rkc_search: rg not found; falling back to scan. Install ripgrep or pass --engine scan.",
                file=sys.stderr,
            )
            use_rg = False
    else:
        use_rg = None

    types = [t.strip() for t in (args.types or "").split(",") if t.strip()] or None
    unknown = [t for t in (types or []) if t not in OWNED_TYPES and t.lower() not in {x.lower() for x in OWNED_TYPES}]
    if unknown:
        print(
            f"error: unknown type {unknown[0]!r}. Use an RKC noun "
            f"(ResearchQuestion, not Question): {', '.join(sorted(OWNED_TYPES))}",
            file=sys.stderr,
        )
        return 2

    results, engine = search(kr, args.query, types=types, limit=args.limit, use_rg=use_rg)
    if args.json:
        print(
            json.dumps(
                {
                    "query": args.query,
                    "count": len(results),
                    "engine": engine,
                    "results": results,
                },
                indent=2,
            )
        )
    else:
        print(render(results, args.query, engine), end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
