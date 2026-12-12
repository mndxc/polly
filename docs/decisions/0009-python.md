# 0009: Polly is written in Python
**Date:** 2026-12-11 · **Status:** decided

Polly's code is **Python**, using **discord.py**. Recording voice needs an add-on for receiving audio through Discord's encryption (DAVE): `discord-ext-voice-recv`, or the third-party `voice-recv-dave` fork (see `research.md`).

**Why:** the owner chose it. Python is the friendlier language for two newer developers, speech recognition (Whisper) is Python anyway, and the collaborator's Craig processor can share tools and habits with it.

**Risk this leaves open:** milestone 1 proved that recording works with **JavaScript** (`@discordjs/voice` in the Gameyplum test bot, whose Whisper helper is Python). Recording with **Python** through DAVE has **not** been tested in our server yet, and it relies on a less mature add-on. Before building milestone 2 on top of it, a small Python bot should join Polly Lab and save clean audio of two people talking. If that fails, fallback: keep Python for everything else and run the voice connection in a small JavaScript helper, the same split the test bot uses. That would need a new decision.

**Rules out:** JavaScript/TypeScript and Rust for the main bot (unless the fallback above is needed).
