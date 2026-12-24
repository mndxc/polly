# 0020: Polly stays on the owner's Mac, with no rented server
**Date:** 2026-12-24 · **Status:** decided · **Replaces:** milestone 4 (a cloud server with auto-deploy), and the parts of 0004, 0006, 0010 and 0011 that expected it

**Polly keeps running on the owner's own Mac** (decision 0011). Moving it to a rented server is no longer planned, now or later.

**Why:** the owner doesn't want to pay for a server. The Mac is free and already on, and runs speech recognition well.

**What we accept:** Polly is offline when the Mac is off, logged out, or asleep with the lid closed. Updating stays one command (`python tools/live.py update`).

**What stays possible:** the code is open, and its tests also pass on Linux, so anyone may adapt their own copy for a server. That's theirs to work out: it hasn't been tried, and it isn't a goal here.

**Rules out:** plans or features that only work with a rented server or another monthly cost.
