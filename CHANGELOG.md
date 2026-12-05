# Changelog

## 0.3.0 (2026-12-05)

Answer from the archived dumps, per report. New `scripts/rkc_sections.py`.

### Improvements

- **`rkc_sections.py "<question>" --root <knowledge>`** ranks short sections of the archived source assets behind every `SourceDocument` and returns them with `asset_path:start-end` citations. It reads only those sections, never whole dumps.
- **Reference noise is stripped before sections are cut.** "Sources used", "References" and similar sections, footnote definitions, numbered link lists, link URLs and footnote markers no longer compete with content. On the largest test dump this removed about half of the text. Line numbers still point into the unchanged asset.
- **Heading-aware sections of at most ~1,500 characters.** Each section is scored with its report title, vendor and heading path as search-only text.
- **Report attribution.** A question that names a report ("per Gemini", "the Grok Build report", "Gemini's") reads only that report. Wording like "Do Gemini and the ledger agree" now counts as naming both reports.
- **Per-report reading for disagreement questions.** When a question asks whether reports agree, differ or match, the script returns the best 3 sections of each candidate report (the named ones, or every report when none is named) instead of one global top 5. Within a report it prefers sections that contain the question's subject words. `--per-report 0` turns this off.
- `research-retriever` and the `research-retrieve` skill gain an "Answer from the dump sections" rung, used for numbers, versions, dates and attributed quotes, for agree/differ questions, and when no Finding answers. The retriever is told to say when reports differ and to attribute each value.
- Tests: `tests/test_sections.py` (10 tests: reference stripping keeps line numbers, citations match asset lines, attribution filter, both sides of a two-report disagreement, unnamed disagreement reads every report, CLI JSON, sample bundle). Added to CI and `tools/ci-local.sh`.

### Methodology

These changes came out of the second-brain retrieval lab's loop engineering on a real research corpus: six deep-research reports on one topic (ChatGPT, Claude, Gemini, Grok Build, Grok Heavy, Grok Bot), plus a claim and source ledger.

- **Frozen questions.** 42 fact questions grounded in the source text (30 train, 12 holdout) and 7 two-report disagreement questions used for tuning. A **sealed holdout** of 10 fresh disagreement questions was written from the source text before any loop step and scored only once, at the end. Three of the first holdout drafts duplicated training facts. They were caught before any loop decision, then rewritten or dropped. Each holdout question is tagged as clean or related to a tuning subject.
- **One change at a time.** Every candidate change was scored on the tuning set with a free proxy: are all of the answer's key terms in the context the reader would see? Earlier runs showed this proxy matches judged scores within 0.02. A change was kept only if it raised the score, or tied it with fewer tokens. A loop stopped after 3 non-improvements in a row. Kept, in order: report attribution with "A and B" wording, per-report reading (2, then 3 sections), subject anchoring, reference stripping, heading-path scoring, and 1,500-character sections. Not kept: table rows as their own sections, ledger rows as items, a two-report add-on pass, more chunks, and a per-report cap.
- **Blind judge, separate from the builder.** Claude Haiku 5.5 answered from the retrieved context only. A separate Claude Sonnet 5.5 judge saw only the question, the reference answer and the candidate answer, with items shuffled under opaque ids. For a disagreement question, full credit required both values, each attributed to its report. Both models ran as Claude Code subagents, with no metered API calls.
- **Before and after** (lab winner, judged):

  | Set | Before | After |
  |---|---|---|
  | Sealed holdout, all 22 questions | 0.705 | 0.932 |
  | Holdout facts (12) | 0.833 | 0.917 |
  | Holdout disagreements (10) | 0.55 | 0.95 |
  | Tuning facts (30), mean of runs | 0.967 (2 runs) | 0.967 (3 runs) |
  | Tuning disagreements (7) | 0.21 (2 runs) | 0.91 (3 runs: 1.00, 0.79, 0.93) |
  | Context tokens per question (holdout) | 6.7k | 9.3k |

  For comparison, the claim-only RKC tree scored 0.567 on the same training facts.
- **This plugin's implementation** was checked on the same frozen questions with the proxy, by the share of questions whose answer terms all reach the reader. Training facts scored 1.000 at 4.2k tokens, tuning disagreements 1.000 at 9.8k, holdout facts 1.000 at 3.2k, and holdout disagreements 0.80 at 7.0k. The plugin reads no summaries, so it uses fewer tokens than the lab harness. The two holdout misses were not tuned on.
- **Cost.** All the extra tokens are spent on agree/differ questions, which read up to 3 sections per report. Ordinary questions read 5 sections. The eval itself used about 4.6M Haiku and 0.45M Sonnet subagent tokens, on a flat-rate subscription.
- **Known gaps.** Answerers sometimes say "broadly agree" when two reports give close but different values. The retriever text now tells them not to, but that change is not yet measured. Two holdout facts (one Codex hook change, one skill count) were still NOT FOUND.

