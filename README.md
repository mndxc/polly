<img src="docs/images/polly.svg" alt="Polly, a teal parrot wearing headphones" width="120">

# Polly

[![Tests](https://github.com/mndxc/polly/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/mndxc/polly/actions/workflows/tests.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

**A Discord bot that clips the funny moments in your voice calls and turns them into a soundboard.**

Someone says something great. You say **"clip that"**, and the last 15 seconds become a button that anyone in the call can press to hear it again.

[![Audio from the voice channel goes into Polly's 60-second memory. Saying "clip that" or pressing the Clip that button makes a 15-second clip, which is saved and gets a button in #soundboard. Pressing a button plays it into the call.](docs/how-polly-works.svg)](docs/how-polly-works.md)

## What it does

- **Clips by voice or button.** Whisper listens for "clip that" on the computer running Polly, so no audio goes to an outside speech service.
- **Remembers only 60 seconds.** The call stays in memory and is forgotten, unless someone clips it.
- **Soundboard in a channel.** Every clip and uploaded sound gets a button, at about the same volume.
- **Trims in Discord.** Each clip's post shows who talked when, with menus to move its start and end.
- **Looks after itself.** Polly joins when people are in voice, leaves when they've gone, and comes back after a dropped connection.

![A clip's picture: one row for each of three people showing when they talked, with the kept part in orange and a ruler in seconds](docs/images/clip-picture.png)

*The picture on a clip's post, drawn by Polly from made-up voices.*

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

There's no public Polly to invite: you run your own copy, on a computer that stays on. [All the documentation](docs/README.md) is in `docs/`.

## Status

Polly is in regular use by the group of friends it was built for, running on a Mac. The soundboard and clipping are built. Next is a small cloud server, then a web page with bigger buttons: see the [roadmap](docs/roadmap.md) and [changelog](CHANGELOG.md).

## License

[MIT](LICENSE)
