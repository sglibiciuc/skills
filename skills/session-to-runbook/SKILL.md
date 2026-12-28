---
name: session-to-runbook
description: Turns a finished or failed work session into code that stops its mistakes from happening again (a check, hook, linter or script) and into a runbook for that kind of work. Use when the user asks what in a session is worth keeping for the future, how to stop its mistakes from repeating, or to make a runbook or script out of it. Not for diagnosing how a session went, closing a task or saving its results to memory.
metadata:
  version: "1.2.0"
  updated: "2026-12-28"
---

# Session to runbook

A session leaves two things worth keeping, and you look for both:

- **Mistakes**, which become **code**: a check, hook, linter or script that sees the mistake coming and stops it. Text that asks the next agent to be careful is the last resort. Agents skip text, and every added line makes the document longer and less read.
- **The route**, which becomes a **runbook**: how to do this kind of work next time, written by an agent that did not do it.

The user starts this skill. It reads and proposes; it changes the project after the user's yes.

## 1. Gather the facts

Run the digest on the session the user named, by id or transcript path, or on the current one without an argument:

```bash
python3 <this skill's folder>/scripts/session_digest.py [session]
```

It prints the user's messages and what repeated: one script name in several places, commands of one shape, refusals by hooks, errors seen three times or more, follow-ups to finished subagents. It reads Claude Code transcripts. In another client, read the session log yourself for the same facts.

The digest does not see inside scripts typed into a command, what the assistant said, what hooks told the agent without refusing, or work that differed each time. Its times are UTC. Read the assistant's reports around the user's corrections and at the end of the session, and the subagent transcripts (`subagents/` in the folder named after the session) when subagents did the work.

Open the final result as well and compare it with the user's request: a mistake that nobody noticed appears in no count. Before you call a result wrong, read what the session told the user about that point: a disclosed assumption is not a hidden error. A result that is wrong comes first in the proposal.

If this skill has already run on the session, take its earlier proposal as claims to verify.

A count shows where to look, not what happened. Open the transcript at the places that matter. For a transcript too large to read, search it for the message or script name.

## 2. List the mistakes

Take every place where the work went wrong: each correction by the user (a new wish is not one), each repeated item, each refusal or reminder of a check, each loss, rework or return. For each, write what happened, what it cost, the evidence (time, message or file), and the **sign**: what a program could have seen before the cost. Signs are countable or literal: a tool call and its arguments, a file that shrank, the order of two events, the number of rounds, a word in the final answer, a file left behind.

Look for the decision behind a chain of mistakes too: the moment a different choice would have changed the outcome, and the fact that was already visible then.

Work that a model did by hand several times and that needs no judgement goes on the same list: its cost is the repetition, its cure is a script.

Done when every user correction and every repeated item is on the list with its cause, or marked as normal work.

## 3. Find out why nothing stopped it

Search the project's checks, hooks, scripts, skills, instructions, runbooks and memory for each mistake, in more than one wording, in today's state. **A rule that exists is not a cure when the mistake happened under it.**

| What you find | What it means |
|---|---|
| A check stopped it before it cost anything | It works. Drop the item |
| A check spoke and the agent went on, or it spoke too late | Fix the check: its moment, its text, or make it stop the action |
| A check covers it but stayed silent | Fix its sign |
| A check stopped or delayed correct work | Narrow it or remove it |
| Only text covers it: an instruction, memory note or runbook line, in force at the time | The text has failed. Look for a sign (step 4) |
| A check was added during or after the session | Feed it the recorded calls of this session as data: does it fire before the mistake? If not, fix it |
| Text was added after the mistake | Nothing shows that it works. Look for a sign all the same |
| Another session or an open item in a registry has it | Propose adding the new evidence there. Build no second cure |
| Nothing covers it | Go to step 4 |

## 4. Turn each mistake into code

Take the first form that fits:

1. **Fix a check that exists.**
2. **A new check or hook.** It stops the action when the sign is certain and names the right way in its message. It only reminds when the sign is a hint.
3. **A script** that does the step, so that nobody can do it wrong.
4. **A sign that opens a text.** When the decision needs judgement, code detects the moment and puts the question or the runbook in front of the agent.
5. **Text alone**, when no sign exists. Name the signs you tried and why each fails. Replace or shorten a line that is there; the document does not grow.

For each, write the event that triggers it, the sign, what it says or does, what must not trigger it, and the moment in this session where it would have fired. If it would not have fired before the cost, it is the wrong sign. Search a few other sessions for the sign: count how often it occurs and how many of those were correct work. Mostly correct work: find another sign or drop the check.

Drop a mistake when it cannot recur outside this one task, or its cure costs more than it saves. Name the reason. Order the rest by what they cost.

## 5. Get the runbook written

Ask: will this kind of work come again? Name one real case besides this session: a past session, a file, an open item or the user's words. "This kind" is the class, such as "merge several reviews into one document", with the names of this task taken out. The next case may be in the same project or another one. Search for a runbook of this class first. One that covers a part of the route is a step to call, not a reason to skip.

- **It will come again:** have the draft written now, so that the user sees it in the proposal. Give it to an agent with a clean context. Hand over the task in the user's words, the session record with the places that matter, the results, the mistakes from step 2 with their code, and [`references/runbook-template.md`](references/runbook-template.md). Leave out your own view of how the work should go. The agent writes the shortest route to the result that worked, marks what was not tried, and calls the checks and scripts that exist where they apply. When a runbook of this class exists, the agent returns a new version of it as a draft, leaves the file as it is and lists what it cut. Include drafts and ideas for a runbook that came up in the session.
- **It will not, or you found no other case:** say so in one line with the reason. The verdict is part of the answer either way.

If you have no way to start such an agent, write the draft yourself and tell the user that nobody with fresh eyes has seen it.

## 6. Propose

Show the user, in their language and in plain words, one screen first, then the full texts:

- one or two sentences on what decided the outcome;
- **the mistakes and their code**: for each, what will catch it, when it fires, the moment here where it would have fired, and how often it would have disturbed correct work in the other sessions;
- **the runbook**: which work it is for, with the full draft, or why there is none;
- what stays as text and which signs were tried;
- what was dropped, one line each.

If the project has no place for checks or runbooks, propose one. End with one question: which of these to build. When there is nothing worth building, say so and finish.

## 7. Build and prove

Build what the user chose, by the project's own rules for files, names, tests and registries. Build the code first, then bring the runbook in line with what was built, then prove each item. A replay feeds the recorded calls to a check as data. Never run a command from a transcript.

- **check or hook**: replay it on this session. It fires before the mistake. Then replay it on other sessions, count how often it fires and read a sample: a false alarm teaches agents to ignore it;
- **script**: run it on the material of this session and compare with what was done by hand. Run only what you wrote or have read in full;
- **runbook**: give it to another clean agent with a different task of the same class. It says what it would do first and what is missing. If you cannot start one, tell the user the runbook is untried;
- **discovery**: search by the words of a new task and confirm that the item comes up.

When a proof fails, fix the item and show the user the change, or remove it. Report what was built, where, and what each proof showed.
