---
name: pr-review
description: "Review a SurgCoach pull request for behavior, data safety, privacy and evidence."
---

1. Check base, head, issue and scope. Read the whole diff, also removals, notebook outputs and binary files. Do not quote private lines.
2. Run the tests of the changed part, then all. Compare failures with the base in the same environment.
3. Check split, past-only windows, holds, label eligibility and trusted digests. Try to break the guard, not only to run its tests.
4. List findings by impact with file, line, how to repeat and how to undo. No finding is a valid result. Say what you did not test.

A review by the author or by an AI is not independent human approval. Do not post, approve or merge unless asked.
