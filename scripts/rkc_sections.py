#!/usr/bin/env python3
"""Answer-ready sections from archived research dumps, per report.

Claims and Findings carry only the terms the extractor kept. Questions about a
number, a version, or whether two reports agree often need the dump text
itself. This script reads the archived source assets behind every
SourceDocument, splits them into short sections, and ranks the sections for a
question. Everything is computed in Python at query time. Nothing is indexed
or written. No Chroma, Kuzu, or SQLite.

Retrieval recipe (measured on a six-report research corpus, see CHANGELOG 0.3.0 and 0.3.1;
being re-measured after the #406 tokenizer fix):

0. Words are matched as whole tokens with English stop words dropped, and
   BM25 statistics come from every section of every report, not from the
   sections of the reports a question names.

1. Reference lists ("Sources used", "References", ...), link URLs and footnote
   markers are stripped before sections are cut.
2. Sections are at most ~1,500 characters and split at headings. Each section
   is scored with its report title and heading path as search-only text.
3. A question that attributes a fact to a report ("per Gemini", "the Grok
   Build report", "Do Gemini and the ledger agree") reads only those reports.
4. A question that asks whether reports agree, differ or match reads the best
   N sections of EACH candidate report (default 3), preferring sections that
   contain the question's subject words. A section's subject includes its
   heading path and the bold lead-in of its block ("**Matt Pocock: ...**"), so
   a section cut mid-block still counts as being about that pack. Among
   sections that name the subject equally well, the one that also holds the
   asked facet (commit, forks, stars, version, created) comes first.
   Other questions read the global top 5.

Usage:
  python3 scripts/rkc_sections.py "Do Gemini and the ledger agree on the pstack version?" --root knowledge --json
  python3 scripts/rkc_sections.py "How many alerts per week, per the Grok report?" --root sample-knowledge
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from rkc_common import iter_okf, knowledge_root, review_state, word_tokens

SECTION_CHARS = 1500
TOP_K = 5
PER_REPORT = 3

DISAGREE_RE = re.compile(r"\b(agree|disagree|differ|match|conflict|consistent|contradict)", re.I)

_REF_HEAD = re.compile(
    r"^#{1,4}\s.*\b(sources used|references|works cited|bibliography|citations|footnotes|"
    r"source list|cited sources)\b",
    re.I,
)
_HEAD = re.compile(r"^(#{1,4})\s+(.*)$")

# "per X", "according to X", "X report", "X's", "X says"
_ATTR = (r"(?:per|according to|by|in|from)\s+(?:the\s+)?{n}\b"
         r"|\b{n}(?:'s|\s+(?:report|ledger|says?|suggests?|recommends?|cites?|gives?|lists?|names?))\b")
# "Do A and B agree", "A vs B"
_CONJ = r"\b{n}\s+(?:and|or|vs\.?|versus)\b|\b(?:and|or|vs\.?|versus|do|does)\s+(?:the\s+)?{n}\b"

_GENERIC = set("""how many what which when where does did do have has had the and or are is was were with
from about reports report agree agreement disagree differ match matches consistent latest current github
stars star count forks fork version versions commit commits cite cites give gives list lists number say says
upstream official source ledger claim research their they this that them other each both same treat
figure way skills skill pack packs repository repo""".split())


def tokens(text: str) -> list[str]:
    """Whole-word tokens, stop words dropped, stemmed, plus identifiers kept
    whole (agent-skills, anthropics/skills, v0.15.51, FOO_BAR)."""
    return word_tokens(text)


_CUT = "\x00"  # marks a removed line; sections never span one


def strip_refs(body: str) -> str:
    """Drop reference sections, footnote definitions, numbered link lists,
    link URLs and footnote markers. Line count is kept (blanked lines) so
    section line numbers still point into the archived asset."""
    return _strip(body).replace(_CUT, "")


def _strip(body: str) -> str:
    out: list[str] = []
    skip, lvl = False, 0
    for ln in body.split("\n"):
        m = re.match(r"^(#{1,4})\s", ln)
        if m:
            if _REF_HEAD.match(ln):
                skip, lvl = True, len(m.group(1))
                out.append(_CUT)
                continue
            if skip and len(m.group(1)) <= lvl:
                skip = False
        if skip or re.match(r"^\s*\[\^?[\w-]+\]:", ln) or re.match(r"^\s*\d+\.\s+\[.*\]\(<?https?://", ln):
            out.append(_CUT)
            continue
        ln = re.sub(r"\]\(<?https?://[^)\s>]*>?\)", "]", ln)
        ln = re.sub(r"\[\^[\w-]+\]|\\\[\d+\\\]|\bcite\w*", "", ln)
        out.append(ln)
    return "\n".join(out)


@dataclass
class Section:
    source: "Source"
    start_line: int
    end_line: int
    heading: str
    text: str
    toks: list[str] = field(default_factory=list)
    ctx: str = ""  # heading path + bold lead-in entity, lowercased


@dataclass
class Source:
    id: str
    title: str
    vendor: str
    asset_path: str
    names: set[str]
    sections: list[Section] = field(default_factory=list)


_LEAD = re.compile(r"^\s*(?:[-*]\s+)?\*\*([^*]{3,80}?)[.:]?\*\*")


def leads(lines: list[str]) -> list[str]:
    """The bold lead-in ("**Matt Pocock: alignment first.** ...") in force at each
    line, reset at every heading. A section cut mid-block keeps the entity
    the block is about even when its own text never names it."""
    out, cur = [], ""
    for ln in lines:
        if _HEAD.match(ln):
            cur = ""
        else:
            m = _LEAD.match(ln)
            if m and not re.match(r"(strengths|weaknesses|popularity|risks?|verdict|bottom line|summary)\b",
                                  m.group(1).strip(), re.I):
                cur = m.group(1).strip()
        out.append(cur)
    return out


def _cut(lines: list[str], cap: int) -> list[tuple[int, int, str]]:
    """(start, end, heading path) spans, 1-based inclusive. Split at H1-H3,
    then pack paragraphs up to `cap` characters."""
    spans: list[tuple[int, int, str]] = []
    h2 = h3 = ""
    start, size = None, 0
    path_at_start = ""
    for i, ln in enumerate(lines, 1):
        if ln == _CUT:
            if start is not None:
                spans.append((start, i - 1, path_at_start))
                start, size = None, 0
            continue
        m = _HEAD.match(ln)
        if m and len(m.group(1)) <= 3 and start is not None:
            spans.append((start, i - 1, path_at_start))
            start, size = None, 0
        if m:
            if len(m.group(1)) <= 2:
                h2, h3 = m.group(2).strip(), ""
            elif len(m.group(1)) == 3:
                h3 = m.group(2).strip()
        if not ln.strip() and start is not None and size >= cap:
            spans.append((start, i - 1, path_at_start))
            start, size = None, 0
            continue
        if ln.strip() and start is None:
            start, size, path_at_start = i, 0, " > ".join(x for x in (h2, h3) if x)
        if start is not None:
            size += len(ln) + 1
    if start is not None:
        spans.append((start, len(lines), path_at_start))
    return spans


def _names(fm: dict) -> set[str]:
    stem = Path(str(fm.get("original_filename") or "")).stem.lower().replace("_", "-")
    words = [w for w in stem.split("-") if w]
    names = {str(fm.get("vendor") or "").lower().strip()}
    if words:
        names |= {words[0], " ".join(words[:2]), " ".join(words)}
    blob = f"{stem} {str(fm.get('title') or '').lower()}"
    if "ledger" in blob or words[:1] == ["sources"]:
        names |= {"ledger", "source ledger"}
    if len(words) > 1 and words[1] in ("build", "heavy"):
        names -= {words[0]}  # "grok" alone is ambiguous between grok-build and grok-heavy
    return {n for n in names if n and n not in ("claude", "grok")} | (
        {"claude report", "claude research"} if words[:1] == ["claude"] else set())


def load_sources(root: Path, cap: int = SECTION_CHARS) -> list[Source]:
    out: list[Source] = []
    for _p, fm, _body in iter_okf(root, collect_errors=[]):
        if fm.get("type") != "SourceDocument" or review_state(fm) in {"rejected", "superseded"}:
            continue
        asset = str(fm.get("asset_path") or "")
        file = (root / asset).resolve()
        if not asset or not file.is_file() or not file.is_relative_to(root.resolve()):
            continue
        src = Source(id=str(fm.get("id")), title=str(fm.get("title") or ""), vendor=str(fm.get("vendor") or ""),
                     asset_path=asset, names=_names(fm))
        raw = file.read_text(encoding="utf-8", errors="replace")
        lines = _strip(raw).split("\n")
        raw_lines = raw.split("\n")
        lead = leads(lines)
        for s, e, head in _cut(lines, cap):
            while e > s and not lines[e - 1].strip():
                e -= 1
            text = "\n".join(raw_lines[s - 1:e]).strip()
            clean = "\n".join(lines[s - 1:e])
            if not clean.strip():
                continue
            sec = Section(src, s, e, head, text)
            sec.ctx = f"{head} {lead[s - 1]}".lower()
            sec.toks = tokens(f"{clean} {src.title} {src.vendor} {head}")
            src.sections.append(sec)
        out.append(src)
    return out


def named_sources(question: str, sources: list[Source]) -> list[Source]:
    q = question.lower().replace("grok bot", "grokbot")
    hits = []
    for src in sources:
        for n in sorted(src.names, key=len, reverse=True):
            pat = (_ATTR + "|" + _CONJ).format(n=re.escape(n))
            if re.search(pat, q):
                hits.append(src)
                break
    return hits


def anchor_terms(question: str, sources: list[Source]) -> list[str]:
    names = set()
    for s in sources:
        for n in s.names:
            names |= set(n.split())
    words = re.findall(r"[a-z0-9][a-z0-9_./-]*[a-z0-9]", question.lower().replace("'s", ""))
    return [w for w in words if len(w) >= 4 and w not in _GENERIC and w not in names]


_FACETS = {"commit": ("commit",), "fork": ("fork",), "star": ("star",), "version": ("version", "v0.", "v1."),
           "release": ("release",), "creat": ("created", "creation"), "licen": ("licen",),
           "skill": ("skill",), "install": ("install",), "contributor": ("contributor",)}


# Facets match as word prefixes ("creat" -> created, creation). These
# continuations are other words, not inflections: "start" is not "star",
# "committee" is not "commit".
_PREFIX_NOT = {"star": "t", "commit": "tee"}


def facet_terms(question: str, sources: list[Source], anchors: list[str]) -> list[str]:
    """Non-entity words that name WHAT is asked (commit, forks, stars, version).
    They are generic for naming a report but decide which section holds the value."""
    q = question.lower()
    out: list[str] = []
    for key, forms in _FACETS.items():
        block = f"(?!{_PREFIX_NOT[key]})" if key in _PREFIX_NOT else ""
        if re.search(r"(?<![-/])\b" + key + block, q):  # not the "skills" inside agent-skills
            out += [f for f in forms if f not in anchors]
    return out


def _has_word(text: str, word: str, prefix: bool = False) -> bool:
    """``word`` as a whole token in ``text`` (or as a word prefix)."""
    tail = r"(?![a-z0-9])"
    if prefix:
        tail = f"(?!{_PREFIX_NOT[word]})" if word in _PREFIX_NOT else ""
    return re.search(r"(?<![a-z0-9])" + re.escape(word) + tail, text) is not None


def section_stats(sections: list[Section]) -> tuple[int, Counter, float]:
    """(section count, document frequency, average length) over ``sections``."""
    df: Counter = Counter()
    for s in sections:
        df.update(set(s.toks))
    n = len(sections)
    return n, df, (sum(len(s.toks) for s in sections) / n if n else 1.0) or 1.0


def bm25(sections: list[Section], query: list[str], k1: float = 1.5, b: float = 0.75,
         stats: tuple[int, Counter, float] | None = None) -> dict[int, float]:
    """BM25 over ``sections``. ``stats`` are collection statistics from every
    section of every report; without them the pool's own are used."""
    if not sections:
        return {}
    n, df, avg = stats or section_stats(sections)
    scores: dict[int, float] = {}
    qset = set(query)
    for i, s in enumerate(sections):
        tf = Counter(t for t in s.toks if t in qset)
        sc = 0.0
        for t in query:
            if tf[t]:
                idf = math.log(1 + (n - df[t] + 0.5) / (df[t] + 0.5))
                sc += idf * tf[t] * (k1 + 1) / (tf[t] + k1 * (1 - b + b * len(s.toks) / avg))
        if sc > 0:
            scores[i] = sc
    return scores