## 0.2.13 (2026-11-06)

Set resources from a looked-up list.

- **`rkc_ingest.py --set-resources FILE --source-hash H`** writes the `resources` list and the `## Resources` section on each `SourceDocument` with that `source_hash`. Use it for a dump that cites works by name with no URLs, so ingest and `--backfill-resources` find nothing.
- `FILE` holds one `- Title: https://url` line per work, in citation order. Reading stops at a `# Not found` heading.
- The command writes only when the source has no resources yet. It skips protected sources. `--dry-run` writes nothing.
- Tests: `test_set_resources_from_a_looked_up_list`.

## 0.2.12 (2026-11-06)

Backfill for SourceDocument resources.

- **`rkc_ingest.py --backfill-resources`** adds the `resources` list and the `## Resources` body section to each `SourceDocument` that does not have them. It reads the archived asset with the same `extract_resources` that ingest uses. An idempotent re-ingest does not backfill, so sources ingested before 0.2.10 needed this path.
- `--subject <slug>` limits the backfill to one subject. `--subject '*'` backfills every subject. `--dry-run` reports the counts and writes nothing.
- The backfill skips protected sources (`reviewed`, `accepted`), sources whose asset is missing, and sources that already have the key. A second run changes nothing.
- The `inbox` argument is optional only when `--backfill-resources` is set.
- Tests: `test_backfill_resources_on_old_source`.

## 0.2.11 — 2026-11-05

Resources fix for okf-graph.

- **`resources` is a list of URL strings.** 0.2.10 wrote a list of maps (`url`, `title`, `ref`). The `okf-graph.py` frontmatter parser reads a list of maps only under `links:`. Under `resources:` it read each item as a string, so `okf-graph.py validate` failed against the 0.2.10 schema. It also read the indented `title:` lines as top-level keys, so the graph showed the last resource title as the source title.
- The title and the `ref` number move to a `## Resources` section in the `SourceDocument` body, one line per resource: `- [12] Title: <url>`.
- The schema item type changes from object to string.
- `dump_frontmatter` writes a list of strings as a block list when an item contains `,`, `?`, or `:`. An inline `[a, b]` list split a comma URL in PyYAML and in okf-graph, and PyYAML failed on `?` in a flow list.
- `_mini_yaml` reads a list item as a map only for a `key: value` item. It read `- https://x` as the map `{https: //x}`.
- Tests: comma URLs round-trip through PyYAML and `_mini_yaml`.

## 0.2.10 — 2026-11-05

