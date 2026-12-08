"""Rank pack neighbors on derived signals (planning-board #370, AI-XF section 7.2).

Asserted confidence drifts, so it only breaks ties. The order is:

1. trust tier (OKF v0.3 section 5.3): human-reviewed, machine-confirmed, unverified;
2. freshness: a past or unparseable ``stale_after`` is never fresh;
3. support: more inbound ``supports``/``evidenced_by`` edges first;
4. open contradictions: fewer inbound ``contradicts`` edges first;
5. asserted ``confidence`` (a number, or high/medium/low).

Ranking only reorders the neighbors at each hop. The pack bound (hops,
node count) is unchanged. Off by default: ``OKF_RANK=derived`` turns it on,
and it is promoted only after the retrieval lab measures a gain.

Zero dependencies. Vendored copies stay identical.
"""

from __future__ import annotations

import os
from datetime import datetime, timezone

TIER_RANK = {"human-reviewed": 0, "machine-confirmed": 1, "unverified": 2}
SUPPORT_RELS = ("supports", "evidenced_by")
CONTRA_RELS = ("contradicts",)
_WORDS = {"high": 0.9, "medium": 0.6, "med": 0.6, "low": 0.3}


def enabled() -> bool:
    return os.environ.get("OKF_RANK", "").strip().lower() == "derived"


def _moment(value):
    if not value:
        return None
    try:
        stamp = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return stamp if stamp.tzinfo else stamp.replace(tzinfo=timezone.utc)


def is_fresh(meta: dict, now: datetime | None = None) -> bool:
    raw = meta.get("stale_after") if isinstance(meta, dict) else None
    if raw in (None, ""):
        return True
    moment = _moment(raw)
    if moment is None:
        return False  # an unparseable value is never fresh
    return moment > (now or datetime.now(timezone.utc))


def confidence(meta: dict) -> float:
    value = meta.get("confidence") if isinstance(meta, dict) else None
    if isinstance(value, bool):
        return 0.0
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        word = value.strip().lower()
        if word in _WORDS:
            return _WORDS[word]
        try:
            return float(word)
        except ValueError:
            return 0.0
    return 0.0


def inbound_counts(edges) -> dict:
    """``edges``: iterable of (source, target, rel). Returns target -> {support, contra}."""
    out: dict = {}
    for _src, target, rel in edges:
        slot = out.setdefault(target, {"support": 0, "contra": 0})
        if rel in SUPPORT_RELS:
            slot["support"] += 1
        elif rel in CONTRA_RELS:
            slot["contra"] += 1
    return out


def signals(meta: dict, tier: str, counts: dict | None = None, now: datetime | None = None) -> dict:
    counts = counts or {}
    return {
        "tier": tier,
        "fresh": is_fresh(meta, now),
        "support": counts.get("support", 0),
        "contra": counts.get("contra", 0),
        "confidence": confidence(meta),
    }


def rank_key(sig: dict) -> tuple:
    return (
        TIER_RANK.get(sig["tier"], 2),
        0 if sig["fresh"] else 1,
        -sig["support"],
        sig["contra"],
        -sig["confidence"],
    )
