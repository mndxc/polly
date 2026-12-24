# 0011: The real Polly runs always on the owner's Mac, joins voice by itself, and keeps its soundboard channel tidy
**Date:** 2026-12-11 · **Status:** decided ("for now" and the cloud server plan: replaced by 0020)

**Always on, on the owner's Mac (for now).** The real Polly runs all the time on the owner's Mac, from a separate copy of the code (`polly-live`, next to the repo) that stays on `main`. macOS starts it at login, restarts it if it crashes, and keeps the Mac awake while it runs. `tools/live.py` sets it up and controls it. Working on a branch never changes the live bot.

**A separate bot for the real Polly.** The real Polly is its own Discord application ("Polly"), invited to the friends' server. **Polly Test** stays for testing in Polly Lab (retired by decision 0018). Two programs must never share one bot token: both would answer every button.

**Auto-join (milestone 3c).** Polly joins voice by itself when people are in a voice channel (the busiest one, never the AFK channel), when someone joins and when it starts up. It leaves when everyone has gone. `/autojoin off` turns this off per server. While in voice it keeps the last 60 seconds in memory (decision 0003) and posts a notice in the voice channel's chat each time it joins; `/privacy` leaves a person out of clips. The friends should know that Polly is now always listening while they're in voice.

**Tidy soundboard channel.** The soundboard goes in a channel of its own (for example `#soundboard`). Polly removes anything posted below the soundboard after a minute, so the buttons are always at the bottom when you switch back to Discord. Older messages are never touched, and `/panel keep_clean:False` turns tidying off. Polly posts nothing else there: clip and new-sound announcements go to the voice channel's chat, and command replies are private. Needs the **Manage Messages** permission in that channel.

**Why:** the owner wants Polly always running without typing anything at login, and the soundboard buttons always easy to find instead of buried in chat. The Mac is free and the best place for speech recognition later (Whisper runs 3–4× faster there than in Docker, see `status.md`).

**What it leaves open:** Polly is offline whenever the Mac is asleep with the lid closed, off, or logged out. Milestone 4 (a cloud server with auto-deploy) is still the plan if that becomes a problem.

**Rules out:** nothing. It moves part of milestone 4 earlier.
