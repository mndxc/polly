# Roadmap

| # | Milestone | Why in this order |
|---|---|---|
| 0 | ✅ **Setup:** GitHub repo, CLAUDE.md, decision records, test bot and test server | Every session starts from the same rules |
| 1 | ✅ **Recording test:** a bot joins voice and saves clean audio of us talking. Done with Gameyplum303/Discord-Clip-Bot: clean audio of two people, "clip that" heard, no DAVE problems (see the [status archive](archive/status-2026-12.md)) | Live recording through Discord's encryption (DAVE) was the biggest risk. Recording in Python was proven later, as step 1 of milestone 3 |
| 2 | ✅ **Soundboard basics:** `/upload` sound files, `/play`, a button panel in a Discord channel with an easy start message, volume leveling | Quick, fun win that proves playback works |
| 3 | **Clipping (built; a two-person "clip that" test is left), including "Polly, clip that"** (moved up by decision 0010), in this order: (a) a small Python test proves Polly can record two people cleanly through DAVE (if not, use the JavaScript-helper fallback in decision 0009); (b) 60-second rolling buffer and a **🎬 Clip that** button, clips become soundboard sounds, rename and trim them; (c) **auto-join:** Polly joins voice when the first person arrives and leaves when it's empty (built: it joins the busiest channel, `/autojoin` turns it off, decision 0011; everyone should agree to always-on recording); (d) **voice trigger** with free local speech recognition (built: "clip that", no "Polly" needed (decision 0014), Whisper running directly on the computer, `/voiceclip` turns it off) | The core feature. The borrowed test clip bot and its Docker setup were retired and deleted on 2026-12-12 |
| 4 | ❌ **Rented server: dropped** (decision 0020). Polly stays on the owner's Mac (`tools/live.py`, decision 0011) | It would cost money every month, and the Mac does the job for free. Anyone is free to adapt their own copy for a server |
| 5 | **Web panel:** full-screen tiles, tabs, search, Discord login (see `mockup/`) | Discord's own buttons are small and limited to ~25 per message |
| 5½ | **Recording clips import:** an upload endpoint for the clip import format, plus a "From recordings" tab. The collaborator's Craig processor sends clips automatically. **On hold** until he wants it (decision 0013) | Second main clip source, and doesn't depend on Polly's own recording |
| 6 | **Later ideas:** favorites, per-person clips, YouTube-link imports, Discord Activity version of the panel, auto-trim silence, **visual trim editor** (see below) | Grow the soundboard |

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

**Stopgap in Discord (built 2026-12-12):** each clip's post in #clips has a picture of the clip's loudness, one row per person (from levels saved when the clip is made), with the kept part highlighted and a seconds ruler. **Starts at** / **Ends at** menus (times every ½ s, at most 25 per menu) jump the start and end; ¼ s buttons fine-tune. Each change re-cuts from the whole clip and redraws the picture and the post's MP3; there's no separate unsaved preview, but **Undo trim** always brings the whole clip back. Not draggable: that still needs the web panel.
