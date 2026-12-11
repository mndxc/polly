# 0003: Rolling 60-second buffer, not full-session recording
**Date:** 2026-12-11 · **Status:** decided

Polly keeps only the last ~60 seconds of audio in memory. Nothing is saved unless someone clips it.

**Why:** most private, cheapest storage, and fits the "clip that" model. Opt-in full-session recording could be added later.
