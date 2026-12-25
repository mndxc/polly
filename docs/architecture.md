# Architecture

Polly is one Python program. It connects to Discord with [discord.py](https://github.com/Rapptz/discord.py), keeps its data in a SQLite database and WAV files, and runs speech recognition on the same computer. For the picture, see [How Polly works](how-polly-works.md).

## Which file does what

| File | Job |
|---|---|
| `polly/__main__.py` | Starts Polly: settings, logs, data folder |
| `polly/bot.py` | Polly itself: starting, stopping, and joining the parts below into one Discord bot |
| `polly/base.py` | What those parts share: Polly's memory while running, and posting news |
| `polly/presence.py` | Being in the right voice channel, and listening |
| `polly/soundboard.py` | The channel of buttons: posting it, updating it, keeping it tidy |
| `polly/clipping.py` | Making clips, from the button or from "clip that" |
| `polly/trimming.py` | A clip's post, and its trim controls |
| `polly/sounds.py` | Playing, adding, renaming and deleting sounds |
| `polly/commands.py` | The slash commands. Each hands over to a part above |
| `polly/panel.py` | The buttons, menus and forms, and the soundboard's text |
| `polly/captions.py` | The text on a clip's post |
| `polly/naming.py` | A new clip's name, from the last thing said in it |
| `polly/clip_files.py` | A clip's sound, MP3 and picture, without anything to do with Discord |
| `polly/channels.py`, `polly/replies.py` | Small helpers: finding text channels, and answering one person |
| `polly/player.py` | Joins voice and plays sounds |
| `polly/recorder.py` | The 60-second memory: receives, decrypts and mixes each person's audio |
| `polly/trigger.py` | Runs Whisper and looks for "clip that" |
| `polly/audio.py` | Decodes, trims and evens out the volume of sounds |
| `polly/picture.py` | Draws a clip's picture of who talked when |
| `polly/library.py` | The database and sound files, kept separately for each server |
| `polly/activity.py` | The log of who did what |
| `polly/voice.py` | Loads the Opus audio library |
| `tools/live.py` | Keeps Polly always on, on a Mac |
| `tools/usage.py` | Sums up the activity log: how people use Polly |
| `tools/record_test.py` | The early test that proved Python can record encrypted calls |
| `tests/` | Automated tests, which don't need Discord |

Each part is a class, and they build on each other in one direction only: `base` → `presence`, `soundboard`, `trimming` → `clipping`, `sounds` → `bot`. A part may use what's to its left, never what's to its right.

## The two main paths

**Making a clip.** `recorder` keeps each person's compressed audio. When someone pauses, or every 4 seconds if they keep talking, `trigger` checks their speech. On "clip that", or a press of the button, `clipping` takes the last 15 seconds, `clip_files` turns it into one evened-out sound using `recorder` and `audio`, and `library` keeps track of it. `naming` turns the last thing said into its name. Then `clipping` posts it and `soundboard` adds its button.

**Playing a sound.** A button press reaches `sounds`, which finds the file through `library` and hands it to `player`. Polly acknowledges the press while the sound starts, so neither waits for the other.

## Things that are easy to break

- **Voice encryption.** Discord requires end-to-end encryption (DAVE). The receive add-on doesn't decrypt it, so `recorder` does. That depends on exact library versions, explained in `requirements.txt`.
- **The add-on's threads.** `recorder` works around three problems in them; `tests/test_listening.py` and `tests/test_abuse.py` check. The keepalive used a whole processor core on macOS, so it never runs. A reader that was ending also stopped the one that replaced it. The speaking timer often never ended.
- **Uploads are hostile until proven otherwise.** `audio.decode` only opens the file types it lists, and checks the length before converting. FFmpeg also reads playlists, which can point at any file on the computer.
- **A sound's number is never used twice**, because buttons in old messages still carry it. `library` keeps the last one.
- **Late packets.** `recorder` sorts packets itself, because the add-on's own reordering threw late ones away.
- **Repeated words are real.** Whisper treats repetition as a mistake and retries, which made it fall behind. `trigger` allows one attempt only.
- **One bot, one program.** Two programs sharing a bot token would both answer every button.
- **Changing what's stored.** There's no database migration system. Back up `data/` before trying a change to it.

## Data on disk

Everything is in `data/`, or wherever `POLLY_DATA_DIR` points: `polly.db`, `sounds/<server>/`, and the logs. Git ignores it. [Privacy](../PRIVACY.md) lists what's inside.
