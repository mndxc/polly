# Polly

A Discord bot for three friends' gaming sessions. Polly sits in your voice channel, keeps the last 60 seconds of conversation in memory, and saves a clip when someone says **"clip that"** (no need to say "Polly" first). Clips and imported sounds become a big soundboard you play back into the call with buttons.

[![How Polly works: audio from the voice channel goes into Polly's 60-second memory; saying "clip that" or pressing the Clip that button makes a 30-second clip, which is saved and gets a button in #soundboard; pressing a button plays it into the call.](docs/how-polly-works.svg)](docs/how-polly-works.md)

**New here? Read [How Polly works](docs/how-polly-works.md)** for the plain explanation behind this picture, or [How to use Polly](docs/how-to-use-polly.md) for step-by-step instructions.

**Status:** milestone 3, clipping: the soundboard works, and **🎬 Clip that** saves the last 15 seconds of the call as a new sound, with a picture of who talked when and menus on its post to trim it. Saying "clip that" in voice does the same, and Polly joins voice by itself. See [docs/roadmap.md](docs/roadmap.md).

## Working on Polly
There is only one bot, the real Polly (decision 0018). A branch is tried on it directly.

1. Install **Python 3.12**. macOS also needs the opus audio library: `brew install opus` (Windows doesn't).
2. In this folder, make a virtual environment and install the packages:
   - macOS: `python3.12 -m venv .venv` then `.venv/bin/python -m pip install -r requirements-dev.txt`
   - Windows: `py -3.12 -m venv .venv` then `.venv\Scripts\python -m pip install -r requirements-dev.txt`
3. Run the tests: `.venv/bin/python -m pytest` (Windows: `.venv\Scripts\python -m pytest`).
4. Try your branch in Discord: `python tools/live.py try`. It stops the always-on Polly, runs this folder as Polly (same bot, same sounds) until you press Ctrl+C, then starts the always-on Polly again.

Slash commands can take a minute to show up in Discord the first time.

## Polly is always on
The real Polly runs all the time on the owner's Mac (decision 0011). It starts when the Mac logs in, restarts itself if it crashes, keeps the Mac awake, and **joins your voice channel by itself** when you do. Nobody needs to type anything. It's offline only when the Mac is off, asleep with the lid closed, or logged out.

It runs from a separate copy of the code, `polly-live` (next to this folder), that stays on `main`, with the bot's token in its `.env` and the sounds in its `data/`. Control it with `tools/live.py` (macOS):

| Command | What it does |
|---|---|
| `python tools/live.py setup` | Make the `polly-live` copy (once). Then put the real Polly bot's token in `polly-live/.env` |
| `python tools/live.py start` | Start it, and from now on at every login |
| `python tools/live.py update` | Get the latest `main` and restart: do this after merging a pull request |
| `python tools/live.py status` | Is it running, which version, and the last lines of its log |
| `python tools/live.py log` / `restart` / `stop` | More of the log, restart, or stop it (and don't start at login) |
| `python tools/live.py try` | Try this working copy (a branch) as Polly until Ctrl+C, then go back to the shipped version |

## Using Polly
**New to Polly? Read [How to use Polly](docs/how-to-use-polly.md).** It's written for people who don't code.

Make a text channel called `#soundboard`: Polly posts the soundboard there by itself when it starts (or type `/panel` in any channel). Make a `#clips` channel too: Polly posts new clips, new sounds and its "I'm listening" notice there (without one, they go to the voice channel's chat). Polly keeps `#soundboard` tidy: anything posted below the soundboard disappears after a minute, so the buttons are always right there. Give Polly the **Manage Messages** permission in that channel so it can remove other people's messages. `/panel keep_clean:False` turns tidying off for a channel people also chat in. That message has three steps and the buttons for everything else, so day-to-day use needs no typing:
- **🎬 Clip that** saves the last 15 seconds of the voice call as a new sound (*clip 1*, *clip 2*…), with quiet bits at the start and end cut off. Polly posts it in #clips with a preview you can listen to and buttons that move its start and end.
- **Sound buttons** play the sound in your voice channel. They're in A to Z order, 25 per message.
- **➕ Add a sound** opens a form: pick a file, type a name, submit.
- **⏹️ Stop** cuts off the sound that's playing.
- **❓ How to use** shows the short guide, only to the person who pressed it.

| Command | What it does |
|---|---|
| `/help` | The short guide, only shown to you |
| `/panel` | Post the soundboard in this channel. It replaces an older one in the same channel, and updates by itself |
| `/upload file [name]` | Add a sound (mp3, wav, ogg, flac, m4a…, up to 60 s), same as the **➕ Add a sound** button. Polly evens out its volume |
| `/play name` | Play a sound by name |
| `/join` | Bring Polly into your voice channel (it normally joins by itself) |
| `/autojoin on/off` | Whether Polly joins voice by itself when people are there (on by default) |
| `/clip [seconds]` | Same as **🎬 Clip that**, with a different length (5 to 60 s) |
| `/trim name [cut_start] [cut_end]` | Cut seconds off a sound's start or end. Always measured on the whole, untrimmed sound, so you can retry; `0` and `0` undoes it |
| `/privacy` | Leave your voice out of clips (or include it again). What Polly already heard from you is forgotten |
| `/sounds` | List the sounds |
| `/rename name new_name` | Rename a sound |
| `/delete name` | Delete a sound (whoever added it, or someone who can manage the server) |
| `/stop`, `/leave` | Stop the sound, or make Polly leave voice. It also leaves when everyone else has gone |

**Docker isn't needed for Polly.** It was only used for a borrowed test clip bot, which is now retired and deleted.

Sounds and the sound list are kept in the `data/` folder, which is never committed.

**Listening:** Polly joins voice by itself (`/autojoin` turns that off). While it's in a voice channel it keeps the last 60 seconds of everyone's audio in memory only (decision 0003), and posts a notice in `#clips` when it starts. Nothing is written to disk unless someone clips. When Polly leaves, it forgets what it heard.

**Activity log:** every action someone takes with Polly (uploads, plays and whether they came from a button or `/play`, renames, deletes, and anything Polly refused and why) is written as one line to the console and to `data/activity.log`. It's never committed, because it names the people using Polly.

- **Latest progress and next steps: [docs/status.md](docs/status.md)**
- Decisions so far: [docs/decisions/](docs/decisions/)
- Research on existing bots and Discord's voice encryption: [docs/research.md](docs/research.md)
- Still undecided: [docs/open-questions.md](docs/open-questions.md)
- Soundboard mockup: [docs/mockup/](docs/mockup/)
