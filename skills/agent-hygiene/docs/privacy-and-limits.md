[English](privacy-and-limits.md) | [Русский](privacy-and-limits.ru.md)

# Privacy and limits

Details for the [Agent hygiene](../README.md) skill.

## Which chats are left out

**Private folders.** Claude Code chats of a private folder are left out by the folder name, without opening them. When that name has letters outside the Latin alphabet, and in Codex always, the code reads the chat until it meets its folder and stops there.

**Chats that reached into a private folder from elsewhere** are dropped whole, before a model sees any of them. In Claude Code this includes chats where an agent started by the chat opened a private file. In Codex the code does not see what such agents opened. The code recognises full and relative paths. When the way goes through a link to the folder, it recognises only a full path, and in a command only one without spaces.

**Private words** leave out every chat where they occur in the title, the messages, a path or a call. What a tool only returned is not searched for words. A word also matches inside longer words, so pick words that are not part of your daily work. To add folders or words later, tell the skill.

**Titles.** In the Claude desktop app the agent asks the app for the list of chats and sees every title, private ones included. The plan leaves out chats of a private folder and chats with a private word in the title. A chat that is private only by its contents can still appear there by its title. The code cannot recognise a private talk by its meaning. The agent looks through the chat titles and drops the doubtful ones, but a private talk can stay behind a neutral title.

## Keys and passwords

Common keys and passwords are replaced with `***` by pattern. An unusual password, a name or an address can stay visible to the agent.

## What is kept on your computer

The skill keeps its files in `~/.agent-hygiene/`. The collected text of your messages is removed at the end of a run. The plan, your decisions, the list of mistakes and the reserve stay. An old reserve is only named in the plan: deleting it is up to you.

The skill's scripts do not use the network and run no commands found in chats.

## Changes

- If a file has changed since the plan was shown, the skill leaves it alone.
- With auto on, it removes dead lines of the memory index and moves a note to the reserve when another note has the same text. Skills, edits to other files, chats, scheduled tasks, connectors and new checks always need your yes.

## Limits

- It takes a few chats with corrections to find a repeated mistake. With little history there may be nothing to offer.
- Claude Code removes chats started in the terminal after 30 days by default. When the chats cover less than 30 days, the skill does not judge which skills are idle.
- A run reads weeks of messages, so it uses noticeably more tokens than a normal question. With gigabytes of chats, collecting takes minutes.
- If your agent works in a sandbox, allow it to write to `~/.agent-hygiene/`.
- The skill is confirmed on macOS. Windows and Linux are not confirmed.

## Tests

```bash
python3 -B -m unittest discover -s skills/agent-hygiene/tests
```

The tests use made-up data in a temporary folder.
