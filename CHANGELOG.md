# Changelog

## Unreleased

## 0.5.0 (2026-12-16)

Search accuracy release, plus the OKF v0.3 root declaration.

### What changes for you

- **A typo in `--root` is an error now.** Readers used to fall back to the
  fictional sample bundle and answer from it. They now exit 1 with
  "knowledge root not found".
- **Search matches whole words and ranks by BM25.** Stop words such as
  "the", "if" and "is" no longer match, "log" no longer hits "catalog", and
  statistics come from the whole tree.
- **Ticket references stay whole.** IF-123 is one token, so it no longer
  matches "if 123 rows" or PR-123.
- **Real stemming.** Porter2 (Snowball English) replaces the old suffix
  chopper, so "queries"/"query" and "tables"/"table" match. A query word the
  tree holds as written is still matched as written.
- **Facets skip look-alike words.** "star" no longer fires on "start", and
  "commit" no longer fires on "committee".
- **OKF v0.3 declared at the root.** The sample bundle declares
  `okf_version: "0.3"`, and ingest writes a root `index.md` when a tree has
  none.

### Methodology

- **Each search change was scored as its own lever before merge.** The
  planning-board #406 retrieval lab ran stage 1: a $0 deterministic
  recall and rank check of the plugin's own `rkc_search.py` on the RKC
  track, 59 frozen questions. Each query is the two content words with the
  lowest document frequency. Main and the PR were each run twice
  (`PYTHONHASHSEED=0`). Verdicts rank INVALID > HARM > PASS > NEUTRAL >
  HOLD.
- **RKC#61 first scored HARM, then was fixed and rescored.** RKC#61 (bad
  root is an error, whole words, stop words, BM25 seeds, IF-123) dropped
  question sep19 from rank 1 to rank 15, because "tooling" stemmed to
  "tool". `b562d70` matches a query word as written when the tree holds it.
  Lever L4 then scored NEUTRAL; the remaining sepd08 change is the intended
  give/Given fix.
- **RKC#62 scored NEUTRAL.** Porter2 stemming and the start/committee facet
  fix (lever L8) scored NEUTRAL.
- **Porter2 matches the reference.** `okf_stem.py` matches snowballstemmer
  2.2.0 on all 42,646 words of the Snowball English vocabulary.
- **Tech Council review.** The scoring plan and every result set went
  through Tech Council review (Grok, Codex and Claude Opus seats) over many
  rounds. The final round (9d) passed at 75/100 with 0 blockers.
- **Model spend: $0.** No LLM judge was run.

### Details

#### OKF v0.3 root declaration