SourceDocument resources patch via [#39](https://github.com/SpillwaveSolutions/research-knowledge-capture/pull/39).

- **`SourceDocument` lists its resources.** `rkc_ingest.py` writes a `resources` list into each new `SourceDocument`. It holds every URL that the dump cites, in first-seen order: Markdown links, bare URLs, and numbered source lists. Each item has `url`, the link `title` when one exists, and `ref` when a numbered source list gives the entry a number. A `[12]` marker in the text then resolves to the item with `ref: 12`. A dump with no URLs gets `resources: []`.
- The schema adds `resources` as an optional array, so old bundles stay valid. Ingest writes the field only on a new `SourceDocument`. An idempotent re-ingest does not backfill it.
- Titles collapse a run of three or more dashes to `--`, because `---` in a frontmatter value breaks parsers that split on `---`.
- Tests: `test_resources_listed_on_source`.

## 0.2.9 — 2026-09-19

Symlinked-root patch. Closes [#35](https://github.com/SpillwaveSolutions/research-knowledge-capture/issues/35) via [#37](https://github.com/SpillwaveSolutions/research-knowledge-capture/pull/37).

- **Engine parity holds on a symlinked root** ([#35](https://github.com/SpillwaveSolutions/research-knowledge-capture/issues/35)). `rg` prints resolved paths, and `search()` passed the caller's root through unresolved, so `_rel` could not make the rg hits relative. It fell into `except ValueError` and returned the full absolute path with a doubled leading slash, and the two engines then reported different paths for the same file. That is the parity contract 0.2.8 shipped to guarantee, and the caller could not tell the wrong path from a real one. The root is the cause, not `_rel`: both engines derive their paths from it, so `search()` resolves it once. One syscall per call, not one per hit.
- `_rel` no longer catches `ValueError`. The old branch did not recover, it returned a wrong value.
- Not macOS-only. `/var` is a symlink to `/private/var` there, so every `tempfile` root reproduces it. A symlinked checkout or a container bind mount is the same shape on Linux. CI has neither, which is why it shipped.
- New `tools/ci-local.sh` mirrors every step of `.github/workflows/ci.yml`. Its first check parses every workflow and fails when the glob finds none. PKC #82 was an unparseable `ci.yml` that failed at startup with zero jobs, and a workflow cannot check itself.
- Tests: `test_symlinked_root_agrees_across_engines` searches through a real symlink.

## 0.2.8 — 2026-09-19

Retrieval-ladder patch: parse once, engine parity, fail-closed rg override, rg test coverage. Closes [#30](https://github.com/SpillwaveSolutions/research-knowledge-capture/issues/30), [#31](https://github.com/SpillwaveSolutions/research-knowledge-capture/issues/31), [#32](https://github.com/SpillwaveSolutions/research-knowledge-capture/issues/32) via [#33](https://github.com/SpillwaveSolutions/research-knowledge-capture/pull/33).

- `rkc_search.py` scan path parses each file once (closes [#30](https://github.com/SpillwaveSolutions/research-knowledge-capture/issues/30)). `iter_okf` already parsed every file to yield it; `search()` parsed each again (measured 2.0×, ~2.9 s vs 99 ms for rg on a 3k-file tree). The scan rung is what hosts without ripgrep run.
- `rkc_validate.py` parses the tree once per run; `validate()` and `spine_issues()` share it (`load_tree`).
- Search parity ([#31](https://github.com/SpillwaveSolutions/research-knowledge-capture/issues/31)): the filename stem no longer enters the haystack (`hay_title`, `hay_id`). A titleless node whose filename matched the query was found by `scan` but invisible to the `rg` prefilter. Filenames are not content; display still falls back to the stem.
- `find_rg()` ([#32](https://github.com/SpillwaveSolutions/research-knowledge-capture/issues/32)) honours `RKC_RG_PATH` / `OKF_RG_PATH` / `SECOND_BRAIN_RG_PATH` and fails closed when the override is unusable — the same rule as research-graph and PKC, so one env var means one thing across plugins.
- Scan search skips unparsable files instead of aborting, matching the rg path.
- Tests: `tests/fixtures/fake_rg.py` (ported from PKC) and rg-vs-scan parity tests; the rg engine had no coverage.

## 0.2.7 — 2026-09-12

Query-time retrieval, PKC/SAC/DEKC parity.

- `agents/research-retriever.md` — isolated retriever. Scores and deep-walks off the parent. Returns a summary card only.
- `/research-retrieve` skill + command. Parent spawns the retriever; do not pack inline for Q&A.
- `rkc_pack.py --summary` — compact card-friendly pack (seed, hops/nodes/tokens, spine counts, lead nodes, gaps). `--tiny` is hops=1 / max_nodes=8. `--max-tokens` fail-closed (default 32000). Seed may be an id, path, or stem.
- `rkc_search.py` + `/research-search` — git-native `rg` → scan ladder. AND terms, type filter, limit 5, `--json`. No Chroma, BM25, or Kuzu. Layer 1 may feed seeds later.
- `research-capturer` delegates Q&A retrieval to `research-retriever`.

## 0.2.6 — 2026-08-25

- `--dry-run` does not create `research/catalogs/ingest-index.json` or its parent directories. Closes [#25](https://github.com/SpillwaveSolutions/research-knowledge-capture/issues/25).
- Empty, whitespace-only, and frontmatter-only sources are skipped and reported. `--min-source-bytes` defaults to 1. Closes [#26](https://github.com/SpillwaveSolutions/research-knowledge-capture/issues/26).

## 0.2.5 — 2026-08-25

- Subject title is derived from the `--subject` slug (or `--subject-title`), not the first source filename. `rkc_spine.py` uses the same rule when it creates a missing Subject. Closes [#23](https://github.com/SpillwaveSolutions/research-knowledge-capture/issues/23).

## 0.2.4 — 2026-08-25

- Intra-run claim merge no longer calls `add_link` on a node whose path is still `None`. A second file that repeats a claim from the first no longer crashes extract with `'NoneType' object has no attribute 'read_text'`.

## 0.2.3 — 2026-08-25

- Quote date-like YAML scalars. `as_of` / `timestamp` / `captured_at` stay strings through parse and write. Closes [#16](https://github.com/SpillwaveSolutions/research-knowledge-capture/issues/16) and [#17](https://github.com/SpillwaveSolutions/research-knowledge-capture/issues/17).
- `parse_okf` wraps `yaml.safe_load` in `ParseError` that names the file. `rkc_validate.py` reports it and continues. Closes [#6](https://github.com/SpillwaveSolutions/research-knowledge-capture/issues/6).
- Default `--extractor-version` to `EXTRACTOR_VERSION`. Same bytes under another version are reported, not duplicated, unless `--allow-reextract`. Idempotent `--extract` skips the extractor. Closes [#18](https://github.com/SpillwaveSolutions/research-knowledge-capture/issues/18).
- `index.md` / `README.md` titles become `parent/filename`. Closes [#19](https://github.com/SpillwaveSolutions/research-knowledge-capture/issues/19).

## 0.2.2 — 2026-08-24

- `rkc_spine.py` / `/research-spine` repairs Area → Subject → Task on a tree ingested by 0.2.0. `--link-tasks`, `--list-subjects`, `--area-map`. Idempotent.

## 0.2.1 — 2026-08-24


Bulk-ingest hardening from the first 2,997-file corpus ([#13](https://github.com/SpillwaveSolutions/research-knowledge-capture/issues/13)).

Blockers:

- Ingest lookup is O(1) via `research/catalogs/ingest-index.json`. Rebuild with `--rebuild-index` (sources + tasks only). [#1](https://github.com/SpillwaveSolutions/research-knowledge-capture/issues/1)
- Heuristic extract skips sources over 200 KB (`--force-large` to override), caps candidates, and matches near-duplicates through a token index instead of all-pairs Jaccard. [#2](https://github.com/SpillwaveSolutions/research-knowledge-capture/issues/2)
- Long subject slugs keep a prefix plus an 8-hex digest of the full value so distinct names no longer collapse. [#3](https://github.com/SpillwaveSolutions/research-knowledge-capture/issues/3)

Major:

- `pyyaml` is a required dependency. `_mini_yaml` unescapes `\\n` / `\\t` / `\\"` / `\\\\` and warns when the fallback runs. [#4](https://github.com/SpillwaveSolutions/research-knowledge-capture/issues/4)
- `_needs_quote` treats a trailing colon as quoted. Ingest writes through `write_okf`. [#5](https://github.com/SpillwaveSolutions/research-knowledge-capture/issues/5)
- `rkc_validate.py` reports the unparsable path and continues. [#6](https://github.com/SpillwaveSolutions/research-knowledge-capture/issues/6)
- SourceDocuments store `origin_path`. `index.md` / `README.md` titles use the parent directory. `--source-kind` is accepted. [#7](https://github.com/SpillwaveSolutions/research-knowledge-capture/issues/7)
- Archive-only ingest creates the Subject node. [#8](https://github.com/SpillwaveSolutions/research-knowledge-capture/issues/8)
- Ingest writes `has_task`. `--area` creates a ResearchArea and writes `has_subject`. `--spine` fails validation on a missing ladder. [#9](https://github.com/SpillwaveSolutions/research-knowledge-capture/issues/9)

Minor:

- Heuristic extractor drops Markdown/numbered headings and `filecite` / `citeturn` export artifacts. [#10](https://github.com/SpillwaveSolutions/research-knowledge-capture/issues/10)
- Per-file progress on stderr, ingest-key resume, `--errors-file` (does not abort the run). Intra-tree `--workers` is not added: concurrent writers race, and `pkill -f` orphans multiprocessing children. Shard by Subject instead. [#11](https://github.com/SpillwaveSolutions/research-knowledge-capture/issues/11)
- Vendor is free text. Convention now includes `perplexity` and `unknown`. [#12](https://github.com/SpillwaveSolutions/research-knowledge-capture/issues/12)

## 0.2.0 — 2026-08-22


Phase 2 extractor.

- `rkc_segment.py` — global line/char locators, heading/paragraph packing.
- `rkc_extract.py` — heuristic extract + fail-closed overlay JSON.
- `claim_key` merge attaches Evidence to existing Claims; near-match `same_as`; `contradicts` as a new draft.
- Accepted / reviewed / verified nodes are never auto-superseded.
- Required PR summary under `research/catalogs/pr-summaries/` (not an OKF type).
- Ingest key is `sha256(bytes|prompt_hash|extractor_version)`. `--extract` flag.
- `/research-extract` skill + command. ADR 007.

## 0.1.0 — 2026-08-22

Phase 0–3 bootstrap.

- Eight nouns, twelve rels, JSON schemas, registry.
- Five-host packaging (Claude Code, Grok Build, Codex, Cursor, Agent Plugins 1.0).
- `/research-ingest`, `/research-pack`, `/research-validate`.
- Northstar / Lumenfield fiction sample + eval fixtures (spine, claim_key, quote verify, unknown rel).
- ADRs 001–006. Compact PRD under `docs/prd/`.
