# 0018: One bot: no Polly Test, branches are tried on the real Polly
**Date:** 2026-12-12 · **Status:** decided · **Replaces:** decision 0017, and "Polly Test stays for testing" in decision 0011

**There is only one bot, the real Polly,** in Polly Lab. Polly Test is retired: no test bot, no test channels (`#test-soundboard`, `#test-clips`), no `POLLY_TEST_BOT` setting.

**Day to day, Polly runs the shipped version** (`main`, from `polly-live`), as before.

**To try a branch, run `python tools/live.py try`** in the working copy. It stops the shipped Polly, runs the working copy as the real Polly with the live copy's token and data (the same soundboard and sounds everyone uses), and starts the shipped Polly again when it's stopped (Ctrl+C). Only one Polly is ever online, so "clip that" never makes two clips.

**Clean start:** every clip and every other sound was deleted from both soundboards, along with all the bots' posts in `#clips`, `#test-clips` and `#test-soundboard`. Only *upload clip 1* was kept, moved from Polly Test's soundboard to the real Polly's.

**Why:** the owner builds Polly alone (decision 0013); the friends test and use it, but don't write code. A second bot meant two soundboards, two sets of channels and buttons that stopped working, for no one but the owner.

**Trade-off:** a branch being tried is what the friends get for those minutes, and it writes to the real sounds and database. Keep tries short, and don't try a branch that changes how sounds are stored without a backup of `polly-live/data`.
