# The Claude desktop app

For a session that has these tools. Each part stands alone: when a tool is missing or fails, leave its file out and go on. `rows` names what was not checked.

After the last `collect` and before `rows`, call each tool and save its answer as it came, unchanged:

| Tool | Arguments | File |
|---|---|---|
| `mcp__ccd_session_mgmt__list_sessions` | `{"limit": 5000}` | `RUN/raw/app-sessions.json` |
| `mcp__scheduled-tasks__list_scheduled_tasks` | none | `RUN/raw/app-scheduled.json` |
| `mcp__ccd_connectors__session_connectors_status` | none | `RUN/raw/app-connectors.json` |

When `rows` stops because an answer has changed, remove that file and go on.

Code leaves out pinned, grouped, running, unread chats, chats of a private folder or with a private word in the title, and servers that are not connectors of the user's account.

## Applying

`apply` returns these rows in `for_the_agent`:

- `app_chat_archive`: archive each id with `mcp__ccd_session_mgmt__archive_session`, in small batches. Archiving can remove the chat's git worktree with the files git ignores: say so when you ask. With more than 20 idle chats, offer the app's own setting for archiving inactive chats instead.
- `app_connector_off`: `mcp__ccd_connectors__set_session_connector_enabled`.
- `app_task_pause`: `mcp__scheduled-tasks__update_scheduled_task`, switched off, not deleted.

Pass the rows that worked to `finish --done`. A row that failed comes back in the next run.
