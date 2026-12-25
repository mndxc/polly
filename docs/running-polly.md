# Running Polly

There's no public Polly to invite. To have it in your server, you run your own copy with your own Discord bot. Read [Privacy](../PRIVACY.md) first, and tell the people in your server.

The computer has to stay on: Polly is offline when it is. macOS on Apple silicon is what Polly runs on every day. The tests also pass on Windows and Linux, but it hasn't been run there for real use.

Polly is made for a computer you already have. A rented Linux server is a possible way to adapt it, but nobody has tried it, there's no guide for it, and it isn't planned ([decision 0020](decisions/0020-no-rented-server.md)). It would need enough processor power for speech recognition, and the call's audio would pass through that server.

## What it needs

| | |
|---|---|
| **Computer** | A Mac with Apple silicon, or a Windows or Linux PC. It has to stay on |
| **Memory** | About 1 GB free on a Mac, or 0.5 GB elsewhere |
| **Disk** | About 2 GB, plus your clips: up to 11 MB per minute of sound, twice that if trimmed. Polly stops saving at 500 sounds per server, or when less than 2 GB is free |
| **Software** | Python 3.12, and on macOS and Linux the Opus audio library |

### Will it slow down a game on the same computer?

When nobody's in the call, no: Polly does almost nothing. During a call, the work is turning speech into text to listen for "clip that". It comes in short bursts, each time someone pauses, so more people talking means more work.

| During a call | Processor | Memory | Graphics chip |
|---|---|---|---|
| **Mac with Apple silicon** | About 15% of one core | About 1 GB | Busy about a fifth of the time |
| **Windows or Linux PC** | About three quarters of one core, in bursts that use several cores for a third of a second | About 0.4 GB | Not used |
| **Any, with "clip that" turned off** | About 1% of one core | About 0.1 GB | Not used |

*Measured on an M1 Pro Mac with a simulated call: three people, each talking half the time. The PC row is that same Mac using only its processor, so a real PC will differ.*

**Nobody has measured a game running next to Polly yet.** Our estimates:

- **A PC with 8 or more cores and 16 GB of memory:** probably no difference you'd notice in most games.
- **A PC with 4 cores, or a game that already uses the whole processor:** possible short stutters while people talk.
- **A Mac:** the game and Polly share the graphics chip, so expect a somewhat lower frame rate in demanding games while people talk.

If it does get in the way, set `POLLY_VOICE_TRIGGER=off` in `.env`. The **Clip that** button still works, but clips lose their captions and get numbers for names. Or run Polly on another computer. If you try it alongside a game, please [tell us how it went](https://github.com/mndxc/polly/issues).

## 1. Make a bot

1. In the [Discord Developer Portal](https://discord.com/developers/applications), press **New Application** and name it. For its profile picture, you can upload [this one](images/polly.png) on the **Bot** page.
2. Under **Installation**, set **Install Link** to **None** and save. Under **Bot**, turn **Public Bot** off, so only you can add it to servers.
3. Under **Bot**, press **Reset Token** and copy the token. Treat it like a password.

Polly needs none of the privileged intents.

## 2. Invite it

Under **OAuth2 → URL Generator**, tick `bot` and `applications.commands`, then these permissions:

| Permission | What for |
|---|---|
| View Channels, Send Messages, Embed Links, Attach Files, Read Message History | The soundboard and the clip posts |
| Manage Messages | Keeping `#soundboard` tidy |
| Connect, Speak | Listening and playing in voice |

Open the link it makes and pick your server. You need **Manage Server** there. Make text channels called `#soundboard` and `#clips`: Polly uses them by itself.

## 3. Install and start

Install Polly as in [Contributing](../CONTRIBUTING.md#set-up). `requirements.txt` is enough if you won't run the tests. Copy `.env.example` to `.env`, put the token after `DISCORD_BOT_TOKEN=`, and start it:

- macOS or Linux: `.venv/bin/python -m polly`
- Windows: `.venv\Scripts\python -m polly`

The first start downloads the speech recognition model (roughly 150–500 MB). Slash commands can take a minute to appear. The other settings are explained in `.env.example`.

## Always on, on a Mac

`tools/live.py` runs Polly in the background: it starts at login, restarts after a crash and keeps the Mac awake. It uses a second copy of the code, `polly-live`, next to this folder, so work in progress never affects the running bot ([decision 0011](decisions/0011-always-on-mac-auto-join-tidy-soundboard.md)). It's offline when the Mac is off, logged out, or asleep with the lid closed.

Run these from this folder, with `.venv/bin/python` in place of `python`:

| Command | What it does |
|---|---|
| `python tools/live.py setup` | Make the `polly-live` copy, once. Then put the token in `polly-live/.env` |
| `python tools/live.py start` | Start it, now and at every login |
| `python tools/live.py update` | Get the latest `main` and restart |
| `python tools/live.py status` | Is it running, which version, and the end of its log |
| `python tools/live.py log` | More of the log |
| `python tools/live.py restart` | Restart without updating |
| `python tools/live.py stop` | Stop it, and don't start it at login |
| `python tools/live.py try` | Run this folder as Polly until Ctrl+C, then go back to the installed version |

`try` uses the real bot, sounds and database, so keep it short.

## How it's being used

`data/activity.log` has a line for everything people do with Polly: who, what, how long it took and how many people were in the call. `python tools/usage.py` sums it up: who uses it, the most played sounds, what happens to clips, how long trimming takes, and what didn't work. Add `--days 7` for the last week. It only reads the log on this computer.

## Backups

Everything Polly saves is in `data/` (`polly-live/data/` with the always-on setup). Stop Polly, copy that folder, and start it again.
