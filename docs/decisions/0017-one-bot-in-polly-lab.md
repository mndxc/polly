# 0017: One bot online: the real Polly lives in Polly Lab
**Date:** 2026-12-12 · **Status:** replaced by 0018 · **Changes:** "test with Polly Test, never the real Polly" (CLAUDE.md, decision 0011)

**Day to day, only the real Polly is online,** in Polly Lab, running the shipped version (`main`, from `polly-live`). Polly Lab is where the friends use Polly; there is no separate "real server". Polly Test stays in Polly Lab but is offline unless unshipped code is being tried.

**When unshipped code needs a live test,** Claude starts Polly Test from the working copy and stops the real Polly for the test (`python tools/live.py stop`), then starts it again afterwards (`python tools/live.py start`). Never both at once in the same voice channel: each would hear "clip that" and make its own clip.

**Polly Test posts only in `#test-soundboard` and `#test-clips`** (`POLLY_TEST_BOT=on` in the working copy's `.env`), never in `#soundboard` or `#clips`. A Discord button only works while the bot that posted it is running, so test buttons among the real ones gave errors once Polly Test was off. The two bots also tidied each other's soundboards away. (Added 2026-12-12.)

**Why:** the owner doesn't want to keep track of two bots. With both in Polly Lab, every "clip that" made two clips (one from each), which looked like a bug.
