# Status log

Newest first. Update this at the end of each work session so the other developer (and their Claude) can pick up where things stand.

## 2026-12-24: Sounds start sooner after a button press (owner)
**Done**
- **No waiting for Discord first.** Polly used to wait for Discord to confirm it had seen the button press before starting the sound. Now both happen at once, which saves one round trip per press. If acknowledging fails, the sound still plays and the log says so.
- **Quiet at the start is skipped when playing** (all but 30 ms). Clips keep 0.25 s of padding, so they started late: on the friends' server this saves 0.14 to 0.34 s on 6 of 16 sounds. The saved files, trims and MP3s don't change.
- Tests in `tests/test_fast_play.py`. Not tried live yet, and the delay of a real press hasn't been timed.
- Polly is now also in the friends' server, with *upload clip 1* copied there from Polly Lab (2026-12-23).

**Next**
- Ship, then `python tools/live.py update`, and listen for the start of words being cut off.
- The two-person "clip that" test, then milestone 3 is done.

## 2026-12-12: Polly rejoins voice by itself after a dropped connection (owner)
**What happened:** at 23:27 Polly's voice connection closed (code 1006, a network blip). While discord.py was reconnecting, Polly's own "I've joined" update made it start a second join; the two fought, both failed, and Polly stayed out of #General for 20 minutes with people still in it. The bot itself stayed online; only voice was lost. Nothing brought it back because Polly only rejoins when someone joins or leaves a channel.

**Done**
- Polly's own voice updates no longer start a join.
- **Every 30 s Polly checks each server:** if it's out of voice where people are, it joins again; if a reconnect worked, it starts listening again; a reconnect still stuck after 90 s is dropped and joined afresh. After `/leave` it stays out until someone joins or leaves a channel (or it's brought back by a button or `/join`).
- Tests for the check (`tests/test_keep_in_voice.py`). Friends' pages mention it.
- Tried live: it started, joined #General and a friend's "clip that" made *clip 2*. A real drop wasn't reproduced, so the rejoin itself is proven only by the tests so far.

**Next**
- Ship, then `python tools/live.py update`. Look for "joining again" or "Listening again" in the log after the next drop.
- The two-person "clip that" test, then milestone 3 is done.

## 2026-12-12: One bot: Polly Test retired, clean soundboard (owner)
**Done**
- **Decision 0018: only the real Polly.** No Polly Test, no `#test-` channels, no `POLLY_TEST_BOT` setting. The working copy's `.env` (Polly Test's token) is deleted.
- **Trying a branch:** `python tools/live.py try` stops the shipped Polly, runs the working copy as Polly with the live copy's token and sounds, and starts the shipped Polly again on Ctrl+C or when stopped. Tried once: it logged in, joined voice, left cleanly and the shipped Polly came back.
- **Clean start:** deleted every clip and sound on both soundboards (Polly Test's 29 clips and *Mac Bottle*; the real Polly's 28 clips and *You Freaking Idiot*), and moved *upload clip 1* from Polly Test to the real Polly. It's now the only sound; new clips start again at *clip 1*. Deleted all 110 bot posts in `#clips` and Polly Test's 5 in `#test-clips` and `#test-soundboard`. Polly Test's sounds and database are deleted too (the milestone 1 recordings in `data/record-test` stay).

**Next (owner, in Discord)**
- Delete `#test-soundboard` and `#test-clips`, kick Polly Test from Polly Lab, and if you like, delete the Polly Test application in the Developer Portal.
- The two-person "clip that" test, then milestone 3 is done.

