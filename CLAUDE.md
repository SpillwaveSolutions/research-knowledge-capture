# CLAUDE.md — research-knowledge-capture

Same plugin as AGENTS.md. Claude Code loads `.claude-plugin/plugin.json`.

Do not invent RKC types. Do not write `draws_from`. Run `scripts/rkc_validate.py` after edits under `knowledge/research/**`. After ingest, run `scripts/rkc_extract.py` (heuristic or `--overlay`). Overlay quotes must match the archived asset. Never auto-supersede accepted or verified nodes.

Q&A retrieval: spawn `research-retriever`. Do not pack inline in the parent. Never write PKC `Question` — use `ResearchQuestion`.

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
