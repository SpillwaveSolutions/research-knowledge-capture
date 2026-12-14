"""English stemmer for second-brain retrieval: Porter2 (Snowball English).

Stdlib only. Vendored byte-for-byte into each retriever (SAC, PKC, RKC, DEKC)
so the index side and the query side always run the same stemmer.

Why Porter2 and not the old suffix chopper: the old ``stem()`` stripped
"es" before "s" and never restored a final "e", so "table"/"tables",
"pipeline"/"pipelines", "class"/"classes", "process"/"processes",
"create"/"created" and "query"/"queries" (RKC) became different tokens and
never matched each other. Porter2 maps each of those pairs to one stem.

Checked word for word against ``snowballstemmer`` 2.2.0 (Snowball 2.x
English) on the 42,646 lowercase words of snowball-data's english/voc.txt:
no differences. Input is one lowercase ASCII word. Stopped words never
reach it; identifiers (``fct_orders``, ``gold.orders``) are indexed whole
by the callers and only their word parts are stemmed.
"""

from __future__ import annotations

from functools import lru_cache

__all__ = ["stem"]

_V = frozenset("aeiouy")
_DOUBLES = ("bb", "dd", "ff", "gg", "mm", "nn", "pp", "rr", "tt")
_LI_END = frozenset("cdeghkmnrt")
_EXCEPTIONS = {
    "skis": "ski", "skies": "sky", "dying": "die", "lying": "lie", "tying": "tie",
    "idly": "idl", "gently": "gentl", "ugly": "ugli", "early": "earli", "only": "onli",
    "singly": "singl", "sky": "sky", "news": "news", "howe": "howe", "atlas": "atlas",
    "cosmos": "cosmos", "bias": "bias", "andes": "andes",
}
_EXC_1A = frozenset(("inning", "outing", "canning", "herring", "earring", "proceed", "exceed", "succeed"))
_STEP2 = (
    ("ization", "ize"), ("ational", "ate"), ("fulness", "ful"), ("ousness", "ous"),
    ("iveness", "ive"), ("tional", "tion"), ("biliti", "ble"), ("lessli", "less"),
    ("entli", "ent"), ("ation", "ate"), ("alism", "al"), ("aliti", "al"), ("ousli", "ous"),
    ("iviti", "ive"), ("fulli", "ful"), ("enci", "ence"), ("anci", "ance"), ("abli", "able"),
    ("izer", "ize"), ("ator", "ate"), ("alli", "al"), ("bli", "ble"), ("ogi", "og"), ("li", ""),
)
_STEP3 = (
    ("ational", "ate"), ("tional", "tion"), ("alize", "al"), ("icate", "ic"), ("iciti", "ic"),
    ("ative", ""), ("ical", "ic"), ("ness", ""), ("ful", ""),
)
_STEP4 = (
    "ement", "ance", "ence", "able", "ible", "ment", "ant", "ent", "ism", "ate", "iti",
    "ous", "ive", "ize", "ion", "al", "er", "ic",
)


def _isv(c: str) -> bool:
    return c in _V


def _regions(w: str) -> tuple[int, int]:
    def after(start: int) -> int:
        for i in range(start + 1, len(w)):
            if not _isv(w[i]) and _isv(w[i - 1]):
                return i + 1
        return len(w)

    if w.startswith(("gener", "arsen")):
        r1 = 5
    elif w.startswith("commun"):
        r1 = 6
    else:
        r1 = after(0)
    return r1, after(r1 - 1) if r1 < len(w) else len(w)


def _short_syllable_end(w: str) -> bool:
    n = len(w)
    if n == 2:
        return _isv(w[0]) and not _isv(w[1])
    if n >= 3:
        return (not _isv(w[-3])) and _isv(w[-2]) and (not _isv(w[-1])) and w[-1] not in "wxY"
    return False


def _has_vowel(s: str) -> bool:
    return any(_isv(c) for c in s)


@lru_cache(maxsize=65536)
def stem(word: str) -> str:
    """Porter2 stem of one lowercase word."""
    w = word
    if len(w) <= 2:
        return w
    if w in _EXCEPTIONS:
        return _EXCEPTIONS[w]
    if w.startswith("'"):
        w = w[1:]
    if w.startswith("y"):
        w = "Y" + w[1:]
    w = "".join("Y" if c == "y" and i > 0 and _isv(w[i - 1]) else c for i, c in enumerate(w))
    r1, r2 = _regions(w)

    # Step 0
    for suf in ("'s'", "'s", "'"):
        if w.endswith(suf):
            w = w[: -len(suf)]
            break
    # Step 1a
    if w.endswith("sses"):
        w = w[:-2]
    elif w.endswith(("ied", "ies")):
        w = w[:-2] if len(w) > 4 else w[:-1]
    elif w.endswith(("us", "ss")):
        pass
    elif w.endswith("s"):
        if _has_vowel(w[:-2]):
            w = w[:-1]
    if w in _EXC_1A:
        return w
    # Step 1b
    for suf in ("eedly", "ingly", "edly", "eed", "ing", "ed"):
        if w.endswith(suf):
            if suf in ("eed", "eedly"):
                if len(w) - len(suf) >= r1:
                    w = w[: -len(suf)] + "ee"
            elif _has_vowel(w[: -len(suf)]):
                w = w[: -len(suf)]
                if w.endswith(("at", "bl", "iz")):
                    w += "e"
                elif w.endswith(_DOUBLES):
                    w = w[:-1]
                elif r1 >= len(w) and _short_syllable_end(w):
                    w += "e"
            break
    # Step 1c
    if len(w) > 2 and w[-1] in "yY" and not _isv(w[-2]):
        w = w[:-1] + "i"
    # Step 2
    for suf, rep in _STEP2:
        if w.endswith(suf):
            if len(w) - len(suf) >= r1:
                if suf == "ogi":
                    if w[-4:-3] == "l":
                        w = w[:-3] + rep
                elif suf == "li":
                    if w[-3:-2] in _LI_END and len(w) >= 3:
                        w = w[:-2]
                else:
                    w = w[: -len(suf)] + rep
            break
    # Step 3
    for suf, rep in _STEP3:
        if w.endswith(suf):
            if len(w) - len(suf) >= r1:
                if suf == "ative":
                    if len(w) - len(suf) >= r2:
                        w = w[:-5]
                else:
                    w = w[: -len(suf)] + rep
            break
    # Step 4
    for suf in _STEP4:
        if w.endswith(suf):
            if len(w) - len(suf) >= r2:
                if suf == "ion":
                    if w[-4:-3] in ("s", "t"):
                        w = w[:-3]
                else:
                    w = w[: -len(suf)]
            break
    # Step 5
    if w.endswith("e"):
        if len(w) - 1 >= r2 or (len(w) - 1 >= r1 and not _short_syllable_end(w[:-1])):
            w = w[:-1]
    elif w.endswith("l"):
        if len(w) - 1 >= r2 and w[-2:-1] == "l":
            w = w[:-1]
    return w.replace("Y", "y")
