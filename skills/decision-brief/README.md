# Decision brief

Give your agent a request. It checks what already works, compares options and brings you a decision you can make one choice at a time.

## Install

Copy the whole `decision-brief` folder, including `references`, into the skills directory for your project.

| Tool | Project directory |
| --- | --- |
| Claude Code | `.claude/skills/` |
| Codex | `.agents/skills/` |
| [Gemini CLI](https://geminicli.com/docs/cli/skills/) | `.gemini/skills/` |

Start a new session. Give the agent web access for public research. You can use the skill without an existing project.

## Try it

> Use decision-brief. Our neighbors share tools. How can we keep two people from showing up for the same drill?

Read the [sample brief](references/examples/borrowing-a-drill.md). Reply in your own language, for example “1 yes, 2 no, 3 yes” or “I accept all recommendations.” Approval records the decision. Implementation takes a separate request.