def find_sections(root: Path, question: str, *, top_k: int = TOP_K, per_report: int = PER_REPORT,
                  cap: int = SECTION_CHARS, anchor_ctx: bool = True, facet: bool = True,
                  exclude: set[str] | None = None) -> dict[str, Any]:
    sources = load_sources(root, cap)
    named = named_sources(question, sources)
    disagree = bool(DISAGREE_RE.search(question)) and per_report > 0
    if disagree:
        pool_src = named if len(named) >= 2 else sources
    else:
        pool_src = named or sources
    skip = exclude or set()
    pool = [s for src in pool_src for s in src.sections
            if f"{src.asset_path}:{s.start_line}-{s.end_line}" not in skip]
    # Collection statistics come from every section of every report, so a
    # word's weight does not depend on which reports the question names.
    stats = section_stats([s for src in sources for s in src.sections])
    sc = bm25(pool, tokens(question), stats=stats)
    order = sorted(range(len(pool)), key=lambda i: -sc.get(i, 0.0))
    order = [i for i in order if sc.get(i, 0.0) > 0]
    if disagree:
        anc = anchor_terms(question, sources)
        fac = facet_terms(question, sources, anc)
        picked: list[int] = []
        for src in pool_src:
            cand = [i for i in order if pool[i].source is src]
            if anc:
                def rank(i: int) -> tuple[int, int]:
                    body = pool[i].text.lower() + (" " + pool[i].ctx if anchor_ctx else "")
                    # whole anchors only ("pstack" never matches inside a longer word)
                    r = sum(_has_word(body, a) for a in anc)
                    # the facet (commit, forks, created) only breaks ties between
                    # sections that name the subject equally well; facets are
                    # word prefixes ("creat" -> created, creation)
                    f = sum(_has_word(body, x, prefix=True) for x in fac) if facet and r else 0
                    return (-r, -f)
                cand.sort(key=rank)  # stable: keeps BM25 order
            picked += cand[:per_report]
        mode = "per-report"
    else:
        picked = order[:top_k]
        mode = "top-k"
    results = [{
        "source": pool[i].source.id,
        "report": pool[i].source.title,
        "vendor": pool[i].source.vendor,
        "path": f"{pool[i].source.asset_path}:{pool[i].start_line}-{pool[i].end_line}",
        "heading": pool[i].heading,
        "score": round(sc.get(i, 0.0), 3),
        "text": pool[i].text,
    } for i in picked]
    return {"question": question, "mode": mode, "named": [s.id for s in named],
            "sources": len(sources), "count": len(results), "results": results}


