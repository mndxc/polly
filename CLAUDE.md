# Polly: notes for Claude

Read this first. Two people work on this project, each with their own Claude. These files are how the two Claudes stay in sync, because Claude's memory is not shared between machines. **Anything decided has to be written into this repo.**

## What Polly is
A Discord bot. Polly joins the friends' voice channel, keeps a rolling 60-second buffer of everyone's audio, and saves a clip on "Polly, clip that". Clips and uploaded sounds form a large soundboard that plays back into the voice channel.

## Current status
Milestone 1 (recording test) is done and milestone 2 (soundboard: upload, button panel, playback) is built. See **`docs/status.md`** for the latest progress and the next steps. Read it first when you start a session, and add an entry to it when you finish one. **Next is milestone 3 in `docs/roadmap.md`: clipping and "Polly, clip that"**, moved up by decision 0010 so the Docker-based test clip bot can be retired soon. Its first step is proving that Python can record voice through Discord's encryption (DAVE).

**If you are the collaborator's Claude and this is your first session:** help him (1) get added as a collaborator if he isn't already, (2) create his own test bot and private test server, and (3) review `docs/clip-import-format.md` against his Craig-processing project.

## Rules that don't change without a new decision record
- **Everything happens in Discord, plus an optional web page.** Never propose an app that users must install (decision 0001).
- **Voice is only for capturing clips. Playback is always buttons.** Never add "Polly, play X" (decision 0002).
- **The real Polly runs always on the owner's Mac** from `polly-live` (a separate copy on `main`) with its own bot, and joins voice by itself; its soundboard channel is kept tidy (decision 0011). Never test with the real Polly; after merging to `main`, run `python tools/live.py update`.
- **Two clip sources:** Polly's live clips, and clips uploaded automatically by the collaborator's separate Craig-recording processor (decision 0008). That project lives in its own repo. The interface between them is `docs/clip-import-format.md`: don't change it without both developers agreeing.
- Check `docs/decisions/` before suggesting a change of direction. If a new decision is made, add a numbered file there (copy the format of the existing ones) and update this file if it changes a rule.

## The team
- **Owner** (repo owner, develops on **macOS**, the more experienced coder): reviews and approves the collaborator's pull requests, and may merge their own.
- **Collaborator** (develops on **Windows**, newer to coding).
- A third friend uses Polly but doesn't code.
- Both developers are beginners-to-intermediate. Explain things in plain language, avoid jargon, and say what a command does before running it.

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
- **Collaborator's PRs:** never use `--admin`. Push, open the PR, and tell him the owner needs to approve it. After approval: `gh pr merge --merge --delete-branch`.
- Each developer tests with **their own test bot in their own private test server**, never the real Polly in the real server.
- Code must work on both macOS and Windows: no hard-coded `/` or `\` paths and no shell-specific scripts without a cross-platform alternative.
- Programming language: **Python** with discord.py (decision 0009). Recording through DAVE in Python is still unproven: prove it in a test server before building on it.
