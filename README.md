# Polly

A Discord bot for three friends' gaming sessions. Polly sits in your voice channel, keeps the last 60 seconds of conversation in memory, and saves a clip when someone says **"Polly, clip that."** Clips and imported sounds become a big soundboard you play back into the call with buttons.

**Status:** milestone 3, clipping: the soundboard works, and **🎬 Clip that** saves the last 30 seconds of the call as a new sound. The voice trigger ("Polly, clip that") and auto-join come next. See [docs/roadmap.md](docs/roadmap.md).

## Running Polly on your computer
Use your own **test bot** in your own test server, never the real Polly.

1. Install **Python 3.12**. macOS also needs the opus audio library: `brew install opus` (Windows doesn't).
2. In this folder, make a virtual environment and install the packages:
   - macOS: `python3.12 -m venv .venv` then `.venv/bin/python -m pip install -r requirements-dev.txt`
   - Windows: `py -3.12 -m venv .venv` then `.venv\Scripts\python -m pip install -r requirements-dev.txt`
3. Copy `.env.example` to `.env` and put your test bot's token in it.
4. Start Polly: `.venv/bin/python -m polly` (Windows: `.venv\Scripts\python -m polly`). Stop it with Ctrl+C.
5. Run the tests: `.venv/bin/python -m pytest` (Windows: `.venv\Scripts\python -m pytest`).

Slash commands can take a minute to show up in Discord the first time.

## Using Polly
**New to Polly? Read [How to use Polly](docs/how-to-use-polly.md).** It's written for people who don't code.

Type `/panel` once in a channel to post the soundboard, then pin the first message. That message has three steps and the buttons for everything else, so day-to-day use needs no typing:
- **🎬 Clip that** saves the last 30 seconds of the voice call as a new sound (*clip 1*, *clip 2*…), with quiet bits at the start and end cut off. Polly posts it with a preview you can listen to.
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
| `/join` | Bring Polly into your voice channel so it starts listening (playing a sound or pressing 🎬 Clip that also does) |
| `/clip [seconds]` | Same as **🎬 Clip that**, with a different length (5 to 60 s) |
| `/trim name [cut_start] [cut_end]` | Cut seconds off a sound's start or end. Always measured on the whole, untrimmed sound, so you can retry; `0` and `0` undoes it |
| `/privacy` | Leave your voice out of clips (or include it again). What Polly already heard from you is forgotten |
| `/sounds` | List the sounds |
| `/rename name new_name` | Rename a sound |
| `/delete name` | Delete a sound (whoever added it, or someone who can manage the server) |
| `/stop`, `/leave` | Stop the sound, or make Polly leave voice. It also leaves when everyone else has gone |

**Docker isn't needed for Polly.** It was only used for the borrowed test clip bot in `polly-sandbox/`.

Sounds and the sound list are kept in the `data/` folder, which is never committed.

**Listening:** while Polly is in a voice channel it keeps the last 60 seconds of everyone's audio in memory only (decision 0003), and posts a notice in the voice channel's chat when it starts. Nothing is written to disk unless someone clips. When Polly leaves, it forgets what it heard.

**Activity log:** every action someone takes with Polly (uploads, plays and whether they came from a button or `/play`, renames, deletes, and anything Polly refused and why) is written as one line to the console and to `data/activity.log`. It's never committed, because it names the people using Polly.

- **Latest progress and next steps: [docs/status.md](docs/status.md)**
- Decisions so far: [docs/decisions/](docs/decisions/)
- Research on existing bots and Discord's voice encryption: [docs/research.md](docs/research.md)
- Still undecided: [docs/open-questions.md](docs/open-questions.md)
- Soundboard mockup: [docs/mockup/](docs/mockup/)
