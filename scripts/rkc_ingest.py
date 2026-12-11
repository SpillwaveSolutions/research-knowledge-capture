#!/usr/bin/env python3
"""Idempotent inbox ingest.

Hashes, archives, writes SourceDocument + ResearchTask shells.
Same bytes + prompt hash + extractor version returns existing nodes (ADR 004).
Optional --extract runs the Phase 2 extractor after the shell lands.

Lookup is O(1) via research/catalogs/ingest-index.json. The tree walk is a
rebuild path (--rebuild-index), not the per-file hot path.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from rkc_common import (
    add_link,
    ensure_area,
    ensure_root_index,
    ensure_subject,
    iter_type,
    link_target,
    mirror_edges,
    plugin_root,
    write_okf,
)
from rkc_ids import make_id, slug
from rkc_extract import EXTRACTOR_VERSION

INDEX_REL = Path("research") / "catalogs" / "ingest-index.json"
MAX_SOURCE_BYTES = 200 * 1024
MIN_SOURCE_BYTES = 1
FRONTMATTER = re.compile(r"\A---\r?\n.*?\r?\n---(?:\r?\n|$)", re.S)
VENDOR_CONVENTION = (
    "grok",
    "gemini",
    "claude",
    "deepseek",
    "chatgpt",
    "article",
    "perplexity",
    "unknown",
)


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    h.update(p.read_bytes())
    return h.hexdigest()


def ingest_key_for(digest: str, extractor_version: str, prompt_hash: str = "") -> str:
    raw = f"{digest}|{prompt_hash or ''}|{extractor_version}"
    return hashlib.sha256(raw.encode()).hexdigest()


def source_payload(text: str) -> str:
    t = text.replace("\r\n", "\n").replace("\r", "\n")
    m = FRONTMATTER.match(t)
    if m:
        t = t[m.end():]
    return t.strip()


def empty_reason(src: Path, min_source_bytes: int = MIN_SOURCE_BYTES) -> str | None:
    text = src.read_text(encoding="utf-8", errors="replace")
    payload = source_payload(text)
    if not payload:
        return "empty"
    if min_source_bytes and len(payload.encode("utf-8")) < min_source_bytes:
        return "below_min_source_bytes"
    return None


MD_LINK = re.compile(r"\[((?:[^\[\]]|\[[^\]]*\])*)\]\((https?://[^)\s]+)\)")
BARE_URL = re.compile(r"https?://[^\s<>()\[\]`'\"*]+")
REF_LINE = re.compile(r"^\s*(\d+)\.\s+\[")


def _clean_title(t: str) -> str:
    t = re.sub(r"\\(.)", r"\1", t).replace("**", "").replace("`", "")
    # ponytail: "---" in a frontmatter value breaks split("---") parsers (account-management#6 family)
    return re.sub(r"-{3,}", "--", " ".join(t.split()))


def extract_resources(text: str) -> list[dict]:
    """URLs the source cites, first-seen order. ref = number in a numbered source list."""
    seen: dict[str, dict] = {}

    def add(url: str, title: str, ref: int | None) -> None:
        url = url.rstrip(".,;:")
        r = seen.setdefault(url, {"url": url})
        if title and not r.get("title"):
            r["title"] = title
        if ref is not None and "ref" not in r:
            r["ref"] = ref

    for line in source_payload(text).splitlines():
        num = REF_LINE.match(line)
        spans = []
        for i, m in enumerate(MD_LINK.finditer(line)):
            spans.append(m.span())
            add(m.group(2), _clean_title(m.group(1)), int(num.group(1)) if num and i == 0 else None)
        for m in BARE_URL.finditer(line):
            if not any(a <= m.start() < b for a, b in spans):
                add(m.group(0), "", None)
    return list(seen.values())


def resources_section(resources: list[dict]) -> str:
    """Body list of the resources: [ref] title, then the URL."""
    if not resources:
        return ""
    rows = []
    for r in resources:
        ref = f"[{r['ref']}] " if "ref" in r else ""
        title = f"{r['title']}: " if r.get("title") else ""
        rows.append(f"- {ref}{title}<{r['url']}>")
    return "\n## Resources\n\n" + "\n".join(rows) + "\n"


def backfill_resources(knowledge: Path, subject: str | None = None, *, dry_run: bool = False) -> dict:
    """Add `resources` to SourceDocuments written before 0.2.10. Ingest never backfills.

    Reads each source's archived asset. Skips sources that already have the key,
    protected sources, and sources whose asset is missing. subject=None means all.
    """
    from rkc_common import is_protected, parse_okf, resolve_asset

    out = {"updated": [], "skipped": []}
    prefix = f"source.{subject}." if subject else ""
    for p, fm, _body in iter_type(knowledge, "SourceDocument"):
        if not str(fm.get("id", "")).startswith(prefix):
            continue
        if "resources" in fm:
            continue
        if is_protected(fm):
            out["skipped"].append({"id": fm.get("id"), "why": "protected"})
            continue
        asset = resolve_asset(knowledge, fm.get("asset_path", ""))
        if not asset.is_file():
            out["skipped"].append({"id": fm.get("id"), "why": "asset missing"})
            continue
        resources = extract_resources(asset.read_text(encoding="utf-8", errors="replace"))
        if not dry_run:
            fm, body = parse_okf(p)
            fm["resources"] = [r["url"] for r in resources]
            write_okf(p, fm, body.rstrip("\n") + "\n" + resources_section(resources))
        out["updated"].append({"id": fm.get("id"), "resources": len(resources)})
    return out


RESOURCE_LINE = re.compile(r"^-\s+(?P<title>.*?):\s+(?P<url>https?://\S+)\s*$")


def read_resources_file(path: Path) -> list[dict]:
    """`- Title: https://url` lines, in order, up to a `# Not found` heading."""
    out: list[dict] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip().lower().startswith("# not found"):
            break
        m = RESOURCE_LINE.match(line.strip())
        if m and m.group("url") not in {r["url"] for r in out}:
            out.append({"url": m.group("url").rstrip(".,;"), "title": _clean_title(m.group("title"))})
    return out


def set_resources(knowledge: Path, source_hash: str, resources: list[dict], *, dry_run: bool = False) -> dict:
    """Give an existing SourceDocument a looked-up resource list.

    For a dump that cites works by name with no URLs, so ingest and the backfill
    found none. Writes only when the source has no resources yet; a protected
    source is skipped. Matches by source_hash, so one call covers every copy.
    """
    from rkc_common import is_protected, parse_okf

    want = source_hash if source_hash.startswith("sha256:") else f"sha256:{source_hash}"
    out = {"updated": [], "skipped": []}
    for p, fm, _body in iter_type(knowledge, "SourceDocument"):
        if fm.get("source_hash") != want:
            continue
        if fm.get("resources"):
            out["skipped"].append({"id": fm.get("id"), "why": "already has resources"})
            continue
        if is_protected(fm):
            out["skipped"].append({"id": fm.get("id"), "why": "protected"})
            continue
        if not dry_run:
            fm, body = parse_okf(p)
            fm["resources"] = [r["url"] for r in resources]
            write_okf(p, fm, body.rstrip("\n") + "\n" + resources_section(resources))
        out["updated"].append({"id": fm.get("id"), "resources": len(resources)})
    return out


def source_title(src: Path) -> str:
    if src.stem.lower() in {"index", "readme"} and src.parent.name not in {"", ".", "/"}:
        return f"{src.parent.name}/{src.name}"
    return src.name


def index_path(knowledge: Path) -> Path:
    return knowledge / INDEX_REL


def load_ingest_index(knowledge: Path) -> dict:
    p = index_path(knowledge)
    if not p.exists():
        return {"version": 1, "keys": {}}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {"version": 1, "keys": {}}
    if not isinstance(data, dict):
        return {"version": 1, "keys": {}}
    data.setdefault("version", 1)
    data.setdefault("keys", {})
    return data


def save_ingest_index(knowledge: Path, index: dict) -> None:
    p = index_path(knowledge)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(index, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def rebuild_ingest_index(knowledge: Path) -> dict:
    """Scan sources + tasks only. Does not parse claims or evidence."""
    task_by_source: dict[str, str] = {}
    for _path, fm, _body in iter_type(knowledge, "ResearchTask"):
        tid = fm.get("id")
        for link in fm.get("links") or []:
            if isinstance(link, dict) and link.get("rel") == "ingested_from" and link_target(link):
                task_by_source[link_target(link)] = tid
    keys = {}
    for _path, fm, _body in iter_type(knowledge, "SourceDocument"):
        key = fm.get("ingest_key")
        if not key:
            continue
        sid = fm.get("id")
        keys[key] = {
            "source_id": sid,
            "task_id": task_by_source.get(sid),
            "sha256": (fm.get("source_hash") or "").split(":")[-1],
            "asset_path": fm.get("asset_path"),
            "ingest_key": key,
            "prompt_hash": fm.get("prompt_hash") or "",
            "ingest_version": str(fm.get("ingest_version") or ""),
        }
    index = {"version": 1, "keys": keys}
    save_ingest_index(knowledge, index)
    return index


class IngestSession:
    def __init__(self, knowledge: Path, *, rebuild: bool = False, dry_run: bool = False):
        self.knowledge = knowledge
        self.dry_run = dry_run
        if rebuild and not dry_run:
            self.index = rebuild_ingest_index(knowledge)
        else:
            self.index = load_ingest_index(knowledge)
        self.dirty = False
        self.extract_idx = None

    def find(self, ingest_key: str) -> dict | None:
        row = (self.index.get("keys") or {}).get(ingest_key)
        if not row:
            return None
        return {**row, "idempotent": True}

    def find_other_version(self, digest: str, prompt_hash: str, extractor_version: str) -> dict | None:
        want_ph = prompt_hash or ""
        want_ver = str(extractor_version)
        for key, row in (self.index.get("keys") or {}).items():
            if (row.get("sha256") or "") != digest:
                continue
            stored_ph = row.get("prompt_hash")
            if stored_ph is None:
                if want_ph:
                    continue
            elif stored_ph != want_ph:
                continue
            stored_ver = str(row.get("ingest_version") or "")
            if stored_ver == want_ver:
                continue
            return {**row, "ingest_key": key}
        return None

    def record(self, ingest_key: str, row: dict) -> None:
        self.index.setdefault("keys", {})[ingest_key] = {
            "source_id": row.get("source_id"),
            "task_id": row.get("task_id"),
            "sha256": row.get("sha256"),
            "asset_path": row.get("asset_path"),
            "ingest_key": ingest_key,
            "prompt_hash": row.get("prompt_hash") or "",
            "ingest_version": str(row.get("ingest_version") or ""),
        }
        self.dirty = True

    def flush(self) -> None:
        if self.dry_run or not self.dirty:
            return
        save_ingest_index(self.knowledge, self.index)
        self.dirty = False


def find_existing(knowledge: Path, ingest_key: str, session: IngestSession | None = None) -> dict | None:
    sess = session or IngestSession(knowledge)
    return sess.find(ingest_key)


def _link_spine(subject_path: Path | None, task_id: str, area: str | None, knowledge: Path, subject_id: str, dry_run: bool) -> dict:
    out = {"subject_id": subject_id, "area_id": None}
    if dry_run:
        return out
    if subject_path and task_id:
        add_link(subject_path, "has_task", task_id)
    if area:
        aid, apath, _created = ensure_area(knowledge, area)
        out["area_id"] = aid
        if apath and subject_id:
            add_link(apath, "has_subject", subject_id)
    return out


def ingest_file(
    src: Path,
    knowledge: Path,
    vendor: str,
    subject: str,
    extractor_version: str | None = None,
    prompt_hash: str = "",
    extract: bool = False,
    subject_id: str | None = None,
    overlay: dict | None = None,
    dry_run: bool = False,
    shard: bool = True,
    source_kind: str = "deep_research",
    area: str | None = None,
    session: IngestSession | None = None,
    max_source_bytes: int = MAX_SOURCE_BYTES,
    max_candidates: int = 400,
    force_large: bool = False,
    allow_reextract: bool = False,
    subject_title: str | None = None,
    min_source_bytes: int = MIN_SOURCE_BYTES,
):
    knowledge = Path(knowledge)
    sess = session or IngestSession(knowledge, dry_run=dry_run)
    extractor_version = extractor_version or EXTRACTOR_VERSION
    digest = sha256_file(src)
    ingest_key = ingest_key_for(digest, extractor_version, prompt_hash)
    subject = slug(subject)
    title = source_title(src)
    origin = str(src.resolve())
    subj_title = (subject_title or "").strip() or None
    existing = sess.find(ingest_key)
    if existing:
        # A replay of an ingested source still gives a tree with no root one (#368 review 4).
        ensure_root_index(knowledge, dry_run=dry_run)
        sid, spath, _ = ensure_subject(knowledge, subject, subj_title, dry_run=dry_run)
        existing["subject_id"] = existing.get("subject_id") or sid
        spine = _link_spine(spath, existing.get("task_id"), area, knowledge, sid, dry_run)
        existing.update(spine)
        if extract and overlay:
            existing["extract"] = _run_extract(
                knowledge,
                existing.get("asset_path"),
                vendor,
                subject,
                existing.get("subject_id") or subject_id or sid,
                existing.get("source_id"),
                existing.get("task_id"),
                overlay,
                extractor_version,
                prompt_hash,
                shard,
                dry_run,
                sess,
                max_source_bytes,
                max_candidates,
                force_large,
            )
        elif extract:
            existing["extract"] = {"ok": True, "skipped": "idempotent"}
        return existing

    skip = empty_reason(src, min_source_bytes)
    if skip:
        return {
            "skipped": skip,
            "title": title,
            "origin_path": origin,
            "sha256": digest,
            "ingest_key": ingest_key,
            "idempotent": False,
        }

    # After the source hash and the empty-source skip, so a skipped ingest, or
    # one whose source cannot be read, leaves no root behind (#368 review 3),
    # and before ingest writes
    # anything new, so its own files never count as notes (#368).
    ensure_root_index(knowledge, dry_run=dry_run)
    hash_hit = sess.find_other_version(digest, prompt_hash, extractor_version)
    if hash_hit and not allow_reextract:
        hit = hash_hit
        sid, spath, _ = ensure_subject(knowledge, subject, subj_title, dry_run=dry_run)
        spine = _link_spine(spath, hit.get("task_id"), area, knowledge, sid, dry_run)
        out = {
            **hit,
            "idempotent": True,
            "existing_other_version": True,
            "subject_id": sid,
            "origin_path": origin,
            "title": title,
        }
        out.update(spine)
        if extract:
            out["extract"] = {"ok": True, "skipped": "existing_other_version"}
        return out

    asset_dir = knowledge / "research" / "source-assets" / digest
    if not dry_run:
        asset_dir.mkdir(parents=True, exist_ok=True)
    dest = asset_dir / ("original" + (src.suffix or ".md"))
    if not dry_run and not dest.exists():
        shutil.copy2(src, dest)
    rel_asset = f"research/source-assets/{digest}/{dest.name}"
    source_id = make_id("SourceDocument", subject)
    task_id = make_id("ResearchTask", subject)
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    sid, spath, _created = ensure_subject(knowledge, subject, subj_title, dry_run=dry_run)
    subject_id = subject_id or sid
    if not dry_run:
        resources = extract_resources(src.read_text(encoding="utf-8", errors="replace"))
        src_md = knowledge / "research" / "sources" / f"{source_id}.md"
        write_okf(
            src_md,
            {
                "type": "SourceDocument",
                "id": source_id,
                "title": title,
                "status": "draft",
                "verified": False,
                "generated": True,
                "vendor": vendor,
                "source_kind": source_kind,
                "source_hash": f"sha256:{digest}",
                "asset_path": rel_asset,
                "original_filename": src.name,
                "origin_path": origin,
                "captured_at": now,
                "ingest_version": str(extractor_version),
                "ingest_key": ingest_key,
                "prompt_hash": prompt_hash or "",
                # ponytail: URL strings only. okf-graph's frontmatter parser reads list-of-maps under links: alone
                "resources": [r["url"] for r in resources],
            },
            f"Archived dump `{src.name}`.\n" + resources_section(resources),
        )
        task_md = knowledge / "research" / "tasks" / f"{task_id}.md"
        write_okf(
            task_md,
            {
                "type": "ResearchTask",
                "id": task_id,
                "title": f"Ingest {title}",
                "status": "draft",
                "verified": False,
                "generated": True,
                "vendor": vendor,
                "links": [{"rel": "ingested_from", "target": source_id}],
            },
            "Shell task created by rkc_ingest. Extractor should add Findings/Claims.\n",
        )
    spine = _link_spine(spath, task_id, area, knowledge, subject_id, dry_run)
    result = {
        "source_id": source_id,
        "task_id": task_id,
        "sha256": digest,
        "ingest_key": ingest_key,
        "idempotent": False,
        "asset_path": rel_asset,
        "origin_path": origin,
        "title": title,
        "subject_id": subject_id,
        "area_id": spine.get("area_id"),
        "prompt_hash": prompt_hash or "",
        "ingest_version": str(extractor_version),
    }
    if not dry_run:
        sess.record(ingest_key, result)
        sess.flush()
    if extract:
        result["extract"] = _run_extract(
            knowledge,
            rel_asset,
            vendor,
            subject,
            subject_id,
            source_id,
            task_id,
            overlay,
            extractor_version,
            prompt_hash,
            shard,
            dry_run,
            sess,
            max_source_bytes,
            max_candidates,
            force_large,
        )
    return result


def _run_extract(
    knowledge,
    asset_path,
    vendor,
    subject,
    subject_id,
    source_id,
    task_id,
    overlay,
    extractor_version,
    prompt_hash,
    shard,
    dry_run,
    session: IngestSession | None,
    max_source_bytes,
    max_candidates,
    force_large,
):
    from rkc_extract import EXTRACTOR_VERSION, run_extract

    return run_extract(
        knowledge=knowledge,
        asset_path=asset_path,
        subject_id=subject_id,
        subject_slug=subject,
        vendor=vendor,
        source_id=source_id,
        task_id=task_id,
        overlay=overlay,
        extractor_version=extractor_version or EXTRACTOR_VERSION,
        prompt_hash=prompt_hash,
        shard=shard,
        dry_run=dry_run,
        idx=None if session is None else session.extract_idx,
        session=session,
        max_source_bytes=max_source_bytes,
        max_candidates=max_candidates,
        force_large=force_large,
    )


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("inbox", type=Path, nargs="?")
    ap.add_argument("--knowledge", type=Path, default=plugin_root() / "sample-knowledge")
    ap.add_argument("--vendor", default="grok", help="Free text. Convention: " + ", ".join(VENDOR_CONVENTION))
    ap.add_argument("--subject", default="unsorted")
    ap.add_argument("--subject-title", default=None, help="Human-readable Subject title. Default: slug words, title-cased.")
    ap.add_argument("--subject-id", default=None)
    ap.add_argument("--area", default=None, help="ResearchArea slug. Created if missing; linked via has_subject.")
    ap.add_argument("--source-kind", default="deep_research")
    ap.add_argument("--extractor-version", default=None)
    ap.add_argument("--prompt-hash", default="")
    ap.add_argument("--prompt-file", type=Path, default=None)
    ap.add_argument("--extract", action="store_true")
    ap.add_argument("--overlay", type=Path, default=None)
    ap.add_argument("--no-shard", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--rebuild-index", action="store_true")
    ap.add_argument("--allow-reextract", action="store_true", help="Write a second SourceDocument when source_hash exists under another extractor_version.")
    ap.add_argument("--max-source-bytes", type=int, default=MAX_SOURCE_BYTES)
    ap.add_argument("--min-source-bytes", type=int, default=MIN_SOURCE_BYTES)
    ap.add_argument("--max-candidates", type=int, default=400)
    ap.add_argument("--force-large", action="store_true")
    ap.add_argument("--errors-file", type=Path, default=None)
    ap.add_argument(
        "--backfill-resources",
        action="store_true",
        help="Add resources to existing SourceDocuments of --subject ('*' for all) and exit. No inbox.",
    )
    ap.add_argument(
        "--set-resources",
        type=Path,
        default=None,
        metavar="FILE",
        help="With --source-hash: set resources from FILE ('- Title: url' lines) on a source that has none, and exit.",
    )
    ap.add_argument("--source-hash", default=None, help="The SourceDocument source_hash that --set-resources targets.")
    args = ap.parse_args()
    if args.backfill_resources:
        subject = None if args.subject == "*" else slug(args.subject)
        print(json.dumps(backfill_resources(args.knowledge, subject, dry_run=args.dry_run), indent=2))
        return
    if args.set_resources:
        if not args.source_hash:
            ap.error("--set-resources needs --source-hash")
        found = read_resources_file(args.set_resources)
        print(json.dumps(set_resources(args.knowledge, args.source_hash, found, dry_run=args.dry_run), indent=2))
        return
    if args.inbox is None:
        ap.error("inbox is required unless --backfill-resources or --set-resources is set")
    prompt_hash = args.prompt_hash
    if args.prompt_file:
        prompt_hash = hashlib.sha256(args.prompt_file.read_bytes()).hexdigest()
    overlay = json.loads(args.overlay.read_text(encoding="utf-8")) if args.overlay else None
    extractor_version = args.extractor_version or EXTRACTOR_VERSION
    knowledge = args.knowledge
    session = IngestSession(knowledge, rebuild=args.rebuild_index, dry_run=args.dry_run)
    results = []
    errors = []
    skipped = []
    files = [args.inbox] if args.inbox.is_file() else sorted(args.inbox.rglob("*"))
    files = [f for f in files if f.is_file() and f.suffix.lower() in {".md", ".txt"}]
    total = len(files)
    for i, f in enumerate(files, 1):
        try:
            rec = ingest_file(
                f,
                knowledge,
                args.vendor,
                slug(args.subject),
                extractor_version,
                prompt_hash,
                extract=args.extract,
                subject_id=args.subject_id,
                overlay=overlay,
                dry_run=args.dry_run,
                shard=not args.no_shard,
                source_kind=args.source_kind,
                area=args.area,
                session=session,
                max_source_bytes=args.max_source_bytes,
                max_candidates=args.max_candidates,
                force_large=args.force_large,
                allow_reextract=args.allow_reextract,
                subject_title=args.subject_title,
                min_source_bytes=args.min_source_bytes,
            )
            if rec.get("skipped"):
                err = {"path": str(f), "error": rec["skipped"], "skipped": rec["skipped"]}
                errors.append(err)
                skipped.append({**err, "title": rec.get("title"), "sha256": rec.get("sha256")})
                print(
                    f"[rkc-ingest] {i}/{total} {f} SKIP {rec['skipped']}",
                    file=sys.stderr,
                )
                continue
            results.append(rec)
            ext = rec.get("extract") or {}
            n_claims = len(ext.get("new_claims") or [])
            skipped_ext = ext.get("skipped") or ""
            print(
                f"[rkc-ingest] {i}/{total} {f} subject={slug(args.subject)} "
                f"idempotent={rec.get('idempotent')} claims={n_claims}"
                + (f" skipped={skipped_ext}" if skipped_ext else ""),
                file=sys.stderr,
            )
        except Exception as e:
            if isinstance(e, (KeyboardInterrupt, SystemExit)):
                raise
            err = {"path": str(f), "error": str(e)}
            errors.append(err)
            print(f"[rkc-ingest] {i}/{total} {f} ERROR {e}", file=sys.stderr)
    session.flush()
    if not args.dry_run and results:
        mirrored = mirror_edges(knowledge)
        print(f"[rkc-ingest] body links mirrored in {len(mirrored['changed'])} nodes (#369)", file=sys.stderr)
    n_new = sum(1 for r in results if not r.get("idempotent"))
    n_idem = sum(1 for r in results if r.get("idempotent") and not r.get("existing_other_version"))
    n_other = sum(1 for r in results if r.get("existing_other_version"))
    print(
        f"[rkc-ingest] {n_new} ingested, {n_idem} idempotent, {n_other} existing at another extractor version, "
        f"{len(skipped)} skipped",
        file=sys.stderr,
    )
    err_path = args.errors_file
    if err_path is None and not args.dry_run:
        err_path = knowledge / "research" / "catalogs" / "ingest-errors.jsonl"
    if errors and err_path is not None:
        err_path.parent.mkdir(parents=True, exist_ok=True)
        with err_path.open("a", encoding="utf-8") as fh:
            for row in errors:
                fh.write(json.dumps(row) + "\n")
    print(json.dumps({"ingested": results, "errors": errors, "skipped": skipped}, indent=2, default=str))
    return 1 if errors and not results else 0


if __name__ == "__main__":
    raise SystemExit(main())
