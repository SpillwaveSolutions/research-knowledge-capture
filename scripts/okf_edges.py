"""Typed edges that OKF-only readers can follow (planning-board #369).

OKF consumers read body links only (OKF v0.3 section 6.1). Our typed edges
live in frontmatter ``links``. AI-XF section 6.4 asks for a body mirror, and
section 6.1 names the entry key ``to`` where we wrote ``target``.

This module is the one place that decides:

* which key holds an edge's destination (``target``, ``to`` or ``href``);
* the transition shape: every entry carries both ``target`` and ``to`` for
  one release, so old readers (``target``) and new ones (``to``) agree;
* the body mirror: each in-bundle edge also appears as a plain Markdown
  link, in bundle-root form, with spaces percent-encoded.

Zero dependencies. Vendored copies (working-knowledge) must stay identical.
"""

from __future__ import annotations

import posixpath
import re
from urllib.parse import quote, unquote

EDGE_KEYS = ("target", "to", "href")
RELATED_HEADING = "## Related"
_LINK = re.compile(r"\]\(\s*<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\s*\)")


class EdgeConflict(ValueError):
    """An entry names two different destinations under target and to."""


def edge_target(link) -> str | None:
    """The destination of one ``links`` entry, whatever key spells it."""
    if isinstance(link, str):
        return link or None
    if not isinstance(link, dict):
        return None
    for key in EDGE_KEYS:
        value = link.get(key)
        if isinstance(value, str) and value:
            return value
    return None


def transition_link(link):
    """Return the entry with both ``target`` and ``to`` set to one value.

    Other keys and their order are kept. ``to`` goes right after ``target``.
    A string entry or an entry with no destination is returned unchanged.
    """
    if not isinstance(link, dict):
        return link
    target, to = link.get("target"), link.get("to")
    if isinstance(target, str) and isinstance(to, str) and target and to and target != to:
        raise EdgeConflict(f"links entry names target {target!r} and to {to!r}")
    dest = target or to
    if not (isinstance(dest, str) and dest):
        return link
    if link.get("target") == dest and link.get("to") == dest:
        return link
    out = {}
    if "target" not in link:
        out["target"] = dest
        out["to"] = dest
    for key, value in link.items():
        if key == "to":
            continue
        out[key] = value
        if key == "target":
            out["to"] = dest
    return out


def transition_links(links):
    if not isinstance(links, list):
        return links
    return [transition_link(link) for link in links]


def same_edges(old, new) -> bool:
    """True when new differs from old only by the added transition key."""
    if not isinstance(old, list) or not isinstance(new, list) or len(old) != len(new):
        return old == new
    for i, a in enumerate(old):
        b = new[i]
        if isinstance(a, dict) and isinstance(b, dict):
            if edge_target(a) != edge_target(b):
                return False
            rest_a = {k: v for k, v in a.items() if k not in ("target", "to")}
            rest_b = {k: v for k, v in b.items() if k not in ("target", "to")}
            if rest_a != rest_b:
                return False
        elif a != b:
            return False
    return True


def in_bundle(target) -> bool:
    """A bundle-root Markdown path, such as ``/concepts/x.md``."""
    if not isinstance(target, str) or not target.startswith("/") or target.startswith("//"):
        return False
    path = target.split("#", 1)[0]
    return path.endswith(".md")


def _normalize(target: str, rel_path: str | None) -> str | None:
    if "://" in target or target.startswith(("mailto:", "#")):
        return None
    path = unquote(target.split("#", 1)[0])
    if not path.endswith(".md"):
        return None
    if not path.startswith("/"):
        if rel_path is None:
            return None
        base = posixpath.dirname(rel_path) or "/"
        path = posixpath.join(base, path)
    norm = posixpath.normpath(path)
    return norm if norm.startswith("/") else "/" + norm


