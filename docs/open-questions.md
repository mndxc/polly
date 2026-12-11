# Open questions

- **Programming language:** JavaScript (discord.js) or Python (discord.py + voice-recv add-on)? Decided by milestone 1. See `research.md`.
- **Trimming clips:** trim by hand in the panel, or automatically cut silence and keep the rest uncut?
- **Soundboard tabs:** All / Favorites / Our clips / Imported (as in the mockup), per-person tabs, or tabs we create ourselves (per game, inside jokes)?
- **Tile size:** how big and how many per screen? Depends on who has a second monitor vs. uses a phone.
- **Discord overlay:** can bot buttons be clicked in Discord's in-game overlay? A 5-minute test once a bot exists.
- **Discord's built-in soundboard:** Polly could load favorite clips into Discord's own soundboard slots (8 free, up to 48 boosted). Needs confirming.
- **Hosting provider** and server size (speech recognition may need ~$10–20/month instead of $5).
- **Collaborator's GitHub username**, needed to add them to the repo.
- **Clip import format:** the collaborator needs to review `clip-import-format.md` against what his Craig processor actually produces.
- **Craig auto-record:** Polly can't start Craig, because bots can't run another bot's slash commands. Craig has its own `/autorecord` command that starts recording when someone joins a chosen channel, but it seems to be for Patreon supporters only. The collaborator should check craig.chat for which tier it needs, what it costs, and whether it fits how his Craig processor picks up recordings.
