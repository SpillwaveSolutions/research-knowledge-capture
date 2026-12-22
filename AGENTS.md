# AGENTS.md — research-knowledge-capture

Layer 0 ContentPack. OKF Markdown + YAML is the source of truth.

## Ask with a decision card

Whenever you need anything from the user (a question, an approval, a merge, a restart, a choice, any "needs you" item),
ask with a decision card. This is the default in every session. The user runs many projects at once and should be able to
see what you need and answer it with one tap.

- **Use the card tool you have.** In a project thread that is `request_decision`. In a Claude Code session it is
  `AskUserQuestion`. In another agent, use its multiple-choice question tool.
- **Never leave the ask in plain text.** Do not end a turn with "let me know", "waiting on you", or an open-ended
  question, and never ask the user to type a reply such as "go" or "1".
- **Write the card so it makes sense on its own.** Ask one question that names the thing to decide. Give two to four
  options, say in one sentence what happens with each, and mark the one you recommend. Leave URLs out of the options.
- **Turn an open-ended question into choices.** Work out the most likely answers yourself and offer those.
- **Post the card as soon as you know you need the answer.** Keep working on the recommended option while you wait,
  unless that step cannot be undone.
- **Ask once.** Do not repeat the question in a message next to the card.
- **If the choice is small and easy to undo, do not ask.** Do it and say what you did.

If you cannot post a card (a Remote Control session, a subagent, a headless run), do not ask the user in text. Give the
question, the options, and your recommendation to the thread or agent that manages you. The thread that will act on the
answer posts the card. If nothing manages you, end with the same question as a short numbered list, recommended option first.

## Hosts

| Host | Manifest |
| --- | --- |
| Agent Plugins 1.0 | `plugin.json` + `skills/` |
| Claude Code | `.claude-plugin/` |
| Grok Build | Claude layout + `.grok-plugin/` |
| Codex | `.codex-plugin/` (`$research-ingest`) |
| Cursor | `.cursor-plugin/` + `.cursor/rules/` |

## Commands

- `/research-ingest` · `$research-ingest`
- `/research-extract` · `$research-extract`
- `/research-pack` · `$research-pack`
- `/research-retrieve` · `$research-retrieve`
- `/research-search` · `$research-search`
- `/research-validate` · `$research-validate`
- `/research-spine` · `$research-spine`

Deterministic:

```
python3 scripts/rkc_ingest.py _inbox/research-dumps --knowledge knowledge --vendor grok --subject loop-policy
python3 scripts/rkc_extract.py --knowledge knowledge --asset research/source-assets/<sha>/original.md --subject-id <id>
python3 scripts/rkc_pack.py subject.loop-policy.01J8X000000000000000000001 --root sample-knowledge
python3 scripts/rkc_pack.py subject.loop-policy.01J8X000000000000000000001 --root sample-knowledge --summary
python3 scripts/rkc_search.py "false civic alerts" --root sample-knowledge --limit 5 --json
python3 scripts/rkc_sections.py "Do Gemini and Grok agree on false civic alerts?" --root sample-knowledge --json
python3 scripts/rkc_validate.py --root sample-knowledge
python3 scripts/rkc_spine.py --knowledge sample-knowledge --list-subjects
python3 tests/test_rkc.py
python3 tests/test_extract.py
python3 tests/test_plugin.py
python3 tests/test_bulk_fixes.py
python3 tests/test_spine.py
python3 tests/test_search.py
python3 tests/test_sections.py
```

Query-time retrieval: spawn `research-retriever` (`/research-retrieve`). Scoring and deep walks stay off the parent. Parent gets a summary card only. `rkc_search.py` is git-native (`rg` → scan). Layer 1 (`research-graph`) may feed seeds later and is not required for this cut.

## Operating principles

1. Eight nouns. Twelve registered rels. Unknown type/rel is an error.
2. IDs `<type-slug>.<subject-slug>.<ulid>`, immutable.
3. `claim_key` merge. Spine expansion on pack. Citation integrity on quotes.
4. Extractor is fail-closed: overlay quotes must match the source-asset; accepted/verified nodes are never auto-superseded.
5. Do not write Article or `draws_from`. content-media owns that bridge.
6. Actor `grok-bot/research-knowledge-capture`. Ready PR. No force-push.
7. Public samples are Northstar / Lumenfield fiction.

Layer 1 (`research-graph`) owns the Agent Brain projector. This plugin owns none of Chroma, BM25, or Kuzu. `rkc_sections.py` scores dump sections in memory at query time (BM25 formula, nothing indexed or stored); that is not a Layer 1 index.