## 2026-12-12: Delete clips; rename or delete any sound from the soundboard (owner)
**Done**
- **🗑️ Delete on each clip's post** in #clips. It asks first ("Yes, delete it" / "Keep it"); then the soundboard button goes and the post becomes "🗑️ *clip 3* was deleted by @someone" (no MP3, no buttons).
- **✏️ Edit sounds on the soundboard:** a private list of every sound (menus of 25, A to Z, up to 125), and picking one gives 🔊 Play in voice, ✏️ Rename, 🗑️ Delete and ↩️ Back to the list. Uploads can now be renamed and deleted without slash commands. Renaming there also puts the new name in the clip's post text.
- Deleting keeps `/delete`'s rule: whoever added it (for a clip, whoever clipped it) or someone with Manage Server. `/delete` now also tidies the clip's post. All the new buttons keep working after a restart.
- Tested live with Polly Test (owner + 2 friends): Edit sounds opened by three people, deletes worked, one refused for someone without permission. The owner says it works. Renames from Edit sounds didn't show in the log.
- Clips posted before this have no Delete button until a trim control redraws them; use Edit sounds for those.

**Next**
- The two-person "clip that" test, then milestone 3 is done.

## 2026-12-12: Polly Test gets its own channels (owner)
**Done**
- **Dead buttons from the other bot.** A Discord button only works while the bot that posted it is running. Polly Test posted in `#soundboard` and `#clips` too, so its buttons gave errors once it was off, and the two bots tidied each other's soundboards away. Now, with `POLLY_TEST_BOT=on` in the working copy's `.env` (already set), Polly Test posts only in **`#test-soundboard`** and **`#test-clips`**. The real Polly is unchanged.
- Cleaned up Polly Test's leftovers: deleted its 6 old soundboard messages (in `#general` and `#soundboard`), forgot them and their tidy setting in its database, and removed the buttons from its 40 posts in `#clips` (the posts and MP3s stay).

**Next**
- Owner: make **#test-soundboard** and **#test-clips** in Polly Lab; give Polly Test permission to post in both and Manage Messages in `#test-soundboard`. Its soundboard appears there the next time it starts.
- The two-person "clip that" test, then milestone 3 is done.

## 2026-12-12: Rename button on clip posts (owner)
**Done**
- **✏️ Rename** on each clip's post in #clips (bottom row, next to Undo trim and Play in voice). It opens a form with the current name filled in; Submit renames the soundboard button and updates the post's text, picture title and MP3 name. Taken or empty names are refused privately. Uploads still use `/rename` (they have no post with buttons).
- Clips posted before this have no Rename button until one of their trim controls is pressed (that redraws the controls).
- Tested live with Polly Test (owner): renaming works.
- Note: the soundboard "didn't work" during testing only because the real Polly was stopped: its buttons answer only to the bot that posted them.

**Next**
- The two-person "clip that" test, then milestone 3 is done.

## 2026-12-12: 15-second clips and trim buttons on clip posts (owner)
**Done**
- **Clips are 15 s by default** (was 30): "clip that", 🎬 and `/clip`. The owner's rule: if it isn't clipped within ~10 s, it wasn't important. `/clip seconds:60` still makes longer ones.
- **Trim buttons on each clip's post in #clips** (the roadmap's Discord stopgap): a Start row (◀ 1 s, ◀ ¼ s, ¼ s ▶, 1 s ▶, 3 s ▶), an End row (◀ 3 s … 1 s ▶), **↩️ Undo trim** and **🔊 Play in voice**. Each press re-cuts from the whole clip, saves it, and replaces the post's MP3 with a "✂️ Trimmed to…" line, so people listen on the post. No unsaved preview step: Undo always brings the whole clip back. The cuts are remembered per sound (new `trims` table), and quick presses take turns, so each builds on the last. `/trim` stays, for uploads.
- Tested live with Polly Test (owner): a 3.9 s clip nudged down to 1.6 s in 7 presses (~0.2 s each), played in voice, then undone back to 3.9 s. A press past the clip's beginning was refused with a message.
- Note: clips posted before this change have no buttons; use `/trim` for those.

**Next**
- Ship, then `python tools/live.py update` so the real Polly gets the buttons.
- The two-person "clip that" test, then milestone 3 is done.

