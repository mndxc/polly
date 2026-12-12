# 0014: The phrase is just "clip that"
**Date:** 2026-12-12 · **Status:** decided · **Replaces:** the wake-word part of 0007

**Saying "clip that" is enough.** Nobody has to say "Polly" first. "Polly, clip that" still works, because Polly looks for "clip that" anywhere in what someone says.

**What changes**
- Nothing in the code: `polly/trigger.py` already matched "clip that" with or without "Polly". The docs now say "clip that".
- Whisper's hint stays "Polly, clip that!", since that's the version we tested (it doesn't make Whisper imagine the phrase). It still helps Whisper write "clip that" and not "click that".

**Why:** it's quicker to say mid-game, and so far there have been no false clips.

**Revisit if:** Polly starts clipping by accident (someone says something that sounds like "clip that"). Then require "Polly" before it, as 0007 first planned. `/voiceclip off` turns the voice trigger off for a server in the meantime.
