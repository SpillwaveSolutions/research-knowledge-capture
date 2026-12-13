#!/usr/bin/env python3
"""Shared OKF helpers for Research Knowledge Capture."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from datetime import date, datetime, timezone

try:
    import yaml
except ImportError:
    yaml = None

sys.path.insert(0, str(Path(__file__).resolve().parent))
from okf_edges import edge_target as _edge_target, mirror_body, transition_links  # noqa: E402
from okf_lifecycle import REVIEW_KEY, STATUSES, map_status, review_word  # noqa: E402
import okf_stem  # noqa: E402


def review_state(fm: dict):
    """RKC review word (draft, reviewed, accepted, rejected, superseded) (#366).

    OKF v0.3 section 5.4 keeps ``status`` to draft, stable or deprecated. The
    review word lives in ``x-rkc-review``; an unmigrated node still has it in
    ``status``. Every RKC reader asks this function, never ``status``.
    """
    return review_word(fm, REVIEW_KEY)


def to_v03_status(fm: dict) -> dict:
    """Write-time conversion: a review word in ``status`` moves to x-rkc-review."""
    word = fm.get("status")
    if not isinstance(word, str) or not word or word in STATUSES:
        return fm
    new, keep = map_status(word)
    if new is None:
        return fm
    out = dict(fm)
    out["status"] = new
    if keep:
        out[REVIEW_KEY] = keep
    return out


def link_target(link):
    """An edge's destination: target, to or href (#369), or a legacy id key."""
    dest = _edge_target(link)
    if dest is None and isinstance(link, dict) and isinstance(link.get("id"), str):
        dest = link["id"]
    return dest


FM_RE = re.compile(r"^---\n(.*?)\n---\n?(.*)$", re.S)
ACTOR = "grok-bot/research-knowledge-capture"
OWNED_RELS = {
    "has_subject",
    "related_to",
    "has_task",
    "ingested_from",
    "asks",
    "answers",
    "produced",
    "asserts",
    "evidenced_by",
    "contradicts",
    "supersedes",
    "same_as",
}
OWNED_TYPES = {
    "ResearchArea",
    "Subject",
    "ResearchTask",
    "SourceDocument",
    "ResearchQuestion",
    "Claim",
    "Evidence",
    "Finding",
}
FOLDER_FOR = {
    "ResearchArea": "areas",
    "Subject": "subjects",
    "ResearchTask": "tasks",
    "SourceDocument": "sources",
    "ResearchQuestion": "questions",
    "Claim": "claims",
    "Evidence": "evidence",
    "Finding": "findings",
}
PROTECTED_STATUS = {"reviewed", "accepted"}
SKIP_DIR_NAMES = {"source-assets", "catalogs", "pr-summaries"}
KEY_ORDER = [
    "type",
    "id",
    "title",
    "description",
    "status",
    "vendor",
    "source_kind",
    "source_hash",
    "asset_path",
    "original_filename",
    "origin_path",
    "captured_at",
    "ingest_version",
    "ingest_key",
    "prompt_hash",
    "claim_kind",
    "claim_key",
    "kind",
    "verbatim",
    "text",
    "locator",
    "confidence",
    "as_of",
    "truth_state",
    "author",
    "timestamp",
    "tags",
    "links",
    "generated",
    "verified",
]
_YAML_FALLBACK_WARNED = False


def plugin_root() -> Path:
    return Path(__file__).resolve().parent.parent


def load_registry() -> dict:
    return json.loads((plugin_root() / "schemas/okf-concepts/registry.json").read_text())


def _unescape_double(s: str) -> str:
    """Unescape JSON/YAML double-quoted scalar sequences used by dump_frontmatter."""
    out: list[str] = []
    i = 0
    while i < len(s):
        if s[i] == "\\" and i + 1 < len(s):
            nxt = s[i + 1]
            mapping = {"n": "\n", "t": "\t", "r": "\r", '"': '"', "\\": "\\"}
            if nxt in mapping:
                out.append(mapping[nxt])
                i += 2
                continue
        out.append(s[i])
        i += 1
    return "".join(out)


def _scalar(v: str):
    v = v.strip()
    if v in {"true", "True"}:
        return True
    if v in {"false", "False"}:
        return False
    if v in {"null", "None", "~", ""}:
        return None
    if len(v) >= 2 and v[0] == v[-1] and v[0] in {"'", '"'}:
        inner = v[1:-1]
        if v[0] == '"':
            inner = _unescape_double(inner)
        return inner
    if re.fullmatch(r"-?\d+", v):
        return int(v)
    if re.fullmatch(r"-?\d+\.\d+", v):
        return float(v)
    if v.startswith("[") and v.endswith("]"):
        inner = v[1:-1].strip()
        if not inner:
            return []
        return [_scalar(p.strip()) for p in inner.split(",")]
    return v


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip(" "))


