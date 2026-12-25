# 0021: Only people in the call can clip it, and only managers can post the soundboard
**Date:** 2026-12-24 · **Status:** decided · **Adds to:** 0003 (the 60-second memory), 0011 and 0015 (the tidy soundboard)

- **To clip, you have to be in the voice channel Polly is in.** When Polly moves, it forgets what it heard before.
- **`/panel` needs Manage Server**, because Polly then removes everyone's messages from that channel. Deleting the soundboard's start message turns that off.
- **A soundboard holds 500 sounds**, and Polly stops saving when the computer has less than 2 GB free.
- **Polly's posts never notify anyone**, because names and captions contain other people's words.

**Why:** a review on 2026-12-24 found that anyone who could see the soundboard could record a call they weren't in, even one they couldn't join, and that anyone could make Polly empty any channel.

**What we accept:** clips are still posted in #clips, so people outside the call can hear them there. Anyone can still play, stop, rename, trim, send Polly away, or turn auto-joining and the spoken "clip that" on or off: these are friends, and all of it can be undone.
