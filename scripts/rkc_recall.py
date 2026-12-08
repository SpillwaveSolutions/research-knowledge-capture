#!/usr/bin/env python3
"""Find a directly stated count through a packed Finding, Claim and archived Evidence."""
import argparse
import hashlib
import json
import re
from pathlib import Path

from rkc_common import link_target, parse_okf, review_state, trust_tier
from rkc_pack import pack
from rkc_search import search


def targets(node, relation):
    return [link_target(edge) for edge in node.get("links", [])
            if isinstance(edge, dict) and edge.get("rel") == relation and link_target(edge)]


def archived_count(root, evidence, subject, unit):
    loc = evidence.get("locator") or {}
    if not isinstance(loc, dict) or evidence.get("verbatim") is not True or loc.get("variant") != "line_range":
        return None
    digest = str(evidence.get("source_hash", "")).removeprefix("sha256:")
    if not re.fullmatch("[0-9a-f]{64}", digest):
        return None
    archive = root / "research" / "source-assets" / digest
    asset_path = loc.get("asset_path")
    if not isinstance(asset_path, str) or not asset_path:
        return None
    file = (root / asset_path).resolve()
    if not file.is_relative_to(archive) or not file.is_file():
        return None
    data = file.read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        return None
    lines = data.decode("utf-8").splitlines()
    start, end = loc.get("start_line"), loc.get("end_line")
    if not isinstance(start, int) or not isinstance(end, int) or not 1 <= start <= end <= len(lines):
        return None
    span = lines[start - 1:end]
    if " ".join(" ".join(span).split()) != " ".join(str(evidence.get("text", "")).split()):
        return None
    for number, line in enumerate(span, start):
        if matches_count(line, subject, unit):
            return line.strip(), f"{file.relative_to(root)}:{number}"
    return None


def recall(root, subject, unit):
    card = dict(answer=ABSTENTION, source=None, fit="low", next="need-layer1-search", pack=None)
    # One extra candidate distinguishes an exhausted search from truncated results.
    hits, _ = search(root, f"{subject} {unit}", types=["Finding"], limit=6)
    if len(hits) > 5:
        card["next"] = "deepen"
        return card
    matches = {}
    for hit in hits:
        if hit["status"] in {"rejected", "superseded"}:
            continue
        result = pack(root, hit["id"])
        totals = dict(hops=result["max_hops"], nodes=len(result["nodes"]),
                      tokens=result["tokens"], budget=result["token_budget"])
        card["pack"] = totals
        records = {}
        for node in result["nodes"]:
            file = (root / node["path"].lstrip("/")).resolve()
            if file.is_relative_to(root):
                records[node["id"]] = parse_okf(file)[0]
        for claim_id in targets(records.get(hit["id"], {}), "asserts"):
            claim = records.get(claim_id, {})
            if claim.get("type") != "Claim" or review_state(claim) in {"rejected", "superseded"}:
                continue
            for evidence_id in targets(claim, "evidenced_by"):
                evidence = records.get(evidence_id, {})
                if evidence.get("type") != "Evidence" or review_state(evidence) in {"rejected", "superseded"}:
                    continue
                found = archived_count(root, evidence, subject, unit)
                if found:
                    answer, source = found
                    matches.setdefault(answer, dict(answer=answer, source=source, fit="high", next="stay",
                                                    pack=totals, finding=hit["id"], claim=claim_id, evidence=evidence_id,
                                                    trust=trust_tier(records.get(hit["id"], {}))))
    return next(iter(matches.values())) if len(matches) == 1 else card


# A count must modify the requested unit. Other numbers on the line are unrelated.
NUMBER = r"(?:\d+(?:[.,]\d+)*|zero|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred|thousand|million|billion)"
ABSTENTION = "I could not verify the requested count in the local sources."


def matches_count(line, subject, unit):
    subject_pattern = r"\b" + re.escape(subject) + r"\b"
    count_pattern = r"\b" + NUMBER + r"\s+" + re.escape(unit) + r"\b"
    return re.search(subject_pattern, line, re.I) and re.search(count_pattern, line, re.I)


def render(card):
    text = card["answer"]
    if card["source"]:
        text += f' ({card["source"]})'
    lines = [text, f'Fit: {card["fit"]}', f'Next: {card["next"]}']
    if card["pack"]:
        lines.append("Pack: hops={hops} nodes={nodes} tokens={tokens}/{budget}".format(**card["pack"]))
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--subject", required=True, help="Subject phrase from the question")
    parser.add_argument("--unit", required=True, help="Unit being counted, as written in the question")
    parser.add_argument("--json", action="store_true", help="Return raw retrieval fields")
    args = parser.parse_args()
    if not args.root.is_dir() or not args.subject.strip() or not args.unit.strip():
        parser.error("a local bundle, subject and count unit are required")
    card = recall(args.root.resolve(), args.subject.strip(), args.unit.strip())
    print(json.dumps(card) if args.json else render(card))


if __name__ == "__main__":
    main()
