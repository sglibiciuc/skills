[English](README.md) | [Русский](README.ru.md)

# Agent hygiene

You correct an AI agent, and next week another chat makes the same mistake. Agent hygiene reads your past chats, finds what you had to say more than once, and offers a check that stops the mistake. It also finds idle skills, broken memory notes and old chats, and tidies them once you agree.

You read a short message and answer one question.

## Example

You type `/agent-hygiene` and get something like this:

> In four weeks you had to say one thing in five chats: "I already told you, the staging database, not production." The rule is in `CLAUDE.md`, and the agent skipped it. I built a check that reminds the agent before a command that names the production database.
>
> Two skills had no use in 60 days, and one line of the memory index points to a missing note. Nothing has been changed. Details: `plan.md`.
>
> Shall I switch the check on?

You can also say "Why do my agents keep making the same mistakes?" or "Clean up my Claude Code setup."

## Install

Download this repository and copy the `skills/agent-hygiene/` folder:

- for Claude Code, into `~/.claude/skills/`;
- for Codex, into `~/.agents/skills/`.

Start a new session and call the skill: `/agent-hygiene` in Claude Code, `$agent-hygiene` in Codex. You need Python 3.8 or newer.

On the first run the skill asks which folders and topics are private. It reads no chat before you answer.

## What it can do

| | Claude Code | Codex |
|---|---|---|
| Find repeated mistakes and offer a check | yes | yes |
| Find idle skills | yes | yes |
| Tidy memory notes | yes | no |
| Tidy old chats, scheduled tasks and connectors | in the Claude desktop app | no |

The plan names the main parts the skill could not check. With the optional [session-to-runbook](https://github.com/sglibiciuc/skills/tree/main/skills/session-to-runbook) skill installed, it looks deeper for the cause of a mistake.

## You decide what changes

1. The first run changes nothing in your setup. You get a plan: what would change, where, and how to undo it.
2. After your yes the skill does only what you agreed to.
3. Later you can let it make small undoable fixes to memory notes without asking: say "turn on auto". Everything else always waits for your yes.

## Undo

Say "undo the cleanup". The skill does not delete your files: it moves them to a reserve and brings them back from there. Chats, scheduled tasks and connectors are switched back in the app, and a check is removed.

One thing may not come back. When a chat is archived, the app can remove the separate git worktree of that chat, together with files git ignores. The skill warns you before you answer.

## Privacy

The skill's code works on your computer and sends nothing over the network. It leaves out the chats you marked as private and hides common keys and passwords. The rest of your messages is read by your agent, so it goes to your model provider, as in any chat. In the Claude desktop app the agent also gets the list of your chats with their titles, private ones included.

The filter can miss something: a private talk under a neutral title, or an unusual password. Name your private folders and words on the first run. [How the filter works and what it does not catch](docs/privacy-and-limits.md).

## License

[MIT](LICENSE)
