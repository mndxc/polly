# 0012: Stay a Discord bot, and use Discord's own soundboard alongside Polly's
**Date:** 2026-12-11 · **Status:** decided

**Polly stays a Discord bot** (decision 0001 stands). We looked seriously at leaving Discord for our own voice room in the browser (see "What we looked at" below) and chose not to. "Polly, clip that" works today, the friends don't have to move anywhere, and the bot is the right shape for the main goal: clipping.

**Two soundboards, each doing what it's good at:**
- **Discord's built-in soundboard** holds a few short favourites. It's built into Discord, so it's quick to reach, works in the in-call menu, and needs nothing from Polly to play.
- **Polly's soundboard** (button panel now, web panel later, decision 0005) holds everything else: all clips, long sounds, uploads, and anything that doesn't fit Discord's limits.
- Polly can **put a sound on Discord's soundboard** for us (discord.py 2.5+ supports this; we use 2.7). Details to work out when we build it: which button or command does it, and what happens when the slots are full.

**Discord's limits (checked in discord.py's docs, 2026-12-11):** MP3 or OGG only, **at most 5.2 seconds**, name 2–32 characters, volume 0–1, optional emoji. The bot needs the **Create Expressions** permission to add sounds. A server only has a few slots: 8 without boosts, more with boosts (not yet confirmed). So a normal 30 s clip has to be trimmed to its best ≤5.2 s before it can go on Discord's soundboard. Polly can also play Discord soundboard sounds itself (`VoiceChannel.send_sound`, needs Speak and Use Soundboard).

**Why:** Discord's soundboard is already where people reach for sounds mid-game, but it's tiny. Polly's own soundboard has no limits but lives in a channel or web page. Using both gives the best of each without building around Discord.

**What we looked at (so nobody researches it again):** browser voice rooms built on LiveKit, an open-source voice server. The closest projects were Atrium (github.com/atriumchat/atrium: Python + LiveKit + SQLite, has a soundboard, no recording), Fluxer, Haven, pqp and Backspace. Building our own on LiveKit was possible (roughly milestones 2 + 3 again, plus a React web page) and would have removed the DAVE workarounds. We decided the switching cost wasn't worth it while the bot already works. If Discord ever breaks bot voice receive for good, this is the fallback, and Atrium is the best model to learn from.

**Rules out:** for now, leaving Discord for our own voice app.
