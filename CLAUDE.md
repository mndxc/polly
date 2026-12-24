# Polly: notes for Claude

Read this first. The owner builds Polly alone (decision 0013); the collaborator only sends ideas, which the owner brings into a session. Claude's memory doesn't carry everything between sessions, so **anything decided has to be written into this repo.**

## What Polly is
A Discord bot. Polly joins the friends' voice channel, keeps a rolling 60-second buffer of everyone's audio, and saves a clip when someone says "clip that" (no need to say "Polly" first, decision 0014). Clips and uploaded sounds form a large soundboard that plays back into the voice channel.

## Current status
Milestones 1 (recording test) and 2 (soundboard) are done. See **`docs/status.md`** for the latest progress and the next steps (older entries are in `docs/archive/`). Read it first when you start a session, and add an entry to it when you finish one. Milestone 3 (clipping, including the "clip that" voice trigger) is built; what's left is a two-person test. The borrowed Docker test clip bot is retired and deleted (2026-12-12). Milestone 4 (a rented server) is dropped (decision 0020); the rest of `docs/roadmap.md` is ideas for later.

## Rules that don't change without a new decision record
- **Everything happens in Discord, plus an optional web page.** Never propose an app that users must install (decision 0001).
- **Voice is only for capturing clips. Playback is always buttons.** Never add "Polly, play X" (decision 0002).
- **The real Polly runs always on the owner's Mac** from `polly-live` (a separate copy on `main`) with its own bot, and joins voice by itself; its soundboard channel is kept tidy (decision 0011). It's in the friends' server and in **Polly Lab**, and is the only bot: there is no test bot any more (decision 0018). After merging to `main`, run `python tools/live.py update`.
- **Never plan or suggest renting a server for Polly**, or any other running cost. It stays on the owner's Mac. The docs may say that others could adapt it (decision 0020).
- **Clip sources:** Polly's live clips. Clips from the collaborator's separate Craig-recording processor (decision 0008) are on hold until he wants them (decision 0013); `docs/clip-import-format.md` is the draft interface.
- Check `docs/decisions/` before suggesting a change of direction. If a new decision is made, add a numbered file there (copy the format of the existing ones) and update this file if it changes a rule.

## The team
- **Owner:** the only developer (repo owner, develops on **macOS**). Merges their own PRs.
- **Collaborator:** a friend who uses Polly and sometimes sends recommendations through the owner. Doesn't work in the repo (decision 0013).
- A third friend uses Polly but doesn't code.
- The owner is beginner-to-intermediate. Explain things in plain language, avoid jargon, and say what a command does before running it.

## Keep the "How Polly works" page up to date
The friends read **`docs/how-polly-works.md`** on GitHub: a plain explanation plus a diagram, **`docs/how-polly-works.svg`** (a picture file with fixed colours and a white background, so it reads in GitHub's light and dark modes).
- The README and the how-to-use page show the soundboard in **`docs/images/soundboard.png`**, a drawing with made-up sounds. When the start message or its buttons change, edit `soundboard.html` next to it and take a new picture (the command is at the top of that file).
- Whenever a change alters what users see or how Polly behaves (commands, buttons, clipping, the "clip that" trigger, joining/leaving, privacy, timings, where it runs, what's next), update both files in the same branch, keeping the diagram, the command table and "What's left" true. Keep `docs/how-to-use-polly.md` in step too.
- It's written for the friends: plain words, no developer details (no file paths, test-bot names or tool commands).

## Working rules
- **Never commit secrets.** Bot tokens, client secrets and passwords live in `.env`, which is git-ignored. If a token is ever committed, tell the user to reset it in the Discord Developer Portal immediately.
- Work on a branch and open a pull request. Don't push straight to `main`: `main` is what the live bot runs.

## Pull request routine (do it in one go, no trial and error)
- **Commit automatically, without asking,** each time a change is finished (a doc updated, a feature working), with a clear message. Commit on the working branch, never on `main`: if you're on `main`, make a branch first. Pushing and pull requests still wait until the end of the session or until the developer says to ship.
- **One branch and one PR per piece of work** (usually one per session), not one per small edit. The `docs/status.md` entry goes in as the last commit on that same branch, not in its own PR.
- `main` has a GitHub ruleset ("protect main") that requires 1 approving review and passing tests on all three systems. GitHub won't let you approve your own PR, so a plain `gh pr merge` on the owner's PR always fails.
- **Owner's PRs:** when the owner says to ship or merge, do it all in one step without retrying:
  `git push -u origin HEAD && gh pr create --fill && sleep 20 && gh pr checks --watch --fail-fast && gh pr merge --merge --admin --delete-branch && git checkout main && git pull`
  (`--admin` uses the owner's admin bypass, which the ruleset allows. It would also skip the tests, so **never merge until `gh pr checks` has passed**; the `sleep` gives GitHub time to start them. Skip `gh pr create` if a PR already exists for the branch.)
- Test unshipped code on the **real Polly**: `python tools/live.py try` (run in the background) stops the shipped Polly, runs the working copy with the live copy's token and data, and starts the shipped Polly again when stopped (decision 0018). Keep tries short: the friends are using it.
- **Public repo:** no real names or Discord IDs of the friends in docs, code or tests; say "a friend", and use made-up names in examples.
- Keep the standard pages true when something they describe changes: `README.md` (for visitors), `PRIVACY.md`, `docs/running-polly.md`, `docs/architecture.md`, and `CHANGELOG.md` for anything users notice.
- Before committing code, run the tests, `ruff check .` and `mypy` (all from `.venv/bin`). `docs/architecture.md` says which file does what; the parts of the bot build on each other in one direction only.
- Code must work on both macOS and Windows: no hard-coded `/` or `\` paths and no shell-specific scripts without a cross-platform alternative.
- Programming language: **Python** with discord.py (decision 0009). Recording through DAVE works in Python, but only with the exact versions in `requirements.txt`.
