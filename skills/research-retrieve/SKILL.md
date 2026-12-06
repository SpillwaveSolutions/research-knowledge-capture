---
name: research-retrieve
description: Spawn research-retriever for RKC Q&A. Parent gets a summary card only. Do not pack inline.
---

# research-retrieve

Parent session: **spawn `research-retriever`**. Do not run `rkc_pack.py` or walk Finding → Claim → Evidence inline for a question. Scoring and deep walks stay off the parent. The sub-agent returns the retrieval card only.

```
# Parent does not pack. The retriever does:
python3 ${CLAUDE_PLUGIN_ROOT}/scripts/rkc_search.py "<query>" --root knowledge --limit 5 --json
python3 ${CLAUDE_PLUGIN_ROOT}/scripts/rkc_pack.py <id> --root knowledge --tiny --summary
python3 ${CLAUDE_PLUGIN_ROOT}/scripts/rkc_pack.py <id> --root knowledge --summary
```

For every factual answer, carry its verified source path and numbered
line, Fit, Next and the last successful pack's totals into the final
answer unchanged. If no source answers the question, report the gap
with low Fit. Report only observed nodes and totals.

## Answer from the dump sections (0.3.0; verdict rule 0.3.1; follow-ups 0.3.2)

Use this rung when the question asks for a number, a version, a date or a
quote attributed to a report ("per Gemini", "the Grok Build report"), when it
asks whether reports agree, differ or match, or when no Finding answers it.
Claims keep only the terms the extractor kept; the archived dumps keep all of
them.

```sh
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/rkc_sections.py" "<question as asked>" --root "$bundle" --json
```

The script reads only the reports the question names. On an agree, differ or
match question it returns the best 3 sections of each candidate report
(`mode: per-report`), so both sides of a disagreement reach you. Read the
returned sections only; do not open whole dumps.

For an agree, differ or match question, state each report's value and name
the report, then give one verdict. If the values are not identical (a
different number, rounding, count, version, date or snapshot), the verdict is
"they differ", followed by the gap and any stated reason, such as different
fetch dates. Never write "roughly agree" or "broadly agree". Say "they agree"
only when the values are the same. If a named report gives no value in the
returned sections, say so for that report.

Follow-up reads (0.3.2). After the first read, judge whether the sections
answer the question completely and exactly: every value asked for, and for an
agree, differ or match question one value from each report it names. If not,
run up to **3** follow-up searches aimed at what is missing. Name the report
and the subject in the wording ("addyosmani/agent-skills stars, per Grokbot")
and add the facet (commit, forks, stars, version, skills, created). Use
`--limit 2 --per-report 1` and pass every section already read with
`--exclude asset_path:start-end`. At most **2** follow-up rounds, then stop
and answer from what you have.

Cite each value as `asset_path:start-end` from the result. If no section
answers, say so with low Fit and `need-layer1-search`.

## Answer a question about a count

The research child runs the read-only count lookup with the actual
bundle, subject phrase and unit from the question. The parent delegates
this step. No seed or expected answer is needed.

```sh
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/rkc_recall.py" --root "$bundle" --subject "$subject" --unit "$unit"
```

The lookup searches Findings, packs candidates, follows their Claim
and Evidence, and verifies the quote at its numbered archive line.
Check that the sentence answers the question's action and qualifiers.
For other actions, dates or entities, abstain with low Fit. On a
supported result, relay its exact sentence, citation, high Fit, stay,
and the observed pack totals unchanged. After local candidates are
exhausted, relay the abstention with low Fit and need-layer1-search.
Use a different seed only if it actually exists. With no pack, omit
pack totals. With no supporting spine, omit Subject and Evidence IDs.
Report a command failure as unverified.

## When to use

User asks a ResearchQuestion, or wants context for a Finding, Claim, Evidence, Subject, or SourceDocument. Also when `/research-pack` would otherwise dump a full JSON pack into chat.

## When not to use

Capture, ingest, extract, validate, or spine repair — those stay on `research-capturer` and their write skills. This skill is retrieval-only.

## Layer 1

`research-graph` (Chroma / BM25 / Kuzu, `/research-ask`) is an **optional** later door that may feed seed ids into this same card. It is not required for this cut. L0 search + pack is enough. Do not stand up those indexes from this plugin. If L0 misses, the card says `need-layer1-search`.

## Card the parent should expect

```markdown
## Retrieval card
- Query: …
- Seed: `/path` (`Type`) — why chosen
- Fit: high|medium|low — one sentence
- Pack: hops=N nodes=N tokens=N/budget
- Spine: Finding → Claim → Evidence counts (or n/a)
- Lead nodes: (5–8 bullets)
- Open gaps: unanswered ResearchQuestion / thin evidence or none
- Next: stay|deepen|try-alt-seed `/other`|need-layer1-search
```

Never write PKC `Question`. The noun is `ResearchQuestion`.
