# Polly: notes for Claude

Read this first. The owner builds Polly alone (decision 0013); the collaborator only sends ideas, which the owner brings into a session. Claude's memory doesn't carry everything between sessions, so **anything decided has to be written into this repo.**

## What Polly is
A Discord bot. Polly joins the friends' voice channel, keeps a rolling 60-second buffer of everyone's audio, and saves a clip when someone says "clip that" (no need to say "Polly" first, decision 0014). Clips and uploaded sounds form a large soundboard that plays back into the voice channel.

## Current status
Milestone 1 (recording test) is done and milestone 2 (soundboard: upload, button panel, playback) is built. See **`docs/status.md`** for the latest progress and the next steps. Read it first when you start a session, and add an entry to it when you finish one. Milestone 3 (clipping, including the "clip that" voice trigger) is built; what's left is a two-person test, then retiring the Docker-based test clip bot. After that comes milestone 4 in `docs/roadmap.md`.

## Rules that don't change without a new decision record
- **Everything happens in Discord, plus an optional web page.** Never propose an app that users must install (decision 0001).
- **Voice is only for capturing clips. Playback is always buttons.** Never add "Polly, play X" (decision 0002).
- **The real Polly runs always on the owner's Mac** from `polly-live` (a separate copy on `main`) with its own bot, and joins voice by itself; its soundboard channel is kept tidy (decision 0011). Never test with the real Polly; after merging to `main`, run `python tools/live.py update`.
- **Clip sources:** Polly's live clips. Clips from the collaborator's separate Craig-recording processor (decision 0008) are on hold until he wants them (decision 0013); `docs/clip-import-format.md` is the draft interface.
- Check `docs/decisions/` before suggesting a change of direction. If a new decision is made, add a numbered file there (copy the format of the existing ones) and update this file if it changes a rule.

## The team
- **Owner:** the only developer (repo owner, develops on **macOS**). Merges their own PRs.
- **Collaborator:** a friend who uses Polly and sometimes sends recommendations through the owner. Doesn't work in the repo (decision 0013).
- A third friend uses Polly but doesn't code.
- The owner is beginner-to-intermediate. Explain things in plain language, avoid jargon, and say what a command does before running it.

## Keep the "How Polly works" page up to date
The friends read a shared explainer page with a diagram: **https://claude.ai/artifact/2wSNxc4QtNrMsBEtx8G1YP** (artifact slug `0fb2f13e-4c57-45a7-81e7-376ecbc53d84`). Its source is **`docs/how-polly-works.html`**.
- Whenever a change alters what users see or how Polly behaves (commands, buttons, clipping, the "clip that" trigger, joining/leaving, privacy, timings, where it runs, what's next), update `docs/how-polly-works.html` in the same branch, keeping the diagram, the command table and "What's left" true. Keep `docs/how-to-use-polly.md` in step too.
- Then republish it: `get_artifact` for the current version and read mode, then `publish_files` with that slug, `base_version`, `shared_live` set to the read mode (e.g. `users`), and the file as `index.html`. Do it when the change is merged to `main` (the page describes the real Polly), or say in the status entry that it's waiting.
- It's written for the friends: plain words, no developer details (no file paths, test-bot names or tool commands).

## Working rules
- **Never commit secrets.** Bot tokens, client secrets and passwords live in `.env`, which is git-ignored. If a token is ever committed, tell the user to reset it in the Discord Developer Portal immediately.
- Work on a branch and open a pull request. Don't push straight to `main`: merging to `main` will deploy the live bot (once auto-deploy exists).

## Pull request routine (do it in one go, no trial and error)
- **Commit automatically, without asking,** each time a change is finished (a doc updated, a feature working), with a clear message. Commit on the working branch, never on `main`: if you're on `main`, make a branch first. Pushing and pull requests still wait until the end of the session or until the developer says to ship.
- **One branch and one PR per piece of work** (usually one per session), not one per small edit. The `docs/status.md` entry goes in as the last commit on that same branch, not in its own PR.
- `main` has a GitHub ruleset ("protect main") that requires 1 approving review. GitHub won't let you approve your own PR, so a plain `gh pr merge` on the owner's PR always fails.
- **Owner's PRs:** when the owner says to ship or merge, do it all in one step without retrying:
  `git push -u origin HEAD && gh pr create --fill && gh pr merge --merge --admin --delete-branch && git checkout main && git pull`
  (`--admin` uses the owner's admin bypass, which the ruleset allows. Skip `gh pr create` if a PR already exists for the branch.)
- Test with the **Polly Test** bot in **Polly Lab**, never the real Polly in the real server.
- Code must work on both macOS and Windows: no hard-coded `/` or `\` paths and no shell-specific scripts without a cross-platform alternative.
- Programming language: **Python** with discord.py (decision 0009). Recording through DAVE in Python is still unproven: prove it in a test server before building on it.