def body_link_targets(body: str, rel_path: str | None = None) -> set[str]:
    """Bundle-root paths of every Markdown body link, absolute or relative.

    ``rel_path`` is the linking file's own bundle-root path, used to resolve
    relative links such as ``../decisions/x.md``.
    """
    found = set()
    for raw in _LINK.findall(body or ""):
        path = _normalize(raw, rel_path)
        if path:
            found.add(path)
    return found


def encode_target(target: str) -> str:
    path, sep, anchor = target.partition("#")
    return quote(path, safe="/-._~!$&'*+,;=:@") + (sep + anchor if sep else "")


def mirror_line(link) -> str | None:
    dest = edge_target(link)
    if dest is None or not in_bundle(dest):
        return None
    rel = link.get("rel") if isinstance(link, dict) else None
    label = posixpath.splitext(posixpath.basename(dest.split("#", 1)[0]))[0] or dest
    prefix = f"{rel}: " if isinstance(rel, str) and rel else ""
    return f"- {prefix}[{label}]({encode_target(dest)})"


def mirror_body(body: str, links, rel_path: str | None = None) -> tuple[str, list[str]]:
    """Add a body link for each in-bundle edge the body does not link yet.

    Returns (new body, added lines). Existing text is never changed. New
    lines go at the end of an existing ``## Related`` section, or into a new
    one at the end of the body.
    """
    if not isinstance(links, list):
        return body, []
    have = body_link_targets(body, rel_path)
    added, wanted = [], set()
    for link in links:
        dest = edge_target(link)
        if dest is None or not in_bundle(dest):
            continue
        key = _normalize(dest, None)
        if key in have or key in wanted:
            continue
        line = mirror_line(link)
        if line:
            wanted.add(key)
            added.append(line)
    if not added:
        return body, []
    text = (body or "").rstrip("\n")
    lines = text.split("\n") if text else []
    start = next((i for i, line in enumerate(lines) if line.strip() == RELATED_HEADING), None)
    if start is None:
        block = [RELATED_HEADING, ""] + added
        new = text + ("\n\n" if text else "") + "\n".join(block) + "\n"
        return new, [RELATED_HEADING] + added
    end = start + 1
    while end < len(lines) and not re.match(r"^#{1,2} ", lines[end]):
        end += 1
    insert_at = end
    while insert_at > start + 1 and not lines[insert_at - 1].strip():
        insert_at -= 1
    if insert_at == start + 1:
        new_lines = lines[: start + 1] + [""] + added + lines[start + 1 :]
    else:
        new_lines = lines[:insert_at] + added + lines[insert_at:]
    return "\n".join(new_lines) + "\n", added


def missing_mirrors(meta: dict, body: str, rel_path: str | None = None) -> list[str]:
    """In-bundle edge destinations that no body link reaches."""
    have = body_link_targets(body, rel_path)
    out = []
    for link in meta.get("links") or [] if isinstance(meta, dict) else []:
        dest = edge_target(link)
        if dest is not None and in_bundle(dest) and _normalize(dest, None) not in have:
            out.append(dest)
    return out


def strip_mirror(body: str, links) -> str:
    """Body without the generated mirror lines, for packs that list edges anyway.

    Only lines that exactly match ``mirror_line`` for a current edge are
    removed, and the ``## Related`` heading only when nothing else is under
    it. Hand-written text is never touched. Keeps pack tokens flat (#369).
    """
    if not isinstance(links, list) or not body:
        return body
    generated = {line for line in (mirror_line(link) for link in links) if line}
    if not generated:
        return body
    lines = [line for line in body.split("\n") if line.rstrip() not in generated]
    out = []
    i = 0
    while i < len(lines):
        if lines[i].strip() == RELATED_HEADING:
            j = i + 1
            while j < len(lines) and not lines[j].strip():
                j += 1
            if j == len(lines) or re.match(r"^#{1,2} ", lines[j]):
                i = j
                continue
        out.append(lines[i])
        i += 1
    return "\n".join(out).rstrip("\n") + ("\n" if body.endswith("\n") else "")
