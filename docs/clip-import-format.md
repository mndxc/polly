# Clip import format (DRAFT: needs the collaborator's review)

How an outside program, first of all the collaborator's Craig processor, hands clips to Polly. This is the contract between the two projects: change it only by agreement, and bump `format_version` when you do.

## Proposed shape
Each clip is **one audio file plus one info file** with the same name:

```
2026-12-11_session-42_clip-007.ogg
2026-12-11_session-42_clip-007.json
```

```json
{
  "format_version": 1,
  "source": "craig",
  "clip_id": "2026-12-11_session-42_clip-007",
  "session_id": "2026-12-11_session-42",
  "recorded_at": "2026-12-11T21:14:03Z",
  "duration_sec": 4.2,
  "speakers": [{ "discord_user_id": "123456789012345678", "name": "Friend 1" }],
  "title": "I had him at one HP",
  "transcript": "I had him at one HP",
  "tags": []
}
```

- **Required:** `format_version`, `source`, `clip_id`, `recorded_at`, `duration_sec`, the audio file.
- **Optional:** `speakers`, `title`, `transcript`, `tags`, `session_id`.
- **`clip_id` must be unique and stable.** Re-sending the same clip must not create a duplicate.
- **Speakers by Discord user ID**, not display name, so "clips of Friend 1" works even if he changes his nickname. Craig records one track per person, so this information should be available.
- **Audio:** Ogg/Opus, FLAC or WAV. Polly normalizes the volume itself.

## Delivery (to be built in Polly)
His processor sends each clip to Polly's server in an authenticated upload (an HTTP POST with a secret key from `.env`). Clips land on the soundboard under a **"From recordings"** tab.

## Questions for the collaborator
- What audio format and info does his processor produce today?
- Does it know who is speaking in each clip?
- Does it make transcripts?
- How many clips per session: a handful of picked moments or hundreds of candidates? If hundreds, we may want a review step after all.