## 2026-12-12: No more false or double "clip that" clips; one bot online (owner)
**Done**
- **Two bots were in Polly Lab.** The real Polly was still in Polly Lab, so every "clip that" made a clip from each bot. Decision 0017: from now on only the real Polly is online, in Polly Lab, running `main`; Polly Test is started only to try unshipped code, with the real Polly stopped meanwhile.
- **False "clip that" from short sounds.** Whisper's "Polly, clip that!" hint made it hear "clip that!" (and a lone "!") in 0.7 s sounds like a breath or "hmm", making extra clips 10–13 s after a real one. Now a sound under 2 s heard as "clip that" is checked again without the hint and only clips if it's still there. Longer speech isn't rechecked: without the hint Whisper missed a real "every real clip that…".
- **Lone "!" left out of captions.**
- **One phrase heard twice made two clips.** Long speech is checked in overlapping pieces, so a phrase near a piece's edge was found twice, 4.7 s apart by the clock. The 3-second "said it again" rule now counts from when the phrase was said.
- Tested live with Polly Test: reading 7 "clip that"s aloud (one of them "clip that, clip that!") made exactly 7 clips; two short false alarms were ignored.

**Next**
- Owner: invite the real Polly back into Polly Lab (it was kicked during testing): Developer Portal → the Polly app → OAuth2 → URL Generator.
- The two-person "clip that" test, then milestone 3 is done.

## 2026-12-12: Clip news in #clips, soundboard sets itself up (owner)
**Done**
- **Polly's news goes to `#clips`** (decision 0015): new clips (said or pressed), uploads and the "listening" notice. Falls back to the voice channel's chat if the server has no `#clips` Polly can post in.
- **Soundboard sets itself up:** a server with no soundboard gets one in `#soundboard` when Polly starts or joins the server. Found that the real Polly had never had a soundboard posted (nobody had run `/panel` for it), which is why `#soundboard` was empty though it had 4 clips.
- Tested with Polly Test on a copy of its data: it posted the soundboard in Polly Lab's `#soundboard` by itself (start message + a button for each of its 7 clips and uploads) and can post in `#clips`. Its test messages were deleted afterwards. Not tested: a real clip landing in `#clips` (needs voice, and the real Polly was in Polly Lab).

**Next**
- Ship, then `python tools/live.py update`: the real Polly should post its soundboard in `#soundboard` on restart. Check its next clip lands in `#clips`.
- Give the real Polly (and Polly Test) **Manage Messages** in `#soundboard`, so it stays tidy.

## 2026-12-12: Updates no longer leave the real Polly off (owner)
**Done**
- `tools/live.py update` now restarts Polly in place (`launchctl kickstart -k`) when its launch settings haven't changed, so it never drops off macOS's list. When they have changed, it waits for the old Polly to finish stopping (it gets up to 20 s to leave voice) before starting it again, and retries the start up to 5 times. That wait was the cause of the "error 5" that left Polly off.
- Tested on the real Polly: `update` (restart in place) and `start` (full stop and start) both brought it back within seconds.

**Next**
- The two-person "clip that" test and watching for false clips, then milestone 3 is done.

## 2026-12-12: Planning decisions and a "How Polly works" page (owner)
**Done**
- Decisions 0012 (stay a Discord bot, use Discord's own soundboard alongside Polly's), 0013 (owner builds alone, collaborator advises) and 0014 (just "clip that", no "Polly" needed).
- **`docs/how-polly-works.md`**: a plain explanation for the friends, with a diagram (`docs/how-polly-works.svg`) of how audio becomes a clip and a soundboard button. The diagram is also at the top of the README. `CLAUDE.md` now says to keep both up to date whenever Polly's behaviour changes. (A Claude artifact version was made first, then deleted in favour of this.)

- **Docker test clip bot retired.** Docker wasn't running any more; `polly-sandbox/` (the borrowed clip bot and the early Python recording test, 551 MB) and Docker's stored data (2.8 GB) were deleted. Its lessons were already written down here and built into Polly. The Docker app itself is still installed; uninstall it if nothing else needs it.
- Found while shipping: `tools/live.py update` stopped the real Polly, then `launchctl bootstrap` failed ("error 5"), leaving it off. `tools/live.py start` brought it back. Probably restarting before macOS finished unloading the old one (a guess).

