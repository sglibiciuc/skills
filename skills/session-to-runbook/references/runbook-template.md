# Runbook template

One page. A reader with no knowledge of the session it came from can start from the first line.

```markdown
# <What it gets done, as the task would be worded>

## When to use
<The situation as it looks from the inside, in the words a task would use. Then when it does not apply.>

## Before the run
<What must stop the run or be asked before the first side effect: inputs, access, limits, the user's decisions. Keep only what costs less than the mistake it prevents, and leave the section out when nothing does. Call the script that checks an item; with no script, say that the check is by hand.>

## Steps
1. <Action, with the exact command or file.> Done when <something you can observe>.
2. …

## Check
<How to tell that the result is right, by a route other than the steps themselves.>

## Traps
- <What goes wrong> → <what to do>. <Reason, if the fix would look wrong without it.>
```

- Keep the names, numbers and dates of the source session out of the steps. Put values that change into the "When to use" or a parameter.
- Move any step that needs no judgement into a script and call it from here.
- A threshold taken from one session is a guess: write it as a question to answer or say that it is one.
- Copy no secrets, personal data or private quotes from the transcript.
- Add front matter if the project's runbooks have it.