def _mini_yaml(raw: str) -> dict:
    """Subset parser: scalars, nested maps, list-of-maps, inline lists."""
    root: dict = {}
    stack: list[tuple[int, dict | list]] = [(-1, root)]

    def container() -> dict | list:
        return stack[-1][1]

    lines = raw.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]
        i += 1
        if not line.strip() or line.strip().startswith("#"):
            continue
        ind = _indent(line)
        stripped = line.strip()
        while len(stack) > 1 and ind <= stack[-1][0]:
            stack.pop()
        parent = container()
        if stripped.startswith("- "):
            rest = stripped[2:]
            item: dict | str
            if re.match(r"^[\w.-]+:(\s|$)", rest):
                k, v = rest.split(":", 1)
                item = {k.strip(): _scalar(v)} if v.strip() else {k.strip(): {}}
            else:
                item = _scalar(rest)
            if isinstance(parent, list):
                parent.append(item)
            if isinstance(item, dict):
                stack.append((ind, item))
            continue
        if ":" not in stripped:
            continue
        k, v = stripped.split(":", 1)
        k, v = k.strip(), v.strip()
        if v == "" or v in {"|", ">"}:
            nxt = None
            for look in lines[i:]:
                if look.strip() and not look.strip().startswith("#"):
                    nxt = look
                    break
            if nxt is not None and nxt.lstrip().startswith("- "):
                new: dict | list = []
            else:
                new = {}
            if isinstance(parent, dict):
                parent[k] = new
            elif isinstance(parent, list) and parent and isinstance(parent[-1], dict):
                parent[-1][k] = new
            stack.append((ind, new))
        else:
            val = _scalar(v)
            if isinstance(parent, dict):
                parent[k] = val
            elif isinstance(parent, list) and parent and isinstance(parent[-1], dict):
                parent[-1][k] = val
    return root


class ParseError(Exception):
    def __init__(self, path: Path, cause: BaseException):
        self.path = path
        self.cause = cause
        super().__init__(f"{path}: unparsable: {cause}")