def render(card: dict[str, Any]) -> str:
    lines = [f"# Sections: {card['question']}", "",
             f"{card['count']} section(s) · mode {card['mode']} · {card['sources']} source(s)"
             + (f" · named {', '.join(card['named'])}" if card["named"] else ""), ""]
    for r in card["results"]:
        lines += [f"## {r['report']} ({r['vendor']}) · {r['heading'] or '(top)'}", f"`{r['path']}` · score {r['score']}",
                  "", r["text"], ""]
    if not card["results"]:
        lines.append("_No matching section. Next: need-layer1-search._")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Rank archived dump sections for a research question")
    ap.add_argument("question")
    ap.add_argument("--root", type=Path, default=None)
    ap.add_argument("--limit", type=int, default=TOP_K, help="Sections for ordinary questions")
    ap.add_argument("--per-report", type=int, default=PER_REPORT,
                    help="Sections per report for agree/differ questions (0 turns the mode off)")
    ap.add_argument("--section-chars", type=int, default=SECTION_CHARS)
    ap.add_argument("--exclude", action="append", default=[], metavar="ASSET_PATH:START-END",
                    help="Skip a section already read (repeatable); use the path field of an earlier result")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    kr = knowledge_root(args.root)
    if not (kr / "research").is_dir():
        print(f"error: knowledge root not found: {kr}", file=sys.stderr)
        return 1
    card = find_sections(kr.resolve(), args.question, top_k=args.limit, per_report=args.per_report,
                         cap=args.section_chars, exclude=set(args.exclude))
    print(json.dumps(card, indent=2) if args.json else render(card), end="" if not args.json else "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
