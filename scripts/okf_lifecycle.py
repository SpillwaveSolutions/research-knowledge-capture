"""Lifecycle words and retirement in OKF v0.3 shapes (planning-board #366).

OKF v0.3 section 5.4: ``status`` is ``draft``, ``stable`` or ``deprecated``.
Absent means ``stable``. Any other word "is not stable", so consumers that
filter to current knowledge drop the concept. ``superseded_by`` names the
replacement of a deprecated concept.

Our plugins used richer words. They keep them, verbatim, under their own
``x-`` key, and readers read that key first:

* ``x-sbc-record`` for write words (active, recorded, generated, ...);
* ``x-rkc-review`` for research review words (reviewed, accepted, ...).

Zero dependencies. Vendored copies (working-knowledge, RKC) stay identical.
"""

from __future__ import annotations

STATUSES = ("draft", "stable", "deprecated")
RECORD_KEY = "x-sbc-record"
REVIEW_KEY = "x-rkc-review"

# Legacy word -> OKF status. Words not listed are left alone and reported,
# so a checker can open a ticket instead of the migration guessing.
STATUS_MAP = {
    "active": "stable",
    "current": "stable",
    "recorded": "stable",
    "generated": "stable",
    "reviewed": "stable",
    "accepted": "stable",
    "verified": "stable",
    "stable": "stable",
    "draft": "draft",
    "proposed": "draft",
    "superseded": "deprecated",
    "rejected": "deprecated",
    "archived": "deprecated",
    "retired": "deprecated",
    "deprecated": "deprecated",
}


def map_status(word):
    """(OKF status, word to keep under the x- key or None). None status = unmapped."""
    if not isinstance(word, str) or not word.strip():
        return None, None
    key = word.strip().lower()
    new = STATUS_MAP.get(key)
    if new is None:
        return None, None
    return new, (None if word == new else word)


def write_status(word, *, default="stable"):
    """Status for a new write. ``active`` (the old default) carries no extra meaning."""
    if not word:
        return default, None
    new, keep = map_status(word)
    if new is None:
        return None, word
    if keep and keep.strip().lower() == "active":
        keep = None
    return new, keep


def review_word(meta: dict, key: str = REVIEW_KEY):
    """The plugin's own lifecycle word: the x- key first, then a legacy status."""
    if not isinstance(meta, dict):
        return None
    value = meta.get(key)
    if isinstance(value, str) and value:
        return value
    status = meta.get("status")
    return status if isinstance(status, str) else None


def is_current(meta: dict) -> bool:
    """OKF section 5.4: absent or stable is current; draft counts too for recall."""
    if not isinstance(meta, dict):
        return False
    status = meta.get("status")
    if status is None or status == "":
        return True
    word = str(status).strip().lower()
    if word in ("stable", "draft"):
        return True
    if word in STATUS_MAP:
        return STATUS_MAP[word] != "deprecated"
    return False


def superseded_by(meta: dict):
    """Replacement path of a deprecated concept, or None."""
    if not isinstance(meta, dict) or str(meta.get("status") or "").lower() != "deprecated":
        return None
    value = meta.get("superseded_by")
    return value if isinstance(value, str) and value else None


def follow(path: str, metas: dict, limit: int = 8) -> str:
    """Follow superseded_by from ``path`` to the current concept (cycle safe)."""
    seen = {path}
    current = path
    for _ in range(limit):
        nxt = superseded_by(metas.get(current) or {})
        if not nxt or nxt in seen:
            break
        seen.add(nxt)
        current = nxt
    return current
