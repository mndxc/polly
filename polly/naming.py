"""Naming a new clip after the last thing said in it, so its button says more than "clip 7" (decision 0019).

Uses the words Polly already has for the captions; nothing is transcribed again.
"""

from __future__ import annotations

import re

from .library import MAX_NAME_LENGTH

# Said alone, these say nothing about the clip, so the sentence before is used instead
FILLERS = {
    "a", "ah", "aha", "all", "alright", "and", "but", "cool", "er", "erm", "god", "good", "great", "haha", "hah",
    "hey", "hm", "hmm", "huh", "i", "is", "it", "its", "just", "like", "man", "me", "mhm", "mm", "mmm", "nah",
    "nice", "no", "nope", "of", "oh", "ok", "okay", "on", "one", "right", "see", "so", "sure", "thank", "thanks",
    "that", "thats", "the", "then", "there", "this", "to", "true", "uh", "uhhuh", "um", "was", "we", "well", "wait",
    "what", "whoa", "wow", "yay", "yea", "yeah", "yep", "yes", "you", "your",
}
STRETCHED = re.compile(r"([^\W\d_])\1{2,}", re.IGNORECASE)  # "Ohhhhhh"
# "hahaha", or Whisper noting "(laughs)"
LAUGHTER = re.compile(r"[abmuw]*(?:h+[aeo]+)+h*|laugh(?:s|ing|ter)?")
SHORTEST = 3  # letters

CLIP_THAT = re.compile(
    r"[\s,]*\b(?:(?:polly|poly|pauly|paulie|pollie)[\s,]+)?(?:clips?|flip|klip)[\s-]+(?:that|this|dat)\b.*$",
    re.IGNORECASE)


def name_from_words(sentences: list[str]) -> str | None:
    """A button name from the last of these sentences that says something, or None if none does."""
    for sentence in reversed(sentences):
        name = _tidy(sentence)
        words = re.findall(r"[^\W\d_]+", name.lower().replace("'", "").replace("’", ""))
        plain = [STRETCHED.sub(r"\1", w) for w in words]  # "ohhh" is as much a filler as "oh"
        if sum(map(len, plain)) >= SHORTEST and not all(w in FILLERS or LAUGHTER.fullmatch(w) for w in plain):
            return name
    return None


def _tidy(sentence: str) -> str:
    """A sentence as a button name: no "clip that", no symbols Discord treats specially, cut at a whole word."""
    text = re.sub(r"[*_`~|<>@#\"“”\\]", "", CLIP_THAT.sub("", sentence))
    text = STRETCHED.sub(r"\1\1\1", text)
    text = " ".join(text.split()).strip(" ,;:-–—.…")
    if len(text) > MAX_NAME_LENGTH:
        cut = text[: MAX_NAME_LENGTH]  # room for the "…"
        cut = cut[: cut.rfind(" ")] if " " in cut else cut[:-1]
        text = cut.rstrip(" ,;:-–—.…") + "…"
    return text[:1].upper() + text[1:]
