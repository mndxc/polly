# Status log

Newest first. Update this at the end of each work session so the other developer (and their Claude) can pick up where things stand.

## 2026-12-11: First recording test, solo (owner)
**Done**
- Ran milestone 1 steps 1–3 alone in Polly Lab. The bot heard "clip that" every time and posted MP3s to `#clips`.

**Notes**
- **It feels slow:** the clip appears about 13–16 seconds after saying "clip that". Most of that is by design: the test bot keeps recording 10 seconds *after* the trigger before posting (`/clipconfig length` changes it). The rest is waiting for silence (~1 s), speech-to-text on the Mac's CPU in Docker (~1–3 s) and making and uploading the MP3 (~1–2 s).
- Because nothing showed up for so long, the owner said "clip that" again, not knowing it had already been heard. No duplicate clip was made: the bot ignores the trigger for 15 seconds after a hit.
- **Auto-trim silence added to the test bot** (in `polly-sandbox`, not this repo): new clips have the silent start and end cut off, keeping 0.25 s of padding and any pauses in the middle; a clip is never cut below 1 s. Detailed posts show "(trimmed)" and the real length. `CLIP_TRIM_SILENCE=off` in the test bot's `.env` turns it off. This is a first try at the open question on trimming in `open-questions.md`.
- **Want (not a requirement):** Polly could confirm right away when it hears the trigger, for example by posting "🎙️ Got it, saving…" straight away or playing a short sound in the call, and then post the clip when it's ready.

**Next**
- Listen to the MP3s and note whether the audio is clean, or choppy, silent or robotic.
- Optional: try `/clipconfig length before:10 after:0` to see how fast it posts without the 10-second wait after the trigger.
- Step 4: repeat the test with a second person in the call.

## 2026-12-11: Milestone 0 mostly done, milestone 1 ready to test (owner)
**Done**
- Planning: decisions 0001–0008, roadmap, research, clip import format draft, soundboard mockup.
- GitHub repo created (public), with a branch rule on `main`: pull requests need one approval, and the owner can bypass.
- Owner's test setup: a private **Polly Lab** test server (with a `#clips` channel) and a **Polly Test** bot application, invited to Polly Lab.
- Milestone 1 test rig: Gameyplum303/Discord-Clip-Bot is cloned **outside this repo** (on the owner's machine, in a sibling `polly-sandbox/` folder) and running in Docker. It logged in and registered its slash commands. The token lives only in that folder's `.env`.

**Next: run the recording test (milestone 1)**
1. In Polly Lab: `/clipconfig trigger add clip that`, `/clipconfig channel #clips`, `/clipconfig posts detailed`.
2. Join voice (unmuted), `/clip join`, then `/clip test` to see what it hears.
3. Say "clip that" and check that an MP3 appears in `#clips`. Listen: is the audio clean, or choppy, silent or robotic?
4. Repeat with a second person in the call. Discord's encryption (DAVE) bugs tend to show with multiple speakers.
5. Record the result here and settle the language question in `open-questions.md`.

**Open items**
- Add the collaborator to the repo. Until then he can read and clone the public repo but not push.
- Collaborator: review `docs/clip-import-format.md` against his Craig processor.
- Collaborator: create his own test bot and test server (see `CLAUDE.md` working rules).
- Turn off "Public Bot" on test bots (Developer Portal → Bot) so only the owner can add them to servers.
