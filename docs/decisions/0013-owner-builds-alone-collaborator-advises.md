# 0013: The owner builds Polly alone; the collaborator only advises
**Date:** 2026-12-12 · **Status:** decided · **Replaces:** the two-developer parts of 0006 and 0008

**The collaborator isn't developing Polly.** He won't clone the repo, run a test bot or open pull requests. When he has ideas or recommendations, the owner brings them into a session here, and they're built and written down in this repo like any other decision.

**What changes**
- One developer (the owner, on macOS). No collaborator setup steps: no repo access, no test bot or test server for him, no PRs to review.
- The owner merges their own PRs with the admin bypass (the routine in `CLAUDE.md`). The "protect main" rule stays, since it costs nothing.
- **Code still has to work on Windows** (decision 0009 notes): the friends or a future helper may run it there, and the cross-platform rule is cheap to keep.
- **Craig recordings (0008):** his Craig processor is his own project. Milestone 5½ (importing its clips) is on hold until he says he wants it. `docs/clip-import-format.md` stays as a draft; the owner may change it freely until someone actually builds against it.

**Why:** the collaborator turned out not to be interested in helping develop the project in this way. Planning around two developers was adding steps nobody would take.

**Rules out:** waiting on the collaborator for anything.
