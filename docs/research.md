# Research (2026-12-11)

## Discord voice encryption (DAVE): the main technical risk
- Since **March 1, 2026**, Discord only allows end-to-end encrypted (DAVE) voice connections. A bot without DAVE support can't connect to voice at all, so it can neither play nor record. [Discord voice docs](https://docs.discord.com/developers/topics/voice-connections)
- Receiving (recording) encrypted voice is the least stable part of every library:
  - **discord.js (JavaScript):** reports in early 2026 of bots receiving silence ([discord.js #11419](https://github.com/discordjs/discord.js/issues/11419)). Gameyplum303/Discord-Clip-Bot (Nov 2026) says `@discordjs/voice` now decrypts received audio.
  - **Python:** Gameyplum says py-cord's receive can't decrypt. Meezuki/discord-voice-clipper uses discord.py + `discord-ext-voice-recv`. [voice-recv-dave](https://github.com/omarthailand2231/voice-recv-dave) is a third-party add-on for DAVE receive.
  - **Rust (songbird):** DAVE added in v0.6.0 (Apr 2026). Receive bugs are still open: [#310 stalls](https://github.com/serenity-rs/songbird/issues/310), [#323 stutter](https://github.com/serenity-rs/songbird/pull/323).
- **Conclusion:** prove recording works in our server before building anything else (roadmap milestone 1).
- **Update (2026-12-11, tested in Polly Lab):** Python receive works with discord.py 2.7.1 + **davey 0.1.7** + the official `discord-ext-voice-recv` 0.5.2a179. The add-on doesn't decrypt DAVE itself, so Polly does it with discord.py's own DAVE session, and strips RTP padding first (see the [status archive](archive/status-2026-12.md)). **davey 0.2.0 must not be used with discord.py 2.7.1** ([discord.py #10557](https://github.com/Rapptz/discord.py/issues/10557); fix pending in [PR #10548](https://github.com/Rapptz/discord.py/pull/10548)).

## Existing bots
| Project | What it does | Status / notes |
|---|---|---|
| [dominikks/discord-soundboard-bot](https://github.com/dominikks/discord-soundboard-bot) ("Floomer", floomer.app) | Web-panel soundboard plus "record last 60 seconds". Closest to Polly | **Broken for voice:** latest release v0.5.1 (Jan 2026) uses songbird 0.5, which has no DAVE. The upgrade [PR #183](https://github.com/dominikks/discord-soundboard-bot/pull/183) fails to build. Only automatic dependency updates now. Rust + Angular, MIT. Good design reference |
| [Gameyplum303/Discord-Clip-Bot](https://github.com/Gameyplum303/Discord-Clip-Bot) | Trigger words, then a 30-second clip, using local Whisper | Updated Nov 2026, says DAVE receive works. Node + Python worker, Docker, GPL-3.0. **Best candidate for the milestone-1 test** |
| [Meezuki/discord-voice-clipper](https://github.com/Meezuki/discord-voice-clipper) | Wake word, then 30 seconds plus a transcript | discord.py, **no license** (read only, can't copy) |
| [Proxtx/clipper](https://github.com/Proxtx/clipper) | Clips the last 30 seconds | Rust, no soundboard |
| [Darkside138/DiscordSoundboard](https://github.com/Darkside138/DiscordSoundboard) | Mature web-panel soundboard | 152 stars, Apache-2.0, no recording |
| [Discap](https://discap.bot/) | Hosted "Discap, clip that" plus recaps | Closed source |
| Craig | Records whole sessions, one track per person | Hosted, no clipping/soundboard. **Our group already uses it**, and the collaborator processes its recordings into clips (decision 0008). So DAVE recording works in practice |

Discord itself has long-standing feature requests for voice clipping and hasn't built it.