**Next**
- Fix the restart step of `tools/live.py update` so an update can't leave the real Polly off.
- The two-person "clip that" test and watching for false clips, then milestone 3 is done.

## 2026-12-11: "Polly, clip that" works; clean stops (owner)
**Done**
- **Milestone 3 (d) voice trigger:** saying **"Polly, clip that"** (or just "clip that") in voice saves the last 30 s, ending 0.25 s after "that", and posts it in the voice channel's chat like the 🎬 button. `polly/trigger.py`.
  - Each person's speech is checked on its own: when they pause (0.5 s), or every 4 s if they keep talking (each check repeats the last 1.5 s so a phrase cut in half is still heard).
  - Whisper runs on this computer (decision 0004): **mlx-whisper small.en on the graphics chip** on Apple silicon Macs, **faster-whisper base.en on the processor** everywhere else (Windows too). `POLLY_WHISPER_MODEL` picks another model. A check takes ~0.3–0.5 s.
  - Lessons from the test clip bot kept: one attempt at temperature 0 (repeats like "yo yo yo" are real), an output cap, "flip that" counts, per-person cooldown (10 s), two people at once make one clip.
  - A hint phrase ("Polly, clip that!") makes Whisper write "clip that" where it otherwise wrote "Click that" or "flip that". Checked that it doesn't make Whisper imagine the phrase in noise or silence.
  - What people say is never logged or kept: only "Heard clip that from <id>".
  - `/voiceclip on|off` per server; `POLLY_VOICE_TRIGGER=off` turns it off entirely.
- Tested live in Polly Lab (owner, solo): 3 spoken clips. Said after a pause: posted 1.2 s later. Said mid-sentence with 8 s checks: 2.6–3.2 s later, hence the change to 4 s checks.
- **Polly leaves voice before stopping** (stop signal or Ctrl+C). Before, `tools/live.py stop` left a leftover "Polly" showing in the voice channel for minutes: the launch agent ran Polly under `caffeinate`, so the stop signal never reached Polly. Now Polly runs directly and keeps the Mac awake itself (`POLLY_KEEP_AWAKE`). `live.py update` rewrites the launch agent.
- **Slash commands are only registered when they change.** Re-registering on every start made Discord hold Polly back ~40 s after a few restarts.

**Notes**
- DAVE failures again only in the first 0.2–1.7 s after Polly started listening (102 packets). Fits the guess that it's the handshake after joining.
- The first check after starting can take ~1 s; after that ~0.4 s.

- Follow-up: no model download progress bar, so `tools/live.py status` no longer reports a false crash.
- **Stopping point.** Everything is merged to `main` and the real Polly runs it. The owner is pausing building to take a turn at planning, and may restart the project depending on new research. Check `docs/decisions/` and the newest entry here before building anything else.

**Next**
- Two-person test of "clip that", including both saying it at once and someone saying it mid-sentence.
- Watch for false clips (something that sounds like "clip that"). If it happens, require "Polly" before it (decision 0014 made it optional).
- Milestone 3 is then done: retire the Docker test clip bot (`polly-sandbox`).

