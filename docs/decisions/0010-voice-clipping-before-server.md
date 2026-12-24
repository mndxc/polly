# 0010: Voice clipping comes right after the soundboard
**Date:** 2026-12-11 · **Status:** decided (the cloud server plan: replaced by 0020)

Polly's own clipping and the "Polly, clip that" voice trigger move up to **milestone 3**, straight after the soundboard basics. They come before the cloud server, the web panel and the recordings import. Milestone 1 is counted as done; its one loose end, recording in Python, becomes the first step of milestone 3.

**Why:** "clip that" works today only through the borrowed test clip bot (Gameyplum), which runs in Docker on the owner's Mac and shares Polly's bot account. The owner wants to stop using Docker as soon as possible. The voice trigger doesn't depend on the server or the web panel, so nothing forces it to wait. Running Whisper directly on the Mac, without Docker, was also measured as 3–4× faster (see `status.md`), so clips would appear sooner.

**What changes:**
- Once milestone 3 is done, `polly-sandbox/` (the test clip bot) and Docker are no longer needed.
- Until then, the test clip bot and Polly share one bot account, so only one of them can be in a voice channel at a time.

**Rules out:** nothing. It only changes the order. The cloud server, web panel and recordings import stay as planned, one milestone later.
