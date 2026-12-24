# Contributing

Polly is a small project built by one person for a group of friends. Bug reports and ideas are welcome as [issues](https://github.com/mndxc/polly/issues). Please open an issue before writing code, so you don't spend time on something that doesn't fit.

Two rules shape most answers: everything happens in Discord, with nothing for users to install ([0001](docs/decisions/0001-discord-bot-no-installed-apps.md)), and voice is only for clipping, while playback is always buttons ([0002](docs/decisions/0002-voice-for-clipping-buttons-for-playback.md)). The other choices are in the [decision records](docs/decisions/).

## Set up

You need **Python 3.12**. macOS and Linux also need the Opus audio library: `brew install opus` on macOS, `apt install libopus0` on Debian or Ubuntu.

macOS or Linux:

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m pytest
```

Windows:

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements-dev.txt
.venv\Scripts\python -m pytest
```

Two more checks run on every pull request. Run them the same way as the tests:

- `python -m ruff check .` finds mistakes and untidy code. Adding `--fix` repairs the simple ones.
- `python -m mypy` finds values used as the wrong type.

The tests don't need Discord or a bot token. To try a change in a real call, use your own bot: see [Running Polly](docs/running-polly.md). [Architecture](docs/architecture.md) shows which file does what.

## Make a change

1. Work on a branch: `feature/…`, `fix/…` or `docs/…`.
2. Add or update tests for anything that behaves differently.
3. If people will notice the change, update [How Polly works](docs/how-polly-works.md) and its diagram, [How to use Polly](docs/how-to-use-polly.md) and the [changelog](CHANGELOG.md).
4. If it affects what Polly hears, keeps or shares, update [Privacy](PRIVACY.md).
5. If it changes direction, add a numbered [decision record](docs/decisions/).
6. Open a pull request. The tests must pass on macOS, Windows and Linux, and so must both checks.

## Keep in mind

- **Never commit** tokens, recordings, clips, logs or real people's names and Discord IDs. Use made-up ones in examples and tests.
- Code has to work on macOS, Windows and Linux: use `pathlib`, not hard-coded `/` or `\`. The exception is `tools/live.py`, which is only for macOS.
- `davey` stays on 0.1.x for now. The reason is in `requirements.txt`.
- Write docs in plain words. The people reading them mostly don't code.
