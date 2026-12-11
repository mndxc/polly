# Status log

Newest first. Update this at the end of each work session so the other developer (and their Claude) can pick up where things stand.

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