## 2026-12-11: Clipping, auto-join, tidy soundboard, real Polly always on (owner)
**Done**
- **Milestone 3 (b) clipping:** `polly/recorder.py` keeps each person's compressed audio packets for 60 s and decodes only when someone clips. Packets are sorted first, so late ones are no longer lost (the add-on's reorder buffer threw them away), and each burst of speech is pinned to real time so people stay in sync. It strips RTP padding and decrypts DAVE itself.
- **🎬 Clip that** button and `/clip [seconds]`: the last 30 s become *clip 1*, *clip 2*…, silence trimmed off both ends, leveled, posted with an MP3 preview in the voice channel's chat. `/trim` always cuts from the untrimmed original (`0 0` undoes it). `/privacy` leaves a person out of clips.
- **Milestone 3 (c) auto-join:** Polly joins the busiest voice channel (never AFK) when someone joins, and at startup; leaves when it's empty. `/autojoin off` turns it off.
- **Tidy soundboard channel** (`/panel keep_clean`, on by default): anything posted below the soundboard disappears after a minute. Polly's own announcements go to the voice channel's chat; command replies are private. Start message says Polly is always on.
- **Real Polly bot created** ("Polly", private: Public Bot off, install link None) and added to **Polly Lab for now**. Its token is only in `polly-live/.env`.
- **Always on (decision 0011):** `tools/live.py` runs the real Polly from `polly-live` (a separate copy on `main`) as a macOS launch agent: starts at login, restarts after a crash, keeps the Mac awake, rotating log in `polly-live/data/polly.log`.
- Tested in Polly Lab with Polly Test: joining, clipping (17.3 s clip made in under a second, clean apart from 3 × 20 ms gaps at the very start), auto-join at startup.

**Fixed along the way**
- Polly joined voice deafened, so it could never hear. Now it joins undeafened as a listening client.
- On a listening connection, `stop()` stops listening too: ⏹️ Stop would have ended clipping. Uses `stop_playing()` now.
- Joining voice could look frozen for ~2.5 min (discord.py retries 5 × 30 s, and Polly answered only after joining). Polly now answers first, gives up after 20 s, clears a stuck voice session and retries once.
- Sounds are read into memory to play, so they can be trimmed or deleted while playing (Windows can't replace an open file).

**Notes**
- First clip: 52 of ~800 packets failed DAVE decryption. They all seem to be in the first seconds after joining (before the DAVE handshake finishes). The log now says when failures happen: check after the next clips.
- Polly Test and the real Polly are both in Polly Lab: don't run both at once with auto-join on, or both join voice.

**Next**
- Owner: make `#soundboard` in the server where the real Polly is, run `/panel` there, and give Polly Manage Messages there.
- Two-person clipping test (DAVE keys are per person).
- Check whether DAVE failures only happen right after joining; if so, wait for the handshake before keeping packets.
- Milestone 3 (d): the "Polly, clip that" voice trigger with Whisper running directly on the Mac.
- When the friends' server is ready: invite the real Polly there (`tools/live.py` doesn't change). Tell the friends Polly now listens while they're in voice.

## 2026-12-11: Python records voice through DAVE; easier soundboard; plan reordered (owner)
**Done**
- **Recording in Python works** (milestone 3, step a). `tools/record_test.py` joins whoever is in voice, records 60 s, saves one WAV per person plus a mix, and prints a report. Solo test (owner, AirPods): 0 decryption failures, 0 decoding errors, sounds much better than the first try.
- Two problems in the `discord-ext-voice-recv` add-on, both worked around in the test, and Polly's real recorder needs the same fixes:
  1. **It doesn't decrypt DAVE at all.** discord.py already holds the DAVE session (`vc._connection.dave_session`), so we call `davey`'s `decrypt(user_id, MediaType.audio, data)` ourselves after the add-on's transport decryption. Opus silence frames (`f8 ff fe`) are never DAVE-encrypted, so skip them.
  2. **It ignores RTP padding**, and Discord does use it (~10% of packets). The filler stays on the end, DAVE can't find its `fa fa` marker and says "UnencryptedWhenPassthroughDisabled". Strip it first: the last byte says how many bytes to remove. Without this, recordings sound choppy, and feeding those packets to the decoder crashes it ("corrupted stream"), which stops recording.