def _coerce_yaml_types(obj):
    """Keep date/timestamp fields as strings so pack and write_okf agree with the schema."""
    if isinstance(obj, datetime):
        if obj.tzinfo is None:
            return obj.strftime("%Y-%m-%dT%H:%M:%SZ")
        return obj.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    if isinstance(obj, date):
        return obj.isoformat()
    if isinstance(obj, dict):
        return {k: _coerce_yaml_types(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_coerce_yaml_types(x) for x in obj]
    return obj


def parse_okf(path: Path) -> tuple[dict, str]:
    global _YAML_FALLBACK_WARNED
    text = path.read_text(encoding="utf-8")
    m = FM_RE.match(text)
    if not m:
        return {}, text
    raw, body = m.group(1), m.group(2)
    try:
        if yaml:
            data = yaml.safe_load(raw) or {}
        else:
            if not _YAML_FALLBACK_WARNED:
                print(
                    "rkc: PyYAML is not installed; using _mini_yaml fallback. "
                    "Install with: pip install pyyaml",
                    file=sys.stderr,
                )
                _YAML_FALLBACK_WARNED = True
            data = _mini_yaml(raw)
    except ParseError:
        raise
    except Exception as e:
        raise ParseError(path, e) from e
    if not isinstance(data, dict):
        data = {}
    return _coerce_yaml_types(data), body


def iter_okf(knowledge_root: Path, *, collect_errors: list | None = None):
    research = knowledge_root / "research"
    if not research.exists():
        return
    for p in sorted(research.rglob("*.md")):
        if p.name.lower() in {"index.md", "readme.md"}:
            continue
        if any(part in SKIP_DIR_NAMES for part in p.parts):
            continue
        try:
            fm, body = parse_okf(p)
        except ParseError as e:
            if collect_errors is not None:
                collect_errors.append(str(e))
                continue
            raise
        except Exception as e:
            if isinstance(e, (KeyboardInterrupt, SystemExit)):
                raise
            msg = f"{p}: unparsable: {e}"
            if collect_errors is not None:
                collect_errors.append(msg)
                continue
            raise ParseError(p, e) from e
        yield p, fm, body


def iter_type(knowledge: Path, type_name: str):
    """Walk one concept folder. Does not scan claims/evidence when asking for sources."""
    folder = FOLDER_FOR[type_name]
    base = knowledge / "research" / folder
    if not base.exists():
        return
    for p in sorted(base.rglob("*.md")):
        if p.name.lower() in {"index.md", "readme.md"}:
            continue
        try:
            fm, body = parse_okf(p)
        except ParseError:
            continue
        except (KeyboardInterrupt, SystemExit):
            raise
        except Exception:
            continue
        if fm.get("type") == type_name:
            yield p, fm, body


def knowledge_root(start: Path | None = None) -> Path:
    """The knowledge root: ``start`` (default: the working directory) or its
    ``knowledge/`` child.

    Never falls back to the plugin's fictional ``sample-knowledge`` (RKC#60):
    a wrong root used to answer confidently from sample data. When neither
    candidate holds a bundle, the path given (or ``./knowledge``) is returned
    unchanged so the caller's "knowledge root not found" check fires. Pass
    ``--root <plugin>/sample-knowledge`` to read the sample on purpose.
    """
    base = Path(start) if start is not None else Path.cwd()
    for cand in [base, base / "knowledge"]:
        if (cand / "research").exists():
            return cand
        if cand.name == "knowledge" and cand.exists():
            return cand
    return base if start is not None else base / "knowledge"


# English stop words (the common NLTK list plus question words). Retrieval
# matches whole word tokens only, so dropping these never hides a longer word.
STOP = frozenset(
    """a about above after again against all am an and any are aren as at be because
been before being below between both but by can cannot could couldn did didn do does
doesn doing don down during each few for from further had hadn has hasn have haven
having he her here hers herself him himself his how i if in into is isn it its itself
just ll me more most my myself no nor not now of off on once only or other ought our
ours ourselves out over own re same shan she should shouldn so some such than that the
their theirs them themselves then there these they this those through to too under
until up ve very was wasn we were weren what when where which while who whom why will
with won would wouldn you your yours yourself yourselves""".split()
)


def stem(t: str) -> str:
    """Porter2 stem (``okf_stem``). Index and query both call this, so
    "query"/"queries" and "release"/"released" land on one token."""
    return okf_stem.stem(t)


# A ticket-style reference (IF-123, PR-123, JIRA-42) is one token, matched whole,
# and is never split: its letter part can be a stop word ("if"), and its number
# alone would match PR-123 or "if 123 rows" (planning-board #406 IF probe).
REF_RE = re.compile(r"(?<![A-Za-z0-9_.-])[A-Za-z][A-Za-z0-9]{0,15}-\d+(?![A-Za-z0-9_-])")
_REF_TOKEN = re.compile(r"[a-z][a-z0-9]{0,15}-\d+")


def is_ref(token: str) -> bool:
    """True for a whole reference token such as ``if-123``."""
    return bool(_REF_TOKEN.fullmatch(token))


def word_tokens(text: str, exact: frozenset[str] | set[str] = frozenset()) -> list[str]:
    """Whole-word retrieval tokens: lowercase words (stop words dropped,
    stemmed), plus identifiers kept whole (agent-skills, anthropics/skills,
    v0.15.51). References (IF-123) are kept whole and not split. Never substrings.

    A word in ``exact`` is not stemmed: it becomes the token ``=word`` (one
    token for one word, so document lengths do not change). Search passes the
    query words that occur as written in the tree, so "tooling" matches
    "tooling" and not every "tool" (#406 lab score, L4)."""
    refs = [m.group(0).lower() for m in REF_RE.finditer(text)]
    low = REF_RE.sub(" ", text).lower()
    out = [("=" + w) if w in exact else stem(w) for w in re.findall(r"[a-z0-9]+", low) if w not in STOP]
    out += re.findall(r"[a-z0-9]+(?:[._/-][a-z0-9]+)+", low)
    return out + refs


def missing_root(kr: Path) -> bool:
    """True (and an error on stderr) when ``kr`` holds no ``research/`` tree."""
    if (kr / "research").is_dir():
        return False
    print(f"error: knowledge root not found: {kr} (no research/ folder). "
          "Pass --root <bundle>; the plugin never falls back to sample-knowledge.", file=sys.stderr)
    return True


def resolve_asset(root: Path, asset_path: str) -> Path:
    p = Path(asset_path or "")
    candidates = []
    if p.is_absolute():
        candidates.append(p)
    else:
        rel = str(p)
        stripped = rel[len("knowledge/") :] if rel.startswith("knowledge/") else rel
        candidates.extend(
            [
                root / p,
                root / stripped,
                plugin_root() / p,
                plugin_root() / stripped,
                root.parent / p,
            ]
        )
    for c in candidates:
        if c.exists() and c.is_file():
            return c
    return candidates[0] if candidates else p


MIGRATION_ACTOR = "okf-migrate/0.3"


def _moment(value):
    from datetime import datetime, timezone

    text = str(value or "").strip()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        text += "T00:00:00+00:00"
    try:
        moment = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def trust_tier(fm: dict) -> str:
    """OKF v0.3 section 5.3: only verified events at or after generated.at count (#365)."""
    gen = fm.get("generated")
    gen_at = _moment(gen.get("at")) if isinstance(gen, dict) else None
    events = fm.get("verified")
    current = []
    for event in events if isinstance(events, list) else []:
        if not isinstance(event, dict) or not event.get("by") or not event.get("at"):
            continue
        at = _moment(event["at"])
        if at is None or (gen_at is not None and at < gen_at):
            continue
        current.append(str(event["by"]))
    if any(by.startswith("human:") for by in current):
        return "human-reviewed"
    return "machine-confirmed" if current else "unverified"


_TRUST_KEYS = {"verified", "generated", "author", "timestamp"}


def to_v03_trust(fm: dict, previous: dict | None = None, previous_body: str | None = None,
                 body: str | None = None) -> dict:
    """Writers still build v0.2-style dicts. Store OKF v0.3 shapes (#365).

    author/timestamp become generated {by, at}. verified: false and a boolean
    generated leave no event. A legacy verified: true is carried forward as a
    current event by okf-migrate/0.3, never as a human. generated.at keeps its
    previous value when the meaning (other keys and body) is unchanged, and
    earlier verified events are kept as history.
    """
    out = dict(fm)
    author = out.pop("author", None)
    stamp = out.pop("timestamp", None)
    gen = out.get("generated")
    if not isinstance(gen, dict):
        out.pop("generated", None)
        if author or stamp:
            gen = {"by": author or ACTOR, "at": stamp or _now_iso()}
            out["generated"] = gen
    ver = out.get("verified")
    if ver is True:
        at = gen.get("at") if isinstance(gen, dict) else _now_iso()
        out["verified"] = [{"by": MIGRATION_ACTOR, "at": at}]
    elif not isinstance(ver, list):
        out.pop("verified", None)
    if previous:
        prev_gen = previous.get("generated")
        same = (
            previous_body is not None and body is not None and previous_body.strip() == body.strip()
            and {k: v for k, v in previous.items() if k not in _TRUST_KEYS} == {k: v for k, v in out.items() if k not in _TRUST_KEYS}
        )
        if same and isinstance(prev_gen, dict) and prev_gen.get("at"):
            out["generated"] = prev_gen
        prev_ver = previous.get("verified")
        if isinstance(prev_ver, list) and "verified" not in out:
            out["verified"] = prev_ver
        elif prev_ver is True and "verified" not in out:
            out["verified"] = [{"by": MIGRATION_ACTOR, "at": (prev_gen or {}).get("at") or _now_iso()}]
    return out


def is_protected(fm: dict) -> bool:
    """ADR-004 write guard. Any recorded review protects the node (#365 keeps this)."""
    ver = fm.get("verified")
    if ver is True or (isinstance(ver, list) and any(isinstance(e, dict) and e.get("by") for e in ver)):
        return True
    return (review_state(fm) or "") in PROTECTED_STATUS


def _needs_quote(s: str) -> bool:
    if s == "" or s[0] in " &*!|>%@`'\"" or s.strip() != s:
        return True
    if s.lower() in {"true", "false", "null", "yes", "no", "on", "off"}:
        return True
    if any(c in s for c in "\n#{}[]"):
        return True
    if s.startswith("-") or s.startswith(":"):
        return True
    if ": " in s:
        return True
    if s.rstrip().endswith(":"):
        return True
    if yaml is not None:
        try:
            loaded = yaml.safe_load(s)
        except Exception:
            return True
        if not isinstance(loaded, str):
            return True
    elif re.fullmatch(r"\d{4}-\d{2}-\d{2}([Tt ][\d:.]+(Z|[+-]\d{2}:?\d{2})?)?", s):
        return True
    elif re.fullmatch(r"-?\d+(\.\d+)?([eE][+-]?\d+)?", s):
        return True
    return False


def yaml_scalar(v) -> str:
    if isinstance(v, datetime):
        return json.dumps(_coerce_yaml_types(v), ensure_ascii=False)
    if isinstance(v, date):
        return json.dumps(v.isoformat(), ensure_ascii=False)
    if v is True:
        return "true"
    if v is False:
        return "false"
    if v is None:
        return "null"
    if isinstance(v, int) and not isinstance(v, bool):
        return str(v)
    if isinstance(v, float):
        return str(v)
    s = str(v)
    if _needs_quote(s):
        return json.dumps(s, ensure_ascii=False)
    return s


def dump_frontmatter(fm: dict) -> str:
    keys = [k for k in KEY_ORDER if k in fm]
    keys.extend(k for k in fm if k not in keys and not str(k).startswith("_"))
    lines: list[str] = []
    for k in keys:
        v = fm[k]
        if isinstance(v, list):
            if not v:
                lines.append(f"{k}: []")
                continue
            if all(isinstance(x, dict) for x in v):
                lines.append(f"{k}:")
                for item in v:
                    first = True
                    for ik, iv in item.items():
                        prefix = "  - " if first else "    "
                        lines.append(f"{prefix}{ik}: {yaml_scalar(iv)}")
                        first = False
            elif any(c in str(x) for x in v for c in ",?:"):
                # inline [a, b] breaks on these: a comma splits it (PyYAML and okf-graph), ? and : confuse PyYAML flow
                lines.append(f"{k}:")
                lines.extend(f"  - {yaml_scalar(x)}" for x in v)
            else:
                inner = ", ".join(yaml_scalar(x) for x in v)
                lines.append(f"{k}: [{inner}]")
        elif isinstance(v, dict):
            lines.append(f"{k}:")
            for ik, iv in v.items():
                lines.append(f"  {ik}: {yaml_scalar(iv)}")
        else:
            lines.append(f"{k}: {yaml_scalar(v)}")
    return "\n".join(lines)


_MIRROR_LINE = re.compile(r"^- (?:([\w-]+): )?\[([^\]]+)\]\((/[^)\s]+\.md)\)$")


def _carry_mirror(previous_body, body: str, links: list) -> str:
    """Keep the body-link mirror from the last write (#369).

    Extractors rebuild a node body without its ``## Related`` mirror. The
    mirror lines for edges the node still has are carried over, so a rewrite
    with unchanged content stays byte-identical and keeps ``generated.at``.
    """
    if not previous_body:
        return body
    current = {link_target(link) for link in links}
    keep = []
    for line in previous_body.splitlines():
        m = _MIRROR_LINE.match(line.strip())
        if m and m.group(2) in current:
            keep.append({"target": m.group(3), "rel": m.group(1)})
    if not keep:
        return body
    new, _ = mirror_body(body, keep)
    return new


def ensure_root_index(knowledge: Path, *, dry_run: bool = False) -> str | None:
    """Give a knowledge tree with no root index.md one (OKF v0.3 section 8.1, #368).

    An empty tree declares okf_version "0.3" with license MIT. A tree that
    already holds notes declares "0.2": 0.3 is a promise about every file, and
    the OKF migration (second-brain-core okf_migrate.py) raises it once no
    file is held. Dot folders such as .github are not notes. An existing root
    is never touched. Returns the version written, or None.
    """
    knowledge = Path(knowledge)
    root = knowledge / "index.md"
    if root.exists() or root.is_symlink():
        return None
    populated = knowledge.is_dir() and any(
        not any(part.startswith(".") for part in p.relative_to(knowledge).parts)
        for p in knowledge.rglob("*.md")
    )
    version = "0.2" if populated else "0.3"
    if dry_run:
        return version
    knowledge.mkdir(parents=True, exist_ok=True)
    try:
        handle = root.open("x", encoding="utf-8")  # never overwrite a root written meanwhile
    except FileExistsError:
        return None
    with handle:
        handle.write(
            f'---\nokf_version: "{version}"\ntitle: Research knowledge\n'
            "description: Research sources, claims and findings captured by RKC.\n"
            f'license: MIT\ntimestamp: "{_now_iso()}"\n---\n\n'
            "# Research knowledge\n\nResearch nodes live under [research](/research/).\n"
        )
    return version


def write_okf(path: Path, fm: dict, body: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    body = (body or "").lstrip("\n")
    if body and not body.endswith("\n"):
        body += "\n"
    previous, previous_body = (None, None)
    if path.exists():
        try:
            previous, previous_body = parse_okf(path)
        except Exception:  # noqa: BLE001 - an unreadable file is replaced, as before
            previous, previous_body = None, None
    if isinstance(fm.get("links"), list):
        # #369: both target and to for one release.
        fm = {**fm, "links": transition_links(fm["links"])}
        body = _carry_mirror(previous_body, body, fm["links"])
    if fm.get("status") == "draft":
        fm = {k: v for k, v in fm.items() if k != REVIEW_KEY}
    fm = to_v03_status(fm)
    fm = to_v03_trust(fm, previous, previous_body, body)
    path.write_text(f"---\n{dump_frontmatter(fm)}\n---\n\n{body}", encoding="utf-8")


def add_link(path: Path, rel: str, target: str) -> bool:
    if rel not in OWNED_RELS:
        raise ValueError(f"unknown rel {rel!r}")
    fm, body = parse_okf(path)
    links = [l for l in (fm.get("links") or []) if isinstance(l, dict)]
    for link in links:
        if link.get("rel") == rel and link_target(link) == target:
            return False
    links.append({"rel": rel, "target": target})
    fm["links"] = links
    write_okf(path, fm, body)
    return True


def concept_dir(knowledge: Path, type_name: str, subject_slug: str | None = None, shard: bool = False) -> Path:
    folder = FOLDER_FOR[type_name]
    base = knowledge / "research" / folder
    if shard and type_name in {"Claim", "Evidence"} and subject_slug:
        return base / subject_slug
    return base


def _title_from_slug(value: str) -> str:
    return (value or "unsorted").replace("-", " ").strip().title() or "Unsorted"


def ensure_subject(knowledge: Path, subject_slug: str, title: str | None = None, *, dry_run: bool = False) -> tuple[str, Path | None, bool]:
    """Return (id, path, created). Path is None on dry-run create."""
    from rkc_ids import make_id, slug as make_slug

    subject_slug = make_slug(subject_slug)
    prefix = f"subject.{subject_slug}."
    for path, fm, _body in iter_type(knowledge, "Subject"):
        if (fm.get("id") or "").startswith(prefix):
            return fm["id"], path, False
    sid = make_id("Subject", subject_slug)
    path = concept_dir(knowledge, "Subject") / f"{sid}.md"
    if dry_run:
        return sid, None, True
    write_okf(
        path,
        {
            "type": "Subject",
            "id": sid,
            "title": title or _title_from_slug(subject_slug),
            "status": "draft",
            "verified": False,
            "generated": True,
            "truth_state": "proposed",
            "author": ACTOR,
            "timestamp": _now_iso(),
            "tags": ["extracted"],
            "links": [],
        },
        f"# {title or _title_from_slug(subject_slug)}\n",
    )
    return sid, path, True


def ensure_area(knowledge: Path, area_slug: str, title: str | None = None, *, dry_run: bool = False) -> tuple[str, Path | None, bool]:
    from rkc_ids import make_id, slug as make_slug

    area_slug = make_slug(area_slug)
    prefix = f"area.{area_slug}."
    for path, fm, _body in iter_type(knowledge, "ResearchArea"):
        if (fm.get("id") or "").startswith(prefix):
            return fm["id"], path, False
    aid = make_id("ResearchArea", area_slug)
    path = concept_dir(knowledge, "ResearchArea") / f"{aid}.md"
    if dry_run:
        return aid, None, True
    write_okf(
        path,
        {
            "type": "ResearchArea",
            "id": aid,
            "title": title or _title_from_slug(area_slug),
            "status": "draft",
            "verified": False,
            "generated": True,
            "truth_state": "proposed",
            "author": ACTOR,
            "timestamp": _now_iso(),
            "tags": ["extracted"],
            "links": [],
        },
        f"# {title or _title_from_slug(area_slug)}\n",
    )
    return aid, path, True


def _now_iso() -> str:
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _bundle_path(path: Path, root: Path) -> str:
    return "/" + path.resolve().relative_to(root.resolve()).as_posix()


def mirror_edges(root: Path, *, apply: bool = True) -> dict:
    """Mirror every resolvable edge as a body link (OKF v0.3 section 6.1, #369).

    RKC edges name node ids. Each id is resolved to its file, and the body
    gets a ``## Related`` line in bundle-root form for each edge it does not
    link yet. Only body lines are added; the frontmatter text is untouched.
    Returns counts and the files that changed (or would change).
    """
    by_id: dict[str, str] = {}
    nodes = []
    for path, fm, body in iter_okf(root, collect_errors=[]):
        nid = fm.get("id") or path.stem
        by_id[str(nid)] = _bundle_path(path, root)
        nodes.append((path, fm, body))
    changed, edges, unresolved = [], 0, 0
    for path, fm, body in nodes:
        links = []
        for link in fm.get("links") or []:
            dest = link_target(link)
            if not isinstance(dest, str) or not dest:
                continue
            edges += 1
            target = dest if dest.startswith("/") else by_id.get(dest)
            if not target:
                unresolved += 1
                continue
            links.append({"target": target, "rel": link.get("rel") if isinstance(link, dict) else None})
        rel_path = _bundle_path(path, root)
        new_body, added = mirror_body(body, links, rel_path)
        if not added:
            continue
        changed.append(rel_path)
        if apply:
            text = path.read_text(encoding="utf-8")
            head = text[: len(text) - len(body)] if body and text.endswith(body) else None
            if head is None:
                m = FM_RE.match(text)
                head = text[: m.start(2)] if m else ""
            path.write_text(head + new_body, encoding="utf-8")
    return {"nodes": len(nodes), "edges": edges, "unresolved": unresolved, "changed": changed}
