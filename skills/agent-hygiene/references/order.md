# Order

`rows RUN` finds what code can prove:

| Finding | What happens to it | Asks |
|---|---|---|
| an index line of Claude Code's memory that points to a missing note | the line is removed | small, undoable |
| two memory notes with the same text | the second goes to the reserve | small, undoable |
| chats without activity | archived in the app | always |
| a skill nobody used in the period | goes to the reserve | always |
| a task folder the app does not list | goes to the reserve | always |
| a one-time task that has passed, a broken or idle connector | switched off in the app | always |
| notes missing from the index, an index too long to load, an old reserve | only named | |

It judges idle skills only when the journals cover the whole period. It leaves alone a linked skill and one that a scheduled task or the user's global instructions name.

## Add your judgement

Read the plan. A skill may be idle because its work is rare by nature, such as a yearly report: leave it out of your question. Open the notes that the plan names, and the ones a chat has proved wrong.

Write what you find to `RUN/model/findings.json` and run `rows` again:

```json
[{"path": "<absolute path>", "text": "<what is wrong, one sentence>", "do": "edit", "change": "<exactly what will be different>"}]
```

`do` is one of:

- `edit`: a file, by you, after the yes. Code copies it to the reserve first;
- `note_move`: a memory note goes to the reserve;
- `skill_move`: a skill folder goes to the reserve;
- `skill_manual`: the skill stays, only the user can call it. Claude Code only.

Without `do` the row only informs. A finding about an object the plan already has joins its row, and its `do` wins. Any other tool can add its findings through this file too.

To keep an object out of every plan, use `setup --keep <key>` with the key from `RUN/rows.json`.

## Before you show the plan

When you can start an agent with a clean context, have it check the plan: give it `plan.md`, `findings.json` and the paths, without your reasons. It reports wrong facts, dangerous changes and rows that go against something the user decided. Check its remarks yourself and build the rows again.
