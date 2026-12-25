# Privacy

Polly listens to voice calls, so this page says exactly what it hears, keeps and shares. It describes the code in this repository. Someone running a changed copy may do something different.

**In short:** Polly remembers the last 60 seconds of a call in memory and forgets the rest. Audio is saved only when someone makes a clip. Speech is turned into text on the computer running Polly, never by an outside service.

## What Polly keeps

| What | Where | For how long |
|---|---|---|
| Everyone's voice in the call | Memory only | 60 seconds, or until Polly leaves or moves to another channel |
| The words people said | Memory only, except what's quoted in a clip's name and caption | 60 seconds, or until Polly leaves or moves (a few seconds longer if a clip with them is being saved) |
| A clip's name, which is usually a short quote of the last thing said in it | The computer running Polly | Until the clip is renamed or deleted. The logs below can keep it longer |
| Clips and uploaded sounds | The computer running Polly | Until someone deletes them. A trimmed sound keeps its full original, so the trim can be undone |
| How loud each person was in a clip, with their Discord ID (numbers, not their voice) | The computer running Polly | Until the clip is deleted |
| Who used `/privacy` | The computer running Polly | Until they opt back in |
| Logs: the Discord name or ID of whoever pressed a button, used a command or said "clip that", when, what it did (including clip names), how long it took, and how many people were in the call. Whoever runs Polly can read them to fix problems and see how it's used | The computer running Polly | Until newer entries push them out (up to about 25 MB for each of two logs) |

## What Polly posts in Discord

Every sound's name is on its button in `#soundboard`. A new clip is posted in `#clips` with its name, its audio, a caption of who said what, and a picture of who talked when. Anyone who can see that channel can play and download it, and Discord stores it under Discord's own rules. Deleting the clip through Polly deletes that post, audio and caption included, if it's among the channel's latest 500 messages. Copies people downloaded aren't affected.

## What leaves the computer running Polly

- Everything Polly does in a call or channel goes through Discord.
- The speech recognition model is downloaded from Hugging Face the first time, and Polly may check there for it when it starts. No audio or text from calls is sent.

## Who can make a clip

Only people in the voice channel Polly is in. The clip is posted in `#clips`, so everyone who can see that channel can hear it, even if they weren't in the call.

## Your choices

- **`/privacy`** leaves your voice and words out of clips in that server. Polly throws your audio away as it arrives, and forgets the audio and words it already had. Clips made earlier don't change.
- **Delete** removes a clip. Whoever made it, or someone who can manage the server, can do that.
- **`/voiceclip off`** stops Polly listening for "clip that". **`/autojoin off`** stops it joining by itself. **`/leave`** sends it away. These affect the whole server.

## If you run Polly

Tell the people in your server before you add it. Polly keeps a notice in `#clips` while it's listening, but recording laws differ from place to place, and some require everyone's agreement. Following them is up to you.
