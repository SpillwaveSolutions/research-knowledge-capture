# Research Knowledge Capture (RKC)

Layer 0 ContentPack for a research second brain. OKF Markdown + YAML is the source of truth. Agent Brain is a disposable index — see [`research-graph`](https://github.com/SpillwaveSolutions/research-graph).

**Version:** 0.5.0. 0.5.0 makes search stricter and more accurate: a wrong `--root` is an error, seed search and section ranking use whole words, drop stop words and rank by BM25, ticket references like IF-123 stay whole, Porter2 stemming replaces the old suffix chopper, and the sample bundle declares OKF v0.3 at its root. 0.4.0 adopted OKF v0.3 (trust tiers, lifecycle words, typed edges mirrored in the body). 0.3.2 added follow-up reads: when the first sections miss a value, the retriever runs up to 3 targeted searches (2 rounds) that skip sections already read. 0.3.1: 0.3.1 keeps each section tied to the pack its block is about and adds a strict agree/differ verdict rule: judged disagreement questions 0.75 to 1.00, sealed holdout 0.881 to 0.952. 0.3.0: `rkc_sections.py` answers from the archived dumps themselves, per report: it strips reference lists, cuts heading-aware sections, reads only the reports a question names, and on "do the reports agree?" questions reads the best sections of each report. Measured on a frozen research eval: sealed-holdout score 0.705 to 0.932 (see CHANGELOG). See the [PRD](docs/prd/research-knowledge-capture-PRD.md).

## What it owns

Eight nouns: `ResearchArea`, `Subject`, `ResearchTask`, `SourceDocument`, `ResearchQuestion`, `Claim`, `Evidence`, `Finding`.

Registered rels: `has_subject`, `related_to`, `has_task`, `ingested_from`, `asks`, `answers`, `produced`, `asserts`, `evidenced_by`, `contradicts`, `supersedes`, `same_as`.

Article bridge (`Article → draws_from → Finding`) is owned by **content-media**, not this pack.

## Install

```
claude plugin marketplace add SpillwaveSolutions/research-knowledge-capture
claude plugin install research-knowledge-capture@rkc-plugin-marketplace
```

Hosts: Claude Code, Grok Build, Codex, Cursor, Agent Plugins 1.0. See [docs/HOSTS.md](docs/HOSTS.md).

## Commands

| Host | Ingest | Extract | Pack | Retrieve | Search | Validate | Spine |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Claude / Grok / Cursor | `/research-ingest` | `/research-extract` | `/research-pack` | `/research-retrieve` | `/research-search` | `/research-validate` | `/research-spine` |
| Codex | `$research-ingest` | `$research-extract` | `$research-pack` | `$research-retrieve` | `$research-search` | `$research-validate` | `$research-spine` |

```
python3 scripts/rkc_validate.py --root sample-knowledge
python3 scripts/rkc_pack.py subject.loop-policy.01J8X000000000000000000001 --root sample-knowledge --summary
python3 scripts/rkc_search.py "false civic alerts" --root sample-knowledge --limit 5 --json
python3 tests/test_rkc.py
python3 tests/test_extract.py
python3 tests/test_plugin.py
python3 tests/test_bulk_fixes.py
python3 tests/test_spine.py
python3 tests/test_search.py
python3 tests/test_source_recall.py
```

CI uses Python 3.12 with PyYAML installed. Run the commands from the repository
root in that interpreter. PyYAML supports the full frontmatter used by the
suite. The built-in fallback handles a subset. The offline source-recall test
ingests an original measurement, a competing measurement and a correction.
Search reads the Markdown tree directly. Follow the current claim’s
`evidenced_by` edge and the evidence’s archived line range. A raw search can
return both versions, so check the `supersedes` edge before reporting the value.

Public samples are **Northstar / Lumenfield fiction**. Live dumps stay in private trees.

## Bulk ingest

- Lookup is `research/catalogs/ingest-index.json` (not a full-tree scan). Rebuild with `--rebuild-index`.
- Archive-only ingest still creates the Subject and writes `has_task`. Pass `--area <slug>` for a ResearchArea + `has_subject`.
- `index.md` / `README.md` titles are `parent/filename`. `--extractor-version` defaults to the current extractor, so omitting `--extract` on a re-run is idempotent.
- Repair a 0.2.0 tree with `python3 scripts/rkc_spine.py --knowledge knowledge --link-tasks` then `--area-map areas.json`.
- Heuristic extract skips files over 200 KB. Use `--force-large` only when you mean it.
- One process per Subject (or per knowledge tree). Do not `pkill -f` a multiprocessing ingest; kill by PID.
- `vendor` is free text. Convention: `grok` `gemini` `claude` `deepseek` `chatgpt` `article` `perplexity` `unknown`.
- `--source-kind` defaults to `deep_research`.

## Retrieval ladder

`rkc_search` (`rg` → scan) → `research-retriever` / `rkc_pack --summary` → BM25/Chroma → Kuzu last (Layer 1). Q&A retrieval is a sub-agent: the parent gets a summary card only. `research-graph` may feed seeds later and is not required for L0.

## Actor

`grok-bot/research-knowledge-capture`. Isolated session. Ready PR. No force-push. No write to main.
