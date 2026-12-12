# Capture plugin release review

Independent review of the December 2026 SAC / PKC / RKC / DEKC release wave (2026-12-11). Archived here so release notes can cite a stable in-repo path.

---

Review of recent SpillwaveSolutions OKF ContentPack releases for **system-architecture-capture (SAC)**, **project-knowledge-capture (PKC)**, **research-knowledge-capture (RKC)**, and **data-engineering-knowledge-capture (DEKC)**, plus **okf-plugin** where shared methodology / eval harness ties in.

Primary evidence: tagged releases, `CHANGELOG.md`, GitHub release bodies, in-repo eval docs/tests, and **side-by-side empirical runs** on a cloud VM (2026-12-11). No Anthropic API key was available, so LLM-judge answer-accuracy numbers from the "second-brain retrieval lab" could **not** be re-scored; deterministic proxies and in-repo harnesses were run instead.

## Shared release wave (OKF v0.3)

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

## 1. system-architecture-capture (SAC)

### What changed recently

| Version | Date | SHA | Highlights |
|---------|------|-----|------------|
| **v0.7.0** | 2026-12-08 | `eafa147` | OKF v0.3 trust shapes, YAML-safe quoting, OKF validator in CI |
| **v0.6.0** | 2026-12-05 | `bd40c6a` | **Code retrieval core** from retrieval lab (#344): module code bodies, BM25+identifier search, section reads, reader loop; nested `rel:` maps |
| v0.5.7 | 2026-09-19 | `8f24df0` | rg-path / fail-closed rg (baseline for retrieval claims) |

Doc: `docs/retrieval-lab.md` in the SAC repo.

### Claimed evals & numbers

**Harness (lab):** frozen facts on book-gen + **skilz-cli @ `a6df487`** (26 tuning / 12 held out); Haiku answers; blind Sonnet judge (1 / 0.5 / 0); held-out never used for tuning; winners confirmed with 3 repeats; judge–human agreement claimed **97%**.

**Claimed before/after on plugin output (skilz-cli):**

| | Tuning | Held out | Recall@5 | Tokens |
|---|--------|----------|----------|--------|
| 0.5.7 (1 run) | **0.308** | **0.250** | **0.00** / **0.00** | ~5k |
| 0.6.0 (3 runs) | **0.840** | **0.944** | **0.73** / **0.67** | ~7k |

Not shipped: lazy reader (held-out **0.958 → 0.833**), book-gen extras, doc2query, extra hop.

### Empirical verification (this review)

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

## 2. project-knowledge-capture (PKC)

### What changed recently

| Version | Date | SHA | Highlights |
|---------|------|-----|------------|
| **v0.12.0** | 2026-12-08 | `e470fbf` | OKF v0.3 trust shapes |
| **v0.11.0** | 2026-12-06 | `a8b9323` | Opt-in BM25 + schema keyword field; follow-up reads |
| **v0.10.2** | 2026-12-05 | `734fc8c` | Nested `rel:` map edges restored (lab-found) |
| v0.10.1 | 2026-10-21 | `80712a7` | Schema completeness (pre–nested-rel / BM25) |

### Claimed evals & numbers

Private client brain (**3,607** notes; not in repo). **36** frozen Qs (22 tune / 14 holdout). Haiku + blind Sonnet.

**v0.11.0 BM25 + keyword field (3 runs):**

| | Tuning | Held out | Tokens |
|---|--------|----------|--------|
| Before | 0.852 | 0.917 | 8.8k |
| After | **0.917** | **0.905** | **7.3k (−17%)** |

Plugin-only recall@5: tuning **0.64 → 0.73**; held out **0.86 → 0.86**.

Follow-up reads (1 run each): held out **0.893 → 0.964**; all-36 **0.917 → 0.944**.

**v0.10.2 nested `rel:`:** **597** dropped edges on that brain; judged scores **unchanged** with fix alone; graph hop rejected (1.9× tokens, recall@5 **0.69 → 0.53**).

### Empirical verification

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

## 3. research-knowledge-capture (RKC)

### What changed recently

| Version | Date | SHA | Highlights |
|---------|------|-----|------------|
| **v0.4.0** | 2026-12-08 | `0f74426` | OKF v0.3 |
| **v0.3.2** | 2026-12-06 | `0aa35a3` | Follow-up reads (`--exclude`) |
| **v0.3.1** | 2026-12-05 | `6ce59ec` | Block subject + facet tiebreak; strict verdict rule |
| **v0.3.0** | 2026-12-05 | `1a89c3a` | `rkc_sections.py` dump-section retrieval |
| v0.2.11 | 2026-11-05 | `163164b` | Pre-sections baseline |

### Claimed evals & numbers

Real multi-vendor research corpus (six deep-research reports + ledger). Frozen/sealed questions; Haiku + blind Sonnet; key-term proxy used in loop.

**Lab / plugin claims (judged):**

| Cut | Metric | Before → After |
|-----|--------|----------------|
| 0.3.0 lab | Sealed holdout (22) | **0.705 → 0.932** |
| 0.3.0 lab | Holdout disagreements (10) | **0.55 → 0.95** |
| 0.3.1 | Former holdout disagreements (now tuning) | **0.75 → 1.00** (with verdict rule) |
| 0.3.1 | Sealed all 21 | **0.833 → 0.952** (with verdict rule) |
| 0.3.2 | Sealed all 21 | **0.952 → 0.929** (authors: gain **not proven**; shipped for parity) |

### Empirical verification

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

## 4. data-engineering-knowledge-capture (DEKC)

### What changed recently

| Version | Date | SHA | Highlights |
|---------|------|-----|------------|
| **v0.6.0** | 2026-12-11 (tag; changelog header 2026-12-08) | `b2635e9` | OKF v0.3 + fail-closed migrate (#60/#62); sample validator **33 err / 246 warn → 0 / 0** |
| v0.5.3 | 2026-09-12 | `81002fd` | Plan → signal-gated orch/ELT fan-out |
| v0.5.2 | 2026-09-12 | `46c9f64` | Query-time `data-retriever` |
| v0.5.0 | 2026-08-30 | `4926577` | Retrieval ladder (SQLite/FTS5 + rg) |

### Evals that exist

**Not** the retrieval-lab judged Q&A loop. Instead:

- Rubrics under `evaluation/` in the DEKC repo (RE aggregate threshold **0.75**; lineage **0.80**; business **0.72**; stream/job **0.70**)
- Automated partial scores: `scripts/dekc_grade.py`
- Adversarial LLM skeptics (process, not published numerical before/after in recent changelogs)
- Release notes for 0.6.0: retrieval **identity** check on sample (search/lineage/pack same ranking); Tech Council rounds; fail-closed migrate fixes

**No claimed judged-answer before/after** for DEKC in the Dec retrieval-lab wave.

### Empirical verification

**`dekc_grade.py --bundle sample-knowledge --json`**, 3 runs each:

| Version | SHA | score | pass | pstdev | criteria (stable) |
|---------|-----|-------|------|--------|-------------------|
| 0.5.3 | `81002fd` | **0.915** | True | 0 | structural 0.9, lineage 1.0, stream/job 1.0, business 0.92, evidence 0.645, adversarial 1.0 |
| 0.6.0 | `b2635e9` | **0.915** | True | 0 | **identical** |

**`tests/test_retrieval_ladder.py`:** OK ×3 on both 0.5.3 and 0.6.0.

**Assessment:** Recent DEKC release is a **schema/migration correctness** cut, not a retrieval quality leap. Automated grade **unchanged** — consistent with "retrieval did not change" messaging. Rubric/adversarial RE grading is a **different** eval family (capture fidelity), sound as a gate, but **no public before/after RE scores** were claimed or found for this window. Evidence criterion stuck at **0.645** on the sample (below some human-rubric bars) — grade still passes via other weights.

---

## 5. okf-plugin (shared substrate)

| Version | Date | SHA | Role in this story |
|---------|------|-----|--------------------|
| **v0.9.0** | 2026-12-08 | `8aeb498` | OKF v0.3 envelope; derived rank opt-in (off) |
| v0.8.5 | 2026-12-05 | `7ad38f0` | Nested map keys no longer clobber `type` |
| v0.8.4 | 2026-12-05 | `14aeee0` | Nested `rel:` parse (same lab finding as PKC 0.10.2; recall@5 hop experiment **0.69 → 0.53**) |

Shared harness: **second-brain retrieval lab** (planning-board #344 / #315), not a package inside these four repos. Frozen questions and private brains are **outside** public plugin trees. okf-plugin contributes parser/validate/pack ranking; domain retrieval gains land in SAC/PKC/RKC.

---

## Empirical method notes (controls)

| Control | What we did |
|---------|-------------|
| Same machine | Cloud VM, 2026-12-11 |
| Version pinning | `git worktree` detached at release tags (SHAs above) |
| Same corpus | skilz-cli @ `a6df487` for SAC; shared fiction fixtures for RKC/PKC synthetics; each DEKC tag's own `sample-knowledge` |
| Repeats | 3 runs wherever scores reported; pstdev recorded |
| Stochastic LLM judge | **Not available** (`ANTHROPIC` unset) — stated as blocker, not estimated |
| Lab frozen Q sets | **Not in public repos** (org code search for sealed/holdout artefacts returned 0) |

---

## Overall verdict

**The December effort went well on engineering honesty and on the retrieval cuts that shipped with measurable harnesses — with uneven coverage across the four plugins.**

1. **SAC 0.6.0** is the clearest win: lab claims are ambitious (**0.25 → 0.944** held-out judged), and our independent skilz-cli capture/search proxy shows a **deterministic collapse of stub pollution** (module recall@5 **0.062 → 1.000**, pstdev 0). Judged accuracy itself is still **lab-only**.
2. **RKC 0.3.x** methodology is the most carefully documented (sealed sets, disclosed retuning, 0.3.2 **non-claim**). We **reproduced** the headline 0.3.1 block-subject fix exactly; large judged deltas remain unreplicated without the private corpus + API.
3. **PKC 0.10.2 / 0.11.0** fixes are real (nested edges **0.25 → 1.0** coverage; BM25 keyword proxy **0 → 1** on a schema-keyword fixture). The private-brain judged follow-up bump is plausible but **unverified** here; BM25 alone was already near ceiling on holdout in their own table.
4. **DEKC 0.6.0** succeeded as an **OKF v0.3 / migrate fail-closed** release (validator 33/246 → 0/0). It is **not** part of the retrieval-lab accuracy race; our grade scores are **flat at 0.915**.
5. **Shared validity risks:** private corpora and unpublished question files; LLM-as-judge without public transcripts; tiny sealed N for RKC; copy-pasted OKF v0.3 methodology block; SAC baseline judged run count = 1. None of that invents the gains we *could* measure — those gains are large and zero-variance on deterministic proxies.

**Bottom line:** Recent capture-plugin releases couple a coordinated OKF v0.3 migration with a serious retrieval-lab pass on SAC/PKC/RKC. Independent side-by-side runs **confirm** the mechanical retrieval improvements (SAC module recall, RKC block-subject ranking, PKC nested edges + BM25 keywords) and show **no DEKC grade regression**. The headline LLM-judged percentages are **credibly reported** but **not re-executable** from public artifacts without the private brains and model API.
