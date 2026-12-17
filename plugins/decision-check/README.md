# Decision Check

Confirm a plan once. Let the next agent pick up the work from the project files.

Use Decision Check with [grilling or grill-me](https://github.com/mattpocock/skills), or on its own when a project already has a decision log.

## Install

### Claude Code

```sh
claude plugin marketplace add sglibiciuc/skills
claude plugin install decision-check@sglibiciuc
```

### Codex

```sh
codex plugin marketplace add sglibiciuc/skills
codex plugin add decision-check@sglibiciuc
```

### Gemini CLI

From the root of your local checkout of this repository, run:

```sh
gemini extensions link "$PWD/plugins/decision-check"
gemini skills list
```

Review the link prompt. Keep the checkout in place. Changes take effect on startup.

Start a fresh session in your project after installation.

## Try it across two sessions

Start an interview.

> Use decision-check with grilling for the contact export. Save the agreement when I confirm it.

Suppose you choose CSV and initially ask to skip contacts without email. Then you change your mind. Keep every contact. Leave nightly delivery open.

After confirmation, check `DECISIONS.md`. It should record the correction and say that only delivery needs another decision.

Start a fresh session in the same project.

> Use decision-check. Implement and review the contact export.

The agent should keep contacts without email and fix any filter that drops them. It can finish the export without asking about delivery. Sending the file still needs approval.

## Make the check routine

Add this line to the project instructions your client reads, such as `CLAUDE.md`, `AGENTS.md` or `GEMINI.md`.

> Use decision-check at confirmation and when implementing, reviewing or fixing a task. Check the agreement before asking me a question.

The client controls skill selection. For a specific run, name the skill in your request. The plugin cannot intercept every message.

Give the next agent access to the saved file. If the project is read-only, the skill returns the handoff in chat for you to pass along.

## Choose a decision log

By default the skill searches Markdown under `docs/adr/` and saves confirmed agreements in the project’s `DECISIONS.md`. To replace both defaults, create `.decision-check` at the project root with one relative path per line.

```text
architecture/records
team/choices.md
```

The first explicit Markdown file receives new agreements. If you list only directories, the skill uses `DECISIONS.md` in the first one.

The optional Python 3 helper prints matching lines and their locations. Exit code 2 means the search was incomplete. Without Python, the agent searches directly.

## License

[MIT](LICENSE)
