# 0019: New clips are named after the last thing said in them
**Date:** 2026-12-24 · **Status:** decided · **Changes:** "captions are the only place words are kept" (decision 0016)

**A new clip's button gets its name from the last sentence said before "clip that"**, instead of *clip 7*. Polly reuses the words it already has for the captions, so nothing is transcribed twice and there's no new package or service.

**The rules** (`polly/naming.py`):
- Sentences that say nothing alone ("yeah", "oh, okay", "it is") are skipped, and the one before is used.
- "Clip that" is never part of the name.
- Names are at most 32 characters, cut at a whole word with "…". Stretched words are shortened ("Nooooooo" → "Nooo"). A name that's taken gets a number.
- It stays *clip 7* when nothing usable was said, when `/voiceclip` is off (nobody's speech is turned into text then), or when someone renamed it first.
- Someone who used `/privacy` is never quoted.

**Trade-off:** the quoted words are now kept in the sound list and the activity log, not just in the caption. The log lines stay after the clip is deleted, until newer ones push them out. Mishearings and swearing show up on the button. **Rename** fixes a bad one.

**Considered:** the loudest line (harder to predict), offering a few quotes to pick from (more buttons to maintain), and a title written by an AI model (a big download, or a paid service that would get the friends' words).

**Why:** the owner wanted buttons that say more than a number, without much added to the project. Expect to adjust the rules after real use.