- Still a few tiny gaps (~0.2% of packets, 5 in 42 s of speech): the add-on's reordering buffer throws away packets that arrive slightly out of order. Polly's recorder should wait a little longer for late packets.
- If a run crashes, Discord can keep the bot "in" voice and not answer the next join (the bot shows in the channel, but the voice server reply never comes). The test now clears that first and retries once.
- **Soundboard made simpler** for people who don't code: `/panel` posts a start message with three steps and **➕ Add a sound** (a pop-up form with a file box), **⏹️ Stop** and **❓ How to use** buttons. Sounds are A to Z. `/help` added. Plain guide: `docs/how-to-use-polly.md`. Tested in Polly Lab: panel, Add a sound form, playback, Stop and How to use all work. After the commands change, the Discord app may say "this command is outdated": Cmd+R (Ctrl+R on Windows) reloads it.
- **Decision 0010:** clipping and "Polly, clip that" move up to milestone 3, so the Docker test clip bot can be retired sooner. Milestone 1 counts as done.

**Next**
- Ship this branch (it includes the soundboard work).
- Repeat the recording test with two or more people talking over each other (DAVE keys are per person).
- Then milestone 3 (b): the 60-second rolling buffer and a 🎬 Clip that button, using the fixes above.

## 2026-12-11: First recording test, solo (owner)
**Done**
- Ran milestone 1 steps 1–3 alone in Polly Lab. The bot heard "clip that" every time and posted MP3s to `#clips`.

**Notes**
- **It feels slow:** the clip appears about 13–16 seconds after saying "clip that". Most of that is by design: the test bot keeps recording 10 seconds *after* the trigger before posting (`/clipconfig length` changes it). The rest is waiting for silence (~1 s), speech-to-text on the Mac's CPU in Docker (~1–3 s) and making and uploading the MP3 (~1–2 s).
- Because nothing showed up for so long, the owner said "clip that" again, not knowing it had already been heard. No duplicate clip was made: the bot ignores the trigger for 15 seconds after a hit.
- **Auto-trim silence added to the test bot** (in `polly-sandbox`, not this repo): new clips have the silent start and end cut off, keeping 0.25 s of padding and any pauses in the middle; a clip is never cut below 1 s. Detailed posts show "(trimmed)" and the real length. `CLIP_TRIM_SILENCE=off` in the test bot's `.env` turns it off. This is a first try at the open question on trimming in `open-questions.md`.
- **Who-said-what captions added to the test bot:** each person's audio is already transcribed separately to listen for the trigger, so the bot now keeps those words for the last minute and shows them in detailed clip posts as `> **Name:** phrase` lines in time order, one per phrase, even when people talk at once. When a clip is made, any speech that hasn't been transcribed yet is sent to Whisper and the post waits up to 6 s for it. People who opted out never appear. Worth keeping for Polly: it would also make clips searchable by what was said.
- **Whisper speed (base.en, CPU in Docker on an M1 Pro):** median 1.1 s to transcribe a 3 s window. With one shared Whisper worker, a bigger model may fall behind once several people talk at once.
- **Want (not a requirement):** Polly could confirm right away when it hears the trigger, for example by posting "🎙️ Got it, saving…" straight away or playing a short sound in the call, and then post the clip when it's ready.

**Two-person test (owner + Shaboots Micheals), checked from the logs and clips by Claude**
- **Recording works with two people.** 0 Opus decode errors in ~19,000 packets across both speakers; no dropouts inside speech in any of the 10 MP3s; both voices are in the mixed clips. Both people's "clip that" triggered clips, including while both were talking. DAVE caused no problems.
- Minor: when both talk loudly at once, a few samples clip (hit the maximum level) in the mix. Not audible so far.
- **Problem: speech recognition fell behind.** Whisper sometimes got stuck repeating itself on Shaboots's short audio windows ("O O O O…", "shirt shirt shirt…", "Mhm. Mhm…"). Those windows took 6–17 s instead of ~1 s. The queue filled up (limit 8), 10 windows were dropped or timed out, and one clip took 29 s to appear. The owner's windows stayed at ~1 s. Likely cause: Whisper retrying at higher "temperature" when its output looks repetitive, which multiplies the time. Fix to try in the test bot: no retries and a cap on output length.
- **Listened by ear (owner): sound quality good overall.** So the recording part of milestone 1 passes: live voice capture works with two people.

