# Roadmap

| # | Milestone | Why in this order |
|---|---|---|
| 0 | **Setup:** GitHub repo, CLAUDE.md, decision records, each developer creates a test bot and test server, collaborator added | Both Claudes start from the same rules |
| 1 | **Recording test:** a bot joins voice and saves clean audio of us talking. First try: run Gameyplum303/Discord-Clip-Bot as-is in a test server | Live recording through Discord's encryption (DAVE) is the biggest risk. Its result decides the programming language. Craig already records our sessions, so recording clips are a fallback if live recording is shaky |
| 2 | **Soundboard basics:** `/upload` sound files, `/play`, a button panel in a Discord channel, volume leveling | Quick, fun win that proves playback works |
| 3 | **Clipping:** 60-second rolling buffer, a "Clip" button, trim and name clips, clips become soundboard tiles. **Auto-join:** Polly joins the voice channel when the first person arrives and leaves when it's empty, so the buffer is always running (decide which channel(s) it watches; everyone should agree to always-on recording) | The core feature. Auto-join is useful right away because the owner's computer stays on all the time |
| 4 | **Server + auto-deploy:** Polly runs on a small cloud server and updates when `main` changes | Online for game night even when our PCs are off |
| 5 | **Web panel:** full-screen tiles, tabs, search, Discord login (see `mockup/`) | Discord's own buttons are small and limited to ~25 per message |
| 5½ | **Recording clips import:** an upload endpoint for the clip import format, plus a "From recordings" tab. The collaborator's Craig processor sends clips automatically | Second main clip source, and doesn't depend on Polly's own recording |
| 6 | **Voice trigger:** "Polly, clip that" with free local speech recognition | Hands-free clipping mid-game |
| 7 | **Later ideas:** favorites, per-person clips, YouTube-link imports, Discord Activity version of the panel, auto-trim silence | Grow the soundboard |
