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
| 7 | **Later ideas:** favorites, per-person clips, YouTube-link imports, Discord Activity version of the panel, auto-trim silence, **visual trim editor** (see below) | Grow the soundboard |

## Later ideas in more detail

### Visual trim editor (like Audacity)
**The problem:** trimming a clip today is guesswork. You type a number of seconds, press Trim, wait for the new clip, listen, and if it's wrong you trim again, over and over. You can't see where the words are, and each try takes a full round trip.

**What we want:** trim a clip the way you would in Audacity:
- See the clip as a **waveform**, so you can see where the talking starts and stops.
- **Drag a start handle and an end handle** to choose the part to keep.
- **Preview instantly:** play just the selected part, as many times as you like, without saving anything. Clicking anywhere on the waveform plays from that point.
- **Fine-tune** with small nudges (for example 0.1 s) on either handle.
- Press **Save** only once it sounds right. The original clip is kept, so a bad trim can be undone.

**Where it fits:** Discord messages can't show a draggable waveform, so this belongs in the **web panel** (milestone 5). Previews would play in the browser for the person editing, not into the voice channel for everyone.

**Possible stopgap in Discord:** nudge buttons on the clip's post (start −/+, end −/+) and a Preview button that plays the trimmed result straight away without saving a new clip. Still not visual, but much faster than retyping seconds and waiting each time.
