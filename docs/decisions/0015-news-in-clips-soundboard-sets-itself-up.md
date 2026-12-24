# 0015: Polly's news goes to #clips, and the soundboard sets itself up in #soundboard
**Date:** 2026-12-12 · **Status:** decided · **Changes:** the "announcements go to the voice channel's chat" part of 0011

**Polly's news goes to the `#clips` text channel.** New clips (said or pressed), new uploads and the "Polly is listening" notice are posted in the server's text channel called `clips`. Case, emoji and dashes in the name don't matter (`#🎬-clips` counts). If a server has no such channel, or Polly can't post and attach files there, it falls back to the voice channel's own chat as before. Command replies stay private. (Since 2026-12-24 there's only one listening notice at a time, and it's removed when Polly leaves: they piled up between the clips.)

**The soundboard sets itself up.** When Polly starts, or is invited to a server, and that server has no soundboard yet, Polly posts one in the text channel called `soundboard` (kept tidy, as in 0011). It holds a button for every sound: clips and uploads alike. A server that already has a soundboard somewhere (posted with `/panel`) is left alone. `/panel` still works in any channel.

**Why:** the owner didn't like clip updates appearing as messages inside the voice channel. One place to find every clip with its MP3 is easier to scroll back through, and the soundboard should just be there without anyone having to know about `/panel`.

**Note:** Polly needs **Manage Messages** in `#soundboard` to keep it tidy; it logs a warning if it doesn't have it.
