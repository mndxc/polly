<img src="docs/images/polly.svg" alt="Polly, a teal parrot wearing headphones" width="120">

# Polly

[![Tests](https://github.com/mndxc/polly/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/mndxc/polly/actions/workflows/tests.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

**A Discord bot that clips the funny moments in your voice calls and turns them into a soundboard.**

Someone says something great. You say **"clip that"**, and the last 15 seconds become a button that anyone in the call can press to hear it again.

[![Audio from the voice channel goes into Polly's 60-second memory. Saying "clip that" or pressing the Clip that button makes a 15-second clip, which is saved and gets a button in #soundboard. Pressing a button plays it into the call.](docs/how-polly-works.svg)](docs/how-polly-works.md)

## The soundboard

It's an ordinary Discord text channel where each sound is a button. Polly keeps it up to date: a new clip gets its button within moments, and renaming or deleting a sound changes it right away. There's nothing to install.

![The soundboard channel in Discord: Polly's message explains how it works, with buttons to clip, add, stop and edit, and below it are 14 sound buttons with names like "Who invited the goat?"](docs/images/soundboard.png)

*A drawing of the channel with made-up sounds.*

## What it does

- **Clips by voice or button.** Whisper listens for "clip that" on the computer running Polly, so no audio goes to an outside speech service.
- **Remembers only 60 seconds.** The call stays in memory and is forgotten, unless someone clips it.
- **Soundboard in a channel.** Every clip and uploaded sound gets a button, at about the same volume.
- **Trims in Discord.** Each clip's post shows who talked when, with menus to move its start and end.
- **Looks after itself.** Polly joins when people are in voice, leaves when they've gone, and comes back after a dropped connection.

![A clip's picture: one row for each of three people showing when they talked, with the kept part in orange and a ruler in seconds](docs/images/clip-picture.png)

*The picture on a clip's post, drawn by Polly from made-up voices.*

## How it's built

Polly is written in Python with discord.py, SQLite and Whisper. The harder parts:

- **Recording encrypted calls.** Discord encrypts voice end to end, and the library Polly uses to receive audio can't decrypt it. Polly decrypts every packet itself, puts late ones back in order, and lines everyone up in time.
- **Remembering a minute cheaply.** Audio stays compressed, about 300 KB per person, and is only decoded when someone makes a clip.
- **Hearing "clip that" without false alarms.** Whisper checks each person's speech when they pause. It's told to expect the phrase, which can make it hear "clip that" in a cough, so short sounds are checked again without that hint.
- **Cutting the phrase out.** "Clip that" is removed from the clip by muting only the person who said it, so everyone else's laughter stays.
- **Testing without Discord.** The tests run the real bot, database and audio code against a stand-in for Discord, on macOS, Windows and Linux.

[Architecture](docs/architecture.md) goes further, and the [decision records](docs/decisions/README.md) say why things are the way they are.

## Privacy

Polly listens to everyone in the call, so tell people before you add it. Anyone can type `/privacy` to stay out of clips. [Privacy](PRIVACY.md) lists everything Polly hears, keeps and shares.

## Get started

| I want to… | Read |
|---|---|
| Use Polly in a server that has it | [How to use Polly](docs/how-to-use-polly.md) |
| Understand what it does | [How Polly works](docs/how-polly-works.md), including every command |
| Run my own | [Running Polly](docs/running-polly.md) |
| Report a problem or suggest something | [Issues](https://github.com/mndxc/polly/issues), or [Security](SECURITY.md) for anything sensitive |
| Work on the code | [Contributing](CONTRIBUTING.md) and [Architecture](docs/architecture.md) |

There's no public Polly to invite: you run your own copy, on a computer that stays on. Here's [what it needs, and what to expect if you play games on that computer](docs/running-polly.md#what-it-needs). [All the documentation](docs/README.md) is in `docs/`.

## Status

Polly is in regular use by the group of friends it was built for, running on a Mac. The soundboard and clipping are built. It's meant to run on a computer you already have, and there's no plan to move it to a rented server. The [roadmap](docs/roadmap.md) has ideas for later, and the [changelog](CHANGELOG.md) has what's new.

## License

[MIT](LICENSE)
