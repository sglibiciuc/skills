# Session to runbook

Turns a finished or failed work session into two things: code that stops its mistakes from happening again (a check, hook, linter or script) and a runbook for that kind of work.

The skill reads the session and proposes. It changes your project only after you say yes.

## When to use

Ask at the end of a session, for example:

- "What from this session is worth keeping for next time?"
- "How do we stop these mistakes from happening again?"
- "Make a runbook out of this."

In Claude Code you can also run `/session-to-runbook`. The skill answers in your language.

## What you get

A one-screen proposal: what decided the outcome, each mistake with the check or script that would have caught it, a runbook draft if this kind of work will come again, and what was dropped. You choose what to build.

## Install

Download or clone this repository and copy the `skills/session-to-runbook/` folder:

- **Claude Code**: into `~/.claude/skills/`, or `.claude/skills/` in your project.
- **Codex**: into `~/.agents/skills/`, or `.agents/skills/` in your repository.

Then start a new session. There are no dependencies beyond Python 3 and its standard library. No memory system or other skills are needed.

## Which clients are supported

The automatic digest (`scripts/session_digest.py`) reads **Claude Code transcripts only**. It lists your messages, repeated commands and script names, hook refusals, repeated errors and follow-ups to subagents.

In other clients the agent collects the same facts from whatever session log it can read. If no log is available, it has nothing reliable to work from.

## Your data

The script reads the transcript on your computer, runs nothing from it and sends nothing anywhere. Its output goes to your agent, and so to your model provider.

It masks common credential formats with `***`, but this is a safety net, not a guarantee. For example, it does not catch `curl -u user:password`, `DB_PASS=`, cookies, `private_key=`, `Authorization: Token`, a key with no label, or personal data such as email addresses. File paths are printed as they are. Do not paste the output into public places without reading it.

Masking covers the script's output only. The agent also opens the transcript and the subagent transcripts directly, and in other clients reads the session log without the script, so it sees whatever they contain.

## License

[MIT](LICENSE)
