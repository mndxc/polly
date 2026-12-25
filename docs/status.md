# Status log

The maintainer's working notes, newest first: what was done, what's unproven, and what's next. For what changed for users, see the [changelog](../CHANGELOG.md).

Add an entry at the end of each work session. When this page gets long, move the oldest entries to `archive/`: [2026-12-11 and 12](archive/status-2026-12.md).

## 2026-12-24: A sound restarts at once when pressed again (owner)
**Done**
- **Pressing while a sound plays swaps the sound inside the running stream** (`WavSource.switch_to`). Before, discord.py ended the old stream with 0.1 s of silence, which landed in front of the new sound in all 24 restarts timed; now in none.
- **A 60-second sound starts in 11 ms instead of 38** (Polly's own part), because it stops looking for the start once it finds it.
- **Tests in `tests/test_fast_play.py`** run discord.py's real playback: two people spamming buttons, stopping, a missing file, and pressing just as a sound ends.

**Good to know**
- What's left is mostly the trip through Discord and the owner's Mac, so Polly can't match Discord's own soundboard. That one suits a few short favourites (Server Settings → Soundboard).

**Next**
- Not tried in Discord yet: spam a button and listen.

## 2026-12-24: Everything the adversarial review found, fixed (owner)
**Done**
- **A review that tried to break Polly** found six serious problems and a list of smaller ones. All are fixed; the changelog lists them, and decision 0021 has the new rules.
- **Found while fixing:** one of the add-on's threads often never ended if nobody had spoken, and someone leaving before Polly was listening caused an error in the voice connection (in the log once).
- **`tests/test_abuse.py`:** 29 of its 30 tests fail on the old code. They cover memory, threads and misuse, which the older tests didn't look at.

**Good to know**
- Discord registers the commands again at the next start, because `/panel` changed.
- Making a 60-second clip with 10 people takes about 400 MB for a few seconds. Left as it is.
- PyNaCl and Pillow each have a known problem in parts Polly doesn't use. discord.py doesn't allow the newer PyNaCl yet.

**Next**
- **Tried alone in Polly Lab, and worked:** the clip button, "clip that", rejoining and pressing a sound, trim, rename, delete, `/clip` refused from outside the call, both hostile uploads refused, and `/panel` cleanup ending when its message is deleted. Memory stayed near 890 MB.
- **Still to try, with others:** an old channel's audio being forgotten when Polly moves (one stays in A, another presses a sound from B), two people clipping at once, `/privacy`, `/panel` from someone who isn't a manager, and a long call.
- Four very short "clip that"s (0.6 to 0.7 s) were ignored by the second check. The owner doesn't remember whether they were real. Say it alone on purpose a few times to find out.

## 2026-12-24: One listening notice (owner)
**Done**
- **"Polly is listening" notices no longer fill #clips.** Each call, restart and reconnect left one behind, 30 so far. Now there's one while Polly listens, posted silently, and none when it doesn't. Old ones are removed too, among the latest 500 messages.
- **Deleting a clip removes its post** instead of turning it into "was deleted by". `activity.log` still says who did it. Messages already there stay.
- **Confirmed in a real call:** the processor fix (about 12% of one core, down from 100%), and "clip that" heard 4 times out of 4. All four ran on from other talking, so the quick-phrase check is still untried.

## 2026-12-24: Far less processor and memory use; system requirements (owner)
**Done**
- **Polly used a whole processor core during every call on the Mac**: 58 minutes of it in a 57-minute call. The voice add-on's keepalive thread failed and retried without pause. It never managed to send anything, so `recorder` now stops it.
- **Memory:** speech recognition on the graphics chip kept up to 3 GB for reuse. It's now limited to 128 MB, at the same speed (150 checks: 0.36 s each, the same amount of text).
- **`running-polly.md` lists what Polly needs** and what to expect next to a game. In a simulated three-person call: 15% of one core on the Mac, 76% with the processor alone.

**Next**
- Confirm it in a real call, and say a lone "clip that" a few times: the quick-phrase fix hasn't been tried by voice yet.
- The effect on games is an estimate. Get numbers from a Windows PC.

## 2026-12-24: No rented server; a picture of the soundboard (owner)
**Decided**
- **Polly stays on the owner's Mac.** The cloud server (milestone 4) is dropped, because the owner won't pay for one (decision 0020). The docs now only mention a server as something others could adapt.

**Done**
- **The README and the how-to-use page show the soundboard.** It's a drawing made from Polly's real text and buttons, with made-up sounds, so nobody's words are in it.
- **Tests for clipping, trimming, sounds and the soundboard.** They run the real bot against a stand-in for Discord (`tests/fake_discord.py`), including "clip that" from the microphone to the button. The tests now run 80% of the code, up from 56%. Of 16 bugs put in on purpose, 15 were caught; the other is covered by a second safeguard (one "clip that" still makes one clip). Still thinly tested: joining voice, the slash commands, and starting up.
- **The README says how Polly is built**, and private notes about people moved out of the public files into `CLAUDE.local.md`, which Git ignores.

## 2026-12-24: Ignored "clip that"s, and buttons that stay put (owner)
**Done**
- **A quick "clip that" was often thrown away.** Short ones are checked twice, the second time without Whisper's hint, and that had to be exactly "clip that". In a test with nine computer voices it threw away 19 of 35 real ones, mostly heard as "click that" or "clear that". Now "cl… that" or "gl… that" counts the second time (`nearly_trigger`).
- **Soundboard buttons stay in the order they were added**, new ones last. They used to be A to Z, so renaming a clip moved its button and new clips landed in the middle. Edit sounds is still A to Z.
- **Clip names** skip laughter ("Hahahaha!", "Laughs") and "It's".

**Next**
- Watch for false clips. Fifty short pieces of real calls made none in a test, but the sounds Polly ignored in real calls aren't kept, so they couldn't be retried. `polly.log` says "only nearly heard" when the looser check let one through.

## 2026-12-24: A profile picture (owner)
**Done**
- **Polly has a profile picture**, a teal parrot wearing headphones, picked from four drawings. It's set on the real bot. The files are `docs/images/polly.svg` (round, for the README) and `polly.png` (square, for Discord).

## 2026-12-24: /clip saves the whole minute (owner)
**Done**
- **`/clip` on its own saves the last 60 seconds**, everything Polly remembers; `/clip seconds:30` still asks for less. "Clip that", spoken or pressed, stays at 15.

**Next**
- Not yet tried in a call: check a 60-second clip's picture and trim menus.

## 2026-12-24: Fuller activity log; trim menus that follow each other (owner)
**Done**
- **The activity log** now ends each line with how long it took and how many people were in the call (`[0.4 s, 3 in call]`). It also notes opened rename forms, delete questions, "keep it", and sounds picked in Edit sounds.
- **`python tools/usage.py`** sums the log up. From the first day in the friends' server: 15 of 21 clips were trimmed, usually in 3 steps, down to about 2.5 seconds.
- **"Ends at" only lists times after the start, and "Starts at" only times before the end.** Before, a clip starting at 12.5 s still offered ends from 3 s. Posts made earlier get the new menus the next time they're trimmed.

**Decided**
- **Clips stay 15 seconds, untrimmed at first.** Of the 15 clips trimmed so far, 2 kept something from before the last 10 seconds. Starting clips at the last 10 was considered and dropped: the picture already shows where the talking is, so the first cut is quick anyway.

**Next**
- Not yet tried in Discord. Later, compare the number of trim steps with the numbers above.

## 2026-12-24: Clips named after what was said (owner)
**Done**
- **A new clip's button quotes the last thing said in it** instead of *clip 7* (decision 0019). The rules are in `polly/naming.py`, with tests in `tests/test_naming.py`. No new packages.
- Tried offline on the 20 saved sounds: 19 got a usable name, and one that is only a long "Ohhhh" would keep its number.
- Fixed along the way: MP3 file names leave out characters that files can't have, such as "?" on Windows.

**Next**
- **Not yet tried in a call.** Make a few clips and see whether the names help; adjust the skipped words if not.

## 2026-12-24: bot.py split by job; style and type checks (owner)
**Done**
- **`polly/bot.py` went from 1,351 lines to about 110.** Its parts are now `presence`, `soundboard`, `trimming`, `clipping`, `sounds` and `commands`, on a shared `base` (see `architecture.md`). All 86 functions and settings were moved word for word and compared with the original by a script; the slash commands are identical.
- **Ruff and mypy** run on every pull request as the `checks` job. Fixing what they found was a separate commit. They found untidy code and unclear types, but no bugs.
- In `polly.log`, lines that said `polly.bot` now name the part they come from, such as `polly.presence`.

- **Tried live for 20 seconds:** it logged into both servers, refreshed both soundboards and stopped cleanly. Making, trimming, drawing and transcribing a clip worked offline on a copy of a real one.

**Next**
- **Not yet tried in a call:** joining, buttons and "clip that" with the split code. Do that right after shipping.

## 2026-12-24: Pillow 13 (owner)
**Done**
- **Pillow 12.3.0 → 13.0.0**, which fixes 43 of the 44 security problems GitHub reports in it. The last one has no fix yet and is in `ImageMath`, which Polly doesn't use. The risk was low: most involve opening harmful files, and Polly only draws its own pictures.

## 2026-12-24: The repository set up for the public (owner)
**Done**
- **New pages:** license (MIT), privacy, security, contributing, changelog, architecture, running Polly, and an index of the docs. The README is now for visitors; its developer and setup parts moved to those pages.
- **Fixed contradictions:** the diagram's description said 30-second clips (they're 15), and `CLAUDE.md` said Polly lives only in Polly Lab.
- **Friends' names and the owner's Discord ID** replaced in the current files. Older versions still have them in the Git history.
- **GitHub:** issue forms, a pull request template and monthly update checks. Tests run once per pull request instead of twice, and `tests/test_docs.py` checks that links between pages work.
- **First release:** 0.1.0, tagged once this merged.
- **Shipping now waits for the tests to pass** (see the routine in `CLAUDE.md`).

**Next**
- A real screenshot of the soundboard for the README, without anyone's name in it.

## 2026-12-24: Sounds start sooner after a button press (owner)
**Done**
- **No waiting for Discord first.** Polly used to wait for Discord to confirm it had seen the button press before starting the sound. Now both happen at once, which saves one round trip per press. If acknowledging fails, the sound still plays and the log says so.
- **Quiet at the start is skipped when playing** (all but 30 ms). Clips keep 0.25 s of padding, so they started late: on the friends' server this saves 0.14 to 0.34 s on 6 of 16 sounds. The saved files, trims and MP3s don't change.
- Tests in `tests/test_fast_play.py`. Not tried live yet, and the delay of a real press hasn't been timed.
- Polly is now also in the friends' server, with *upload clip 1* copied there from Polly Lab (2026-12-23).

**Next**
- Ship, then `python tools/live.py update`, and listen for the start of words being cut off.
- The two-person "clip that" test, then milestone 3 is done.
