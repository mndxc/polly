# Architecture

Polly is one Python program. It connects to Discord with [discord.py](https://github.com/Rapptz/discord.py), keeps its data in a SQLite database and WAV files, and runs speech recognition on the same computer. For the picture, see [How Polly works](how-polly-works.md).

## Which file does what

| File | Job |
|---|---|
| `polly/__main__.py` | Starts Polly: settings, logs, data folder |
| `polly/bot.py` | The Discord side: slash commands, button presses, joining voice, making and posting clips |
| `polly/panel.py` | The buttons, menus and forms, and the soundboard's text |
| `polly/player.py` | Joins voice and plays sounds |
| `polly/recorder.py` | The 60-second memory: receives, decrypts and mixes each person's audio |
| `polly/trigger.py` | Runs Whisper and looks for "clip that" |
| `polly/audio.py` | Decodes, trims and evens out the volume of sounds |
| `polly/picture.py` | Draws a clip's picture of who talked when |
| `polly/library.py` | The database and sound files, kept separately for each server |
| `polly/activity.py` | The log of who did what |
| `polly/voice.py` | Loads the Opus audio library |
| `tools/live.py` | Keeps Polly always on, on a Mac |
| `tools/record_test.py` | The early test that proved Python can record encrypted calls |
| `tests/` | Automated tests, which don't need Discord |

## The two main paths

**Making a clip.** `recorder` keeps each person's compressed audio. When someone pauses, or every 4 seconds if they keep talking, `trigger` checks their speech. On "clip that", or a press of the button, `bot` takes the last 15 seconds, `recorder` and `audio` turn it into one evened-out sound, `library` saves it, and `bot` posts it and updates the soundboard.

**Playing a sound.** A button press reaches `bot`, which finds the file through `library` and hands it to `player`. Polly acknowledges the press while the sound starts, so neither waits for the other.

## Things that are easy to break

- **Voice encryption.** Discord requires end-to-end encryption (DAVE). The receive add-on doesn't decrypt it, so `recorder` does. That depends on exact library versions, explained in `requirements.txt`.
- **Late packets.** `recorder` sorts packets itself, because the add-on's own reordering threw late ones away.
- **Repeated words are real.** Whisper treats repetition as a mistake and retries, which made it fall behind. `trigger` allows one attempt only.
- **One bot, one program.** Two programs sharing a bot token would both answer every button.
- **Changing what's stored.** There's no database migration system. Back up `data/` before trying a change to it.

## Data on disk

Everything is in `data/`, or wherever `POLLY_DATA_DIR` points: `polly.db`, `sounds/<server>/`, and the logs. Git ignores it. [Privacy](../PRIVACY.md) lists what's inside.