- Declare OKF v0.3 (planning-board #368). The sample bundle has a root
  `index.md` with `okf_version: "0.3"` and `license: MIT` (validator W125
  cleared). The conformance baseline drops 34 entries the v0.3 work fixed
  (37 to 3). The schema registry says "0.3", and a test fails if the sample
  root stops declaring it. Ingest into a tree with no root `index.md` writes
  one: `okf_version: "0.3"` and `license: MIT` for an empty tree, `"0.2"`
  for a tree that already holds notes (the OKF migration raises it once no
  file is held). An existing root is never touched.

#### Stemming and facet fix (RKC#62, stacked on the retriever fix)

- **Real stemming.** The old suffix chopper stripped "es" before "s", never
  restored a final "e" and dropped "ies" without adding "y", so
  "query"/"queries", "table"/"tables", "release"/"released" and
  "source"/"sources" were different tokens (14 of 15 common pairs split).
  Seed search and section ranking now use Porter2 (Snowball English) from the
  new stdlib-only `scripts/okf_stem.py`, on both the index and the query
  side. Identifiers (agent-skills, anthropics/skills, v0.15.51) stay whole.
- **Facets skip other words.** The "star" facet fired on "start" and the
  "commit" facet on "committee". Both now skip those continuations.

#### Checks

- `okf_stem.py` matches snowballstemmer 2.2.0 on all 42,646 words of
  snowball-data's english/voc.txt. The same file (sha256 8ec784f0) ships in
  SAC, PKC, RKC and DEKC.
- Four new tests fail on the base branch and pass here. "if", "ie" and "tif"
  still match nothing in notes that say "notify" and "diff".
- Lab-scored under planning-board #406 (one lever, RKC read) and merged
  2026-12-13 in RKC#62.

#### Retriever fixes (RKC#61, planning-board #406)

- **A wrong `--root` is an error.** `knowledge_root()` used to fall back to
  the plugin's fictional `sample-knowledge` when `--root` had no `research/`
  folder, so a typo returned confident answers from sample data.
  `rkc_sections.py`, `rkc_search.py`, `rkc_validate.py`, `rkc_pack.py` and
  `rkc_edges.py` now exit 1 with "knowledge root not found". The validate
  hook still exits 0 in a project with no RKC tree. Read the sample on
  purpose with `--root <plugin>/sample-knowledge`.
- **`rkc_sections.py`: stop words and whole-tree statistics.** Section BM25
  kept every word, including "the", "if" and "is". It also took its
  statistics from the reports a question named. Stop words are now dropped,
  and statistics come from every section of every report. Anchor and facet
  matching for agree/differ questions use whole words, not substrings.
- **`rkc_search.py`: BM25 seeds.** Seed search was AND-matched raw substring
  counts with no stop words. It is now whole-word AND over plain words,
  ranked by BM25 with whole-tree statistics (title x3, id x2, description x2,
  tags, body). Status and trust keys are never scored.
- **Ticket references stay whole** (`b923f9a`). The tokenizer split IF-123
  into the stop word "if" (dropped) and "123", so PR-123 and "if 123 rows"
  came back as evidence. A reference (letters, hyphen, digits) is now one
  token, and seed search requires it like a plain word, so IF-999 returns
  nothing.
- **A query word matches as written when the tree holds it** (`b562d70`,
  lab score L4). The stemmer folded "tooling" into "tool", so one query
  matched 51 nodes instead of 4 and the gold claim fell from rank 1 to 15.
  A query word the stemmer would shorten, and that occurs as written in the
  tree, is matched as written. Document lengths and other statistics do not
  change.

#### Checks

- New tests fail on 0.4.0 and pass here: a bad root errors on every reader;
  substrings ("log" in "catalog", "verified") and stop words match nothing;
  the section tokenizer drops stop words. Two guards pin that trust keys and
  type filters never change scores.
- One sample test changed: "false civic alerts" now ranks the
  ResearchQuestion and a Claim above the Finding (all three hold every word);
  the test now asks for the Finding in the top 3.
- RKC tuning so far ran on the old tokenizer. It was re-measured under
  planning-board #406 before this release (see the release Methodology above).

## 0.4.0 (2026-12-08)

OKF v0.3 release. What changes for you:

- **Trust tiers.** `write_okf` writes `generated: {by, at}` and `verified`
  events, and packs and recall cards report the tier.
- **Lifecycle words.** `status` is `draft`, `stable`, or `deprecated`. The
  RKC review word moves to `x-rkc-review`.
- **Typed edges in the body.** Each edge also has a `## Related` body link.
- **Derived ranking ships off.** `OKF_RANK=derived` is opt-in.

### Methodology

- **One-pass migration, tested on heavy legacy fixtures.** Second Brain
  Core's `okf_migrate.py` does every OKF v0.3 repair in one pass. Its suite
  (more than 270 tests) runs it on fixtures that carry the legacy spellings found in real
  brains.
- **Retrieval checked before and after.** Each apply runs the real recall and
  the trust tier for every concept before and after the rewrite. If the
  rewrite breaks recall, the run rolls back and keeps the old bytes.
- **13 Tech Council review rounds.** Three reviewer seats (Grok, Codex, and
  Claude Opus) graded the migration in each round. The final round passed at
  79/100 with no reproduced blockers.
- **A live repair of one private brain.** The migration ran on a
  2,535-file private brain: it rewrote 2,293 files and held 242 for a later
  fix. Retrieval did not change, and a second run found 0 changes.
- **Derived ranking measured before release.** The retrieval lab ran
  `OKF_RANK=derived` on the #315 KPIs. Recall and tokens were identical to
  the default ranking, so derived ranking ships off.

### Details

- Opt-in derived ranking for packs (planning-board #370, AI-XF 7.2). With `OKF_RANK=derived`, neighbors sort by review state, then trust tier, freshness (`stale_after`), inbound `supports`/`evidenced_by`, and open `contradicts`; asserted `confidence` only breaks ties. The pack bound is unchanged and JSON reports `rank`. Off by default until the retrieval lab scores it. `scripts/okf_rank.py` is vendored from second-brain-core.

OKF v0.3 lifecycle words (planning-board #366, section 5.4).

- `status` is `draft`, `stable` or `deprecated`. `write_okf` moves the RKC
  review word (reviewed, accepted, rejected, superseded) to
  `x-rkc-review` at write time; writers did not change their dicts.
  Returning a node to `draft` clears the old review word.
- Every reader asks `review_state()`: ADR-004 protection, validate, pack
  ranking and output, search, recall and sections. Unmigrated nodes still
  read correctly. Pack and search JSON keep reporting the review word.
- `rkc_validate.py` checks that `superseded_by` resolves. sample-knowledge
  is migrated by the one-pass `okf_migrate.py` (`lifecycle` step), which
  also derives `superseded_by` from a unique inbound `supersedes` edge.
- `scripts/okf_lifecycle.py` is vendored from second-brain-core.

Typed edges mirrored as body links (planning-board #369, OKF v0.3
section 6.1).

- `write_okf` writes each `links` entry with both `target` and `to` for one
  release. Readers (pack, recall, validate, spine, ingest, extract) accept
  `target`, `to`, `href` or a legacy `id`.
- RKC edges name node ids. New `scripts/rkc_edges.py` resolves each id to
  its file and adds a `## Related` body link in bundle-root form, so
  OKF-only readers see every edge. Ingest and extract run it after a
  write; a rewrite with unchanged content carries the mirror over and
  stays byte-identical. `rkc_validate.py --mirror` fails on a missing
  mirror (CI runs it on sample-knowledge).
- `scripts/okf_edges.py` is vendored from second-brain-core.

OKF v0.3 trust shapes (planning-board #365).

- `write_okf` stores `generated: {by, at}` instead of `author`,
  `timestamp` and boolean `generated`, and drops `verified: false`. Writers
  did not change their dicts; the conversion happens at write time.
- Re-ingesting unchanged content keeps `generated.at`, so a recorded review
  stays current. Earlier `verified` events are kept as history.
- A legacy `verified: true` becomes a current event by `okf-migrate/0.3`
  (machine-confirmed). Nothing writes a `human:` event for a person.
- `is_protected` (ADR-004) still guards any node with a recorded review.
- `rkc_pack` ranks by trust tier and reports `trust` per node; recall cards
  carry `trust`. Schemas type the new shapes.
- sample-knowledge migrated with second-brain-core `okf_migrate.py`.


### Independent review verdict

Overall verdict: the December effort went well on engineering honesty, with real mechanical retrieval wins but uneven coverage. SAC 0.6.0 is the clearest win — side-by-side module recall jumped from about 6% to 100%. RKC's block-subject fix reproduced; big judged scores stay lab-only. PKC nested edges and BM25 check out; the private-brain follow-up bump is unverified. DEKC is a migration cut, grade flat at 0.915. Headline LLM-judged percentages are credible but not re-runnable from public artifacts.

Independent side-by-side review dated 2026-12-11 (deterministic proxies + in-repo
harnesses; LLM-judge scores not re-run). Full write-up also kept at
[docs/capture-plugin-release-review.md](docs/capture-plugin-release-review.md).

### Independent review analysis

#### Capture plugin release review

Review of recent SpillwaveSolutions OKF ContentPack releases for **system-architecture-capture (SAC)**, **project-knowledge-capture (PKC)**, **research-knowledge-capture (RKC)**, and **data-engineering-knowledge-capture (DEKC)**, plus **okf-plugin** where shared methodology / eval harness ties in.

Primary evidence: tagged releases, `CHANGELOG.md`, GitHub release bodies, in-repo eval docs/tests, and **side-by-side empirical runs** on a cloud VM (2026-12-11). No Anthropic API key was available, so LLM-judge answer-accuracy numbers from the "second-brain retrieval lab" could **not** be re-scored; deterministic proxies and in-repo harnesses were run instead.

##### Shared release wave (OKF v0.3)

| Plugin | Latest tag | Tag SHA (short) | Published (America/Chicago) | Theme |
|--------|------------|-----------------|-----------------------------|--------|
| okf-plugin | v0.9.0 | `8aeb498` | 2026-12-08 11:11 CT | Trust tiers, body edge mirrors, derived rank opt-in |
| PKC | v0.12.0 | `e470fbf` | 2026-12-08 11:11 CT | Trust shapes in writers / doctor / digest |
| SAC | v0.7.0 | `eafa147` | 2026-12-08 11:11 CT | Trust shapes + YAML-safe quoting |
| RKC | v0.4.0 | `0f74426` | 2026-12-08 11:12 CT | Trust + lifecycle + edge mirror |
| DEKC | v0.6.0 | `b2635e9` | 2026-12-11 08:25 CT | OKF v0.3 on second-brain-core v0.4.0 (`0c45aec`) |

Shared methodology claimed for the OKF v0.3 cut (copied across SAC/PKC/RKC/okf-plugin changelogs; DEKC has a parallel but distinct check story):

- One-pass `okf_migrate.py` with **>270** Core tests on legacy fixtures
- Retrieval checked before/after each apply; rollback if recall breaks
- **13** Tech Council rounds (Grok, Codex, Claude Opus); final **79/100**, no reproduced blockers
- Live repair of a **2,535**-file private brain: **2,293** rewritten, **242** held; second run **0** changes; "retrieval did not change"
- `OKF_RANK=derived` measured on "#315 KPIs": recall and tokens **identical** to default → ships **off**

**Assessment of that shared claim:** process discipline looks real (fail-closed migration, CI validator baselines, Tech Council). The private-brain and #315 KPI numbers are **not independently reproducible** from public checkouts. Identical copy-paste of the methodology block across plugins is a documentation risk (looks like one experiment, not four).

---

##### 1. system-architecture-capture (SAC)

###### What changed recently

| Version | Date | SHA | Highlights |
|---------|------|-----|------------|
| **v0.7.0** | 2026-12-08 | `eafa147` | OKF v0.3 trust shapes, YAML-safe quoting, OKF validator in CI |
| **v0.6.0** | 2026-12-05 | `bd40c6a` | **Code retrieval core** from retrieval lab (#344): module code bodies, BM25+identifier search, section reads, reader loop; nested `rel:` maps |
| v0.5.7 | 2026-09-19 | `8f24df0` | rg-path / fail-closed rg (baseline for retrieval claims) |

Doc: `docs/retrieval-lab.md` in the SAC repo.

###### Claimed evals & numbers

**Harness (lab):** frozen facts on book-gen + **skilz-cli @ `a6df487`** (26 tuning / 12 held out); Haiku answers; blind Sonnet judge (1 / 0.5 / 0); held-out never used for tuning; winners confirmed with 3 repeats; judge–human agreement claimed **97%**.

**Claimed before/after on plugin output (skilz-cli):**

| | Tuning | Held out | Recall@5 | Tokens |
|---|--------|----------|----------|--------|
| 0.5.7 (1 run) | **0.308** | **0.250** | **0.00** / **0.00** | ~5k |
| 0.6.0 (3 runs) | **0.840** | **0.944** | **0.73** / **0.67** | ~7k |

Not shipped: lazy reader (held-out **0.958 → 0.833**), book-gen extras, doc2query, extra hop.

###### Empirical verification (this review)

**Compared:** SAC **v0.5.7** (`8f24df0`) vs **v0.6.0** (`bd40c6a`).

**Corpus:** public `SpillwaveSolutions/skilz-cli` at `a6df487420298642d44ca15d50e301fea3387bed` (matches changelog).

**Procedure:** `sac_scan.py --domains code` + `sac_capture.py --scan-json` into separate knowledge trees; then deterministic **module-page recall@5** over 65 queries (25 non-test `src/` module-name queries + 40 symbol queries, seed `20261205`). Gold = owning `modules/<slug>.md`. **3 repeats** each version.

| Version | module recall@5 (3 runs) | mean | pstdev | stub/WriteEvent as top-1 |
|---------|--------------------------|------|--------|---------------------------|
| 0.5.7 | 0.062, 0.062, 0.062 | **0.062** | **0.000** | **0.938** |
| 0.6.0 | 1.000, 1.000, 1.000 | **1.000** | **0.000** | **0.000** |

Also: `tests/test_source_recall.py` on v0.7.0 — **OK** ×3 (test absent on 0.5.7).

**Could not re-run:** judged answer accuracy **0.25 → 0.944** (no frozen 38-question set in-repo; no Anthropic API for Haiku/Sonnet judge).

**Assessment:** Directional claim is **strongly supported**. 0.5.7 retrieval is dominated by Function/Method stubs and WriteEvents (matches lab narrative that recall@5 was ~0). 0.6.0 credits module pages and is deterministic. Our proxy is *easier* than the lab's held-out set (we get 1.00 module recall vs their 0.67 source-file recall@5), so it does **not** independently certify **0.944** judged accuracy — but the magnitude of the retrieval fix is real, not noise (pstdev 0).

**Concerns:** Baseline judged score used **1 run** vs 3 for 0.6.0; lab questions not public; Python-only code bodies.

---

##### 2. project-knowledge-capture (PKC)

###### What changed recently

| Version | Date | SHA | Highlights |
|---------|------|-----|------------|
| **v0.12.0** | 2026-12-08 | `e470fbf` | OKF v0.3 trust shapes |
| **v0.11.0** | 2026-12-06 | `a8b9323` | Opt-in BM25 + schema keyword field; follow-up reads |
| **v0.10.2** | 2026-12-05 | `734fc8c` | Nested `rel:` map edges restored (lab-found) |
| v0.10.1 | 2026-10-21 | `80712a7` | Schema completeness (pre–nested-rel / BM25) |

###### Claimed evals & numbers

Private client brain (**3,607** notes; not in repo). **36** frozen Qs (22 tune / 14 holdout). Haiku + blind Sonnet.

**v0.11.0 BM25 + keyword field (3 runs):**

| | Tuning | Held out | Tokens |
|---|--------|----------|--------|
| Before | 0.852 | 0.917 | 8.8k |
| After | **0.917** | **0.905** | **7.3k (−17%)** |

Plugin-only recall@5: tuning **0.64 → 0.73**; held out **0.86 → 0.86**.

Follow-up reads (1 run each): held out **0.893 → 0.964**; all-36 **0.917 → 0.944**.

**v0.10.2 nested `rel:`:** **597** dropped edges on that brain; judged scores **unchanged** with fix alone; graph hop rejected (1.9× tokens, recall@5 **0.69 → 0.53**).

###### Empirical verification

**Nested `rel:` edge coverage** (synthetic map with 4 expected targets; 3 runs):

| Version | SHA | Coverage of 4 edges | pstdev |
|---------|-----|---------------------|--------|
| 0.10.1 | `80712a7` | **0.25** (links: only) | 0 |
| 0.10.2 | `734fc8c` | **1.00** | 0 |
| 0.12.0 | `e470fbf` | **1.00** | 0 |

**BM25 keyword proxy** (4-note synthetic brain where answers hang on people/date/id fields; `use_rg=False`, `use_index=False`; 5 queries; 3 runs):

| Setup | recall@5 mean | pstdev |
|-------|---------------|--------|
| 0.10.2 default (terms) | **0.00** | 0 |
| 0.11.0 / 0.12.0 `--rank terms` | **0.00** | 0 |
| 0.11.0 / 0.12.0 `--rank bm25` | **1.00** | 0 |

**Source recall unit test:** absent on 0.10.1; **OK** ×3 on 0.10.2, 0.11.0, 0.12.0.

**Could not re-run:** private 3,607-note judged scores; follow-up end-to-end Haiku/Sonnet loop.

**Assessment:** Nested-rel fix is **confirmed** and was a real graph hole. BM25+keyword field shows a **large, deterministic** gain on a keyword-shaped fixture aligned with the changelog's ablation story (weight 0.25). Held-out judged gain for BM25 alone was within noise (**0.917 → 0.905**); the meaningful judged bump they emphasize is **follow-ups** (**0.893 → 0.964** held out) — that part remains **unverified** here. Private corpus → external audit limited.

---

##### 3. research-knowledge-capture (RKC)

###### What changed recently

| Version | Date | SHA | Highlights |
|---------|------|-----|------------|
| **v0.4.0** | 2026-12-08 | `0f74426` | OKF v0.3 |
| **v0.3.2** | 2026-12-06 | `0aa35a3` | Follow-up reads (`--exclude`) |
| **v0.3.1** | 2026-12-05 | `6ce59ec` | Block subject + facet tiebreak; strict verdict rule |
| **v0.3.0** | 2026-12-05 | `1a89c3a` | `rkc_sections.py` dump-section retrieval |
| v0.2.11 | 2026-11-05 | `163164b` | Pre-sections baseline |

###### Claimed evals & numbers

Real multi-vendor research corpus (six deep-research reports + ledger). Frozen/sealed questions; Haiku + blind Sonnet; key-term proxy used in loop.

**Lab / plugin claims (judged):**

| Cut | Metric | Before → After |
|-----|--------|----------------|
| 0.3.0 lab | Sealed holdout (22) | **0.705 → 0.932** |
| 0.3.0 lab | Holdout disagreements (10) | **0.55 → 0.95** |
| 0.3.1 | Former holdout disagreements (now tuning) | **0.75 → 1.00** (with verdict rule) |
| 0.3.1 | Sealed all 21 | **0.833 → 0.952** (with verdict rule) |
| 0.3.2 | Sealed all 21 | **0.952 → 0.929** (authors: gain **not proven**; shipped for parity) |

###### Empirical verification

**`tests/test_sections.py`:** v0.3.0 **10/10 OK** ×3; v0.3.1 **11/11 OK** ×3; v0.3.2 / v0.4.0 **12/12 OK** ×3. v0.2.11: **`rkc_sections.py` absent**.

**Exact block-subject regression** (same question + `per_report=1`, `cap=120` as `test_section_keeps_its_block_subject_and_facet_breaks_ties`; 3 runs):

| Version | `ab12cd3` in NOTES top section | pstdev |
|---------|--------------------------------|--------|
| 0.3.0 | **False, False, False** | 0 |
| 0.3.1 (defaults) | **True, True, True** | 0 |
| 0.3.1 `anchor_ctx=False, facet=False` | **False** ×3 | 0 |
| 0.4.0 | **True** ×3 | 0 |

**Could not re-run:** sealed 21/22 judged scores on the private six-report corpus; 0.3.2 follow-up Haiku loop.

**Assessment:** The **0.3.0→0.3.1** ranking fix that the changelog highlights is **reproduced exactly** and is deterministic. Broader judged jumps (0.705→0.932, etc.) remain **lab-reported only**. Authors correctly **did not claim** a 0.3.2 score win (sealed **0.952→0.929**); that honesty is a positive validity signal. Small sealed N (21) ⇒ one question ≈ ~0.05 score — noise floor matters (they document answer-to-answer variance on identical context).

---

##### 4. data-engineering-knowledge-capture (DEKC)

###### What changed recently

| Version | Date | SHA | Highlights |
|---------|------|-----|------------|
| **v0.6.0** | 2026-12-11 (tag; changelog header 2026-12-08) | `b2635e9` | OKF v0.3 + fail-closed migrate (#60/#62); sample validator **33 err / 246 warn → 0 / 0** |
| v0.5.3 | 2026-09-12 | `81002fd` | Plan → signal-gated orch/ELT fan-out |
| v0.5.2 | 2026-09-12 | `46c9f64` | Query-time `data-retriever` |
| v0.5.0 | 2026-08-30 | `4926577` | Retrieval ladder (SQLite/FTS5 + rg) |

###### Evals that exist

**Not** the retrieval-lab judged Q&A loop. Instead:

- Rubrics under `evaluation/` in the DEKC repo (RE aggregate threshold **0.75**; lineage **0.80**; business **0.72**; stream/job **0.70**)
- Automated partial scores: `scripts/dekc_grade.py`
- Adversarial LLM skeptics (process, not published numerical before/after in recent changelogs)
- Release notes for 0.6.0: retrieval **identity** check on sample (search/lineage/pack same ranking); Tech Council rounds; fail-closed migrate fixes

**No claimed judged-answer before/after** for DEKC in the Dec retrieval-lab wave.

###### Empirical verification

**`dekc_grade.py --bundle sample-knowledge --json`**, 3 runs each:

| Version | SHA | score | pass | pstdev | criteria (stable) |
|---------|-----|-------|------|--------|-------------------|
| 0.5.3 | `81002fd` | **0.915** | True | 0 | structural 0.9, lineage 1.0, stream/job 1.0, business 0.92, evidence 0.645, adversarial 1.0 |
| 0.6.0 | `b2635e9` | **0.915** | True | 0 | **identical** |

**`tests/test_retrieval_ladder.py`:** OK ×3 on both 0.5.3 and 0.6.0.

**Assessment:** Recent DEKC release is a **schema/migration correctness** cut, not a retrieval quality leap. Automated grade **unchanged** — consistent with "retrieval did not change" messaging. Rubric/adversarial RE grading is a **different** eval family (capture fidelity), sound as a gate, but **no public before/after RE scores** were claimed or found for this window. Evidence criterion stuck at **0.645** on the sample (below some human-rubric bars) — grade still passes via other weights.

---

##### 5. okf-plugin (shared substrate)

| Version | Date | SHA | Role in this story |
|---------|------|-----|--------------------|
| **v0.9.0** | 2026-12-08 | `8aeb498` | OKF v0.3 envelope; derived rank opt-in (off) |
| v0.8.5 | 2026-12-05 | `7ad38f0` | Nested map keys no longer clobber `type` |
| v0.8.4 | 2026-12-05 | `14aeee0` | Nested `rel:` parse (same lab finding as PKC 0.10.2; recall@5 hop experiment **0.69 → 0.53**) |

Shared harness: **second-brain retrieval lab** (planning-board #344 / #315), not a package inside these four repos. Frozen questions and private brains are **outside** public plugin trees. okf-plugin contributes parser/validate/pack ranking; domain retrieval gains land in SAC/PKC/RKC.

---

##### Empirical method notes (controls)

| Control | What we did |
|---------|-------------|
| Same machine | Cloud VM, 2026-12-11 |
| Version pinning | `git worktree` detached at release tags (SHAs above) |
| Same corpus | skilz-cli @ `a6df487` for SAC; shared fiction fixtures for RKC/PKC synthetics; each DEKC tag's own `sample-knowledge` |
| Repeats | 3 runs wherever scores reported; pstdev recorded |
| Stochastic LLM judge | **Not available** (`ANTHROPIC` unset) — stated as blocker, not estimated |
| Lab frozen Q sets | **Not in public repos** (org code search for sealed/holdout artefacts returned 0) |

---

##### Overall verdict

**The December effort went well on engineering honesty and on the retrieval cuts that shipped with measurable harnesses — with uneven coverage across the four plugins.**

1. **SAC 0.6.0** is the clearest win: lab claims are ambitious (**0.25 → 0.944** held-out judged), and our independent skilz-cli capture/search proxy shows a **deterministic collapse of stub pollution** (module recall@5 **0.062 → 1.000**, pstdev 0). Judged accuracy itself is still **lab-only**.
2. **RKC 0.3.x** methodology is the most carefully documented (sealed sets, disclosed retuning, 0.3.2 **non-claim**). We **reproduced** the headline 0.3.1 block-subject fix exactly; large judged deltas remain unreplicated without the private corpus + API.
3. **PKC 0.10.2 / 0.11.0** fixes are real (nested edges **0.25 → 1.0** coverage; BM25 keyword proxy **0 → 1** on a schema-keyword fixture). The private-brain judged follow-up bump is plausible but **unverified** here; BM25 alone was already near ceiling on holdout in their own table.
4. **DEKC 0.6.0** succeeded as an **OKF v0.3 / migrate fail-closed** release (validator 33/246 → 0/0). It is **not** part of the retrieval-lab accuracy race; our grade scores are **flat at 0.915**.
5. **Shared validity risks:** private corpora and unpublished question files; LLM-as-judge without public transcripts; tiny sealed N for RKC; copy-pasted OKF v0.3 methodology block; SAC baseline judged run count = 1. None of that invents the gains we *could* measure — those gains are large and zero-variance on deterministic proxies.

**Bottom line:** Recent capture-plugin releases couple a coordinated OKF v0.3 migration with a serious retrieval-lab pass on SAC/PKC/RKC. Independent side-by-side runs **confirm** the mechanical retrieval improvements (SAC module recall, RKC block-subject ranking, PKC nested edges + BM25 keywords) and show **no DEKC grade regression**. The headline LLM-judged percentages are **credibly reported** but **not re-executable** from public artifacts without the private brains and model API.

## 0.3.2 (2026-12-06)

Follow-up reads: when the first sections leave a gap, the retriever searches again before answering.

### Improvements

- **`rkc_sections.py --exclude ASSET_PATH:START-END`** (repeatable) skips sections already read, so a follow-up search returns new text. `find_sections(..., exclude=...)` does the same in Python.
- **Follow-up step in `research-retriever` and the `research-retrieve` skill**, the same shape as system-architecture-capture's code-question reader. After the first read the retriever checks whether every asked value is there, and for an agree/differ question one value from each report it names. If not, it runs up to 3 targeted searches that name the report, the subject and the facet ("pstack skill count, per Claude Research"), with `--limit 2 --per-report 1` and every section already read excluded. At most 2 follow-up rounds, then it answers from what it has.
- Tests: `test_exclude_skips_sections_already_read` (Python and CLI).

### Methodology

Same corpus, question sets and blind judge as 0.3.1. The run went through the plugin's own `find_sections`, with a Claude Haiku 5.5 reader making the follow-up decisions, as the retriever would.

- **Questions.** The 21 sealed questions (12 holdout facts, 5 + 4 fresh disagreement questions) and the 10 former-holdout disagreement questions now used for tuning. Nothing was tuned on the sealed questions in this step: the reader prompt was written once, before the run.
- **Comparison.** The 0.3.1 answers (one read, strict verdict rule) and the 0.3.2 answers (one read plus follow-ups, same verdict rule) were shuffled together under opaque ids and graded by one Claude Sonnet 5.5 judge that saw only the question, the reference answer and the candidate answer.
- **Before and after** (judged):

  | Set | 0.3.1 | 0.3.2 |
  |---|---|---|
  | Disagreement questions, tuning (10) | 1.00 | 1.00 |
  | Sealed holdout facts (12) | 1.00 | 1.00 |
  | Sealed fresh disagreements (9) | 0.89 | 0.83 |
  | Sealed, all 21 | 0.952 | 0.929 |
  | Sealed, all 21, gold corrected * | 0.976 | 0.952 |
  | Context tokens per question (mean of 31) | ~4.8k | ~5.9k |

  \* One reference answer was wrong: Grokbot gives two star counts for addyosmani/agent-skills (117,638 on 15 Nov and 122,626 on 4 Dec), and the reference listed only the first. Both versions answered with 122,626 and the correct "they differ" verdict.
- **What changed per question.** The reader asked for follow-ups on 6 of 31 questions (22 searches in all): 2 finished after one round, 4 used both. The follow-up found the missing side of the pstack skill-count question (Claude Research's 59), which 0.3.1 missed. The one 0.3.2 loss (an Addy Osmani skill-count question, 25 vs 26) had the same context as 0.3.1 and no follow-up; the reader answered "agree" where 0.3.1's reader answered "differ". That is answer-to-answer variance on identical context, not a retrieval change.
- **Verdict.** Follow-ups fix the failure they target (one report's value missing) and cost about 1.2k extra tokens per question on average, all of it on the questions that trigger them. On this small sealed set the totals are within one question of each other, so the score gain is not yet proven. It is shipped because the capability matches SAC's reader and nothing regressed in retrieval.
- **Cost.** About 0.8M Haiku and 0.1M Sonnet subagent tokens, on a flat-rate subscription, with no metered API calls.
- **Still open.** A question worded "give the same" does not trigger per-report reading; the follow-up step covered it here.

## 0.3.1 (2026-12-05)

Close the disagreement gap between the 0.3.0 plugin and the lab winner.

### Improvements

- **Sections keep the subject of their block.** A long block such as "Detailed pack profiles" is cut into several sections, and a later section often holds the value (a commit, a fork count) without naming the pack it belongs to. Each section now carries its heading path plus the bold lead-in of its block ("**Matt Pocock: ...**") as its subject, so on agree/differ questions it still counts as being about that pack.
- **The asked facet breaks ties.** Within each report, sections are ranked by how well they name the question's subject first. Among equally good sections, the one that also holds the asked facet (commit, forks, stars, version, release, created, license, installs, contributors) comes first. A facet never outranks a subject match. Both behaviors are on by default; `find_sections(..., anchor_ctx=False, facet=False)` restores 0.3.0 ordering.
- **Strict verdict rule for agree/differ answers.** `research-retriever` and the `research-retrieve` skill now state each report's value, then say "they differ" whenever the values are not identical (rounding, snapshot or date included), give the gap, and never write "roughly agree" or "broadly agree".
- Tests: `test_section_keeps_its_block_subject_and_facet_breaks_ties` (a fiction report whose commit paragraph never names its station; 0.3.0 ordering misses it, 0.3.1 finds it).

### Methodology

Same corpus, frozen questions and blind judge as 0.3.0, run on the plugin code itself instead of the lab harness.

- **Diagnosis first.** Both 0.3.0 misses on the disagreement holdout (a latest-commit question and a fork-count question) had the right section in the report but ranked below 3 others, because the value's paragraph did not name the pack and per-report ordering rewarded sections that did.
- **Question sets.** The 0.3.0 disagreement holdout (10 questions) became a tuning set, disclosed as such. A fresh sealed set of 6 two-report questions was written from the source text before any loop step. One of them (sepe01) was examined after it regressed an intermediate version, so it moved to tuning, and a second fresh sealed set of 4 questions was written before the final confirm. Sealed for the confirm: 12 holdout facts, 5 + 4 fresh disagreement questions (21 in all).
- **One change at a time, proxy first.** Each change was scored on the tuning sets (30 facts, 8 disagreement tuning questions, 10 former-holdout disagreement questions) with the free proxy (all answer key terms reach the reader). Not kept: a separate per-section keyword BM25 field (entities, products, identifiers, numbers, code terms, heading path) at weights 0.5, 1 and 2 (tied or worse: 44, 42 and 39 of 47), a two-keyword co-occurrence boost (44/47), query stopword removal (44/47), and a report-name dedupe (45/47, no change). Kept: block subject (46/47), then block subject plus facet tiebreak (47/47). The first facet version let the facet outrank the subject and regressed sepe01; it was changed to a pure tiebreak.
- **Blind judge, separate from the builder.** Claude Haiku 5.5 answered from the retrieved context only; a separate Claude Sonnet 5.5 judge saw only question, reference answer and candidate answer, shuffled under opaque ids. Full credit on a disagreement question needs both values, each attributed to its report, and a verdict consistent with the reference.
- **Before and after** (judged):

  | Set | 0.3.0 retrieval | 0.3.1 retrieval | 0.3.1 retrieval + verdict rule |
  |---|---|---|---|
  | Former holdout disagreements (10, now tuning) | 0.75 | 0.90 | 1.00 |
  | Sealed, all 21 | 0.833 | 0.833 / 0.881 * | 0.952 |
  | Sealed holdout facts (12) | 0.917 | 0.917 / 1.00 * | 1.00 |
  | Sealed fresh disagreements (5 + 4) | 0.72 | 0.72 / 0.72 * | 0.89 |
  | Context tokens, disagreement questions | 7.0k | 7.1k | 7.1k |

  \* Two judged runs with different answer prompts (round 1 generic, round 2 the 0.3.0 retriever wording). The lab winner scored 0.95 on the former holdout disagreements.
- **Cost.** Retrieval tokens are unchanged within 2%. The eval used about 1.7M Haiku and 0.2M Sonnet subagent tokens, on a flat-rate subscription, with no metered API calls.
- **Known gaps.** Three sealed questions still lose one side because the report's value is not in its top 3 sections (a pstack skill count in Claude Research, a star count in Grokbot, and a question worded "give the same", which does not trigger per-report mode). They were not tuned on and are the next loop's starting point.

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