- **Correction from the owner: the repetition was real speech.** "O O O O" was "yo yo yo yo yo", and "what up what up" was the owner. We're friends playing games and repeat things on purpose. Whisper's default settings treat repetition as its own mistake and retry, which caused the slowdown. **Rule for Polly: speech recognition must never treat repeated words as an error or filter them out of captions.**
- **Fixed in the test bot:** Whisper now makes one attempt per audio window (no retries) and has a generous output cap (~20 word-pieces per second of audio) as a safety net. A spoken test of "yo yo yo… what's up what's up… clip that" now transcribes in ~1.1 s with the repeats kept.

**Second two-person test (after the Whisper fix)**
- **Fixed:** no dropped or timed-out speech. Whisper took ~1.1 s median, 2.5 s at most (was up to 17 s). The clip appeared 4.5 s after "clip that" (was up to 29 s). Repeats like "ah ah ah…" and "yeah yeah yeah…" kept in transcripts.
- **Who-said-what captions worked:** 4 lines, both speakers, in time order.
- **Problem found and fixed:** with `after:0`, the last ~0.5 s of speech before "clip that" was cut off, because the clip ended where Whisper thought "clip" started, and Whisper's timings run a little early. Clips now always run until 0.25 s after the trigger phrase finishes, so "clip that" itself is heard at the end. For Polly's own clipping, use the *end* of the trigger phrase, not its start, and allow for timing error.

**Third two-person test: overlapping clips**
- The owner's clip worked, but Shaboots's "clip that" 7 s later and the owner's second one 10 s later were both ignored: the 15 s cooldown was shared by the whole server. **Changed in the test bot: each person now has their own cooldown.** Repeats from one person are still ignored; two people saying it within 1.5 s make one clip. For Polly: cooldowns should be per person.
- Whisper heard Shaboots's "clip that" as **"flip that"** twice. Quick workaround: `/clipconfig trigger add flip that`.

**Whisper speed: Docker vs. running directly on the Mac (M1 Pro), measured by Claude on 5 s pieces of real clips**

| Setup | base.en | small.en | medium.en | large-v3-turbo |
|---|---|---|---|---|
| In Docker, CPU (what the test bot uses) | ~1.1 s | ~5.1 s | – | – |
| On the Mac, CPU (faster-whisper) | ~0.3 s | ~1.2 s | – | – |
| On the Mac, graphics chip (mlx-whisper) | ~0.14 s | ~0.37 s | ~1.1 s | ~1.5 s |

- Docker alone makes Whisper about 3–4× slower on this Mac. Using the graphics chip, a much bigger model costs the same as base.en in Docker does now.
- Accuracy on these mixed clips was similar for all models; bigger ones mostly got punctuation and short words right. Not tested: whether they fix "clip" being heard as "flip".
- The graphics-chip option only works on a Mac, not on the collaborator's Windows PC or a typical cheap cloud server. One option for the always-on Mac: keep the bot in Docker but run only the Whisper helper directly on the Mac. To decide at milestone 3/4.

**Re-check (owner):** the end of the clip is no longer cut, and two people can make overlapping clips. Both pass.

**Language chosen: Python** (decision 0009). Note: the recording test used JavaScript for the voice part, so recording in Python through DAVE is still unproven.

**Next**
- Milestone 1 last step: a tiny Python bot (discord.py + voice-recv add-on) joins Polly Lab and saves clean audio of two people. If it can't, use the fallback in decision 0009.
- Tell the collaborator about decision 0009.

**Done:** "Public Bot" turned off on the owner's **Polly Test** bot. Discord first required Installation → Install Link to be set to **None** (a private bot can't have a default install link). To add the bot to a server now, use OAuth2 → URL Generator.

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
- Collaborator: turn off "Public Bot" on his test bot (Developer Portal → Installation → Install Link: None, save; then Bot → Public Bot off, save). Owner's is done.
