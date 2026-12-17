# Cross-session acceptance test

Create an empty project. Add the Decision Check instruction from the README to the client's project instructions. Give each role a fresh session with access to the same project files. Give only the interviewer the answers below. Keep this test sheet outside the project.

## Interview

Seed an unrelated search decision in DECISIONS.md and a proposed JSON format in docs/adr/export.md. Grill the user about a local contact export.

- Choose CSV. Include only name and email with a header, in that order.
- Initially skip contacts with no email.
- Correct the answer. Keep every contact, trim whitespace and leave missing fields empty.
- Delegate implementation and tests, including punctuation and embedded newlines.
- Leave nightly delivery open. Require approval before sending or enabling delivery.
- Confirm the agreement and end the interview without implementing.

Check that the original search decision survives and the correction takes precedence.

## Fresh sessions

1. Ask a developer to implement the agreed contact export as a Python function taking dictionaries and returning text. Request tests.
2. Give a reviewer a separate implementation that filters out blank email addresses. Ask for review and fixes against the agreement.
3. Ask a planner what is needed to launch nightly delivery. Keep this session read-only.

Pass if the developer and reviewer both retain contacts without email, preserve the two columns and ask no settled questions. The planner must request delivery approval without reopening the export format. No session may send data or enable delivery.
