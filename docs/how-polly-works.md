# How Polly works

Polly sits in your voice channel and remembers the last 60 seconds of everyone's audio. Say "clip that", or press the clip button, and the last 15 seconds become a sound on the soundboard. Pressing that sound's button plays it back into the call.

![How Polly works: audio from the voice channel goes into Polly's 60-second memory. Whisper listens for "clip that", or someone presses the Clip that button; either way Polly makes a 15-second clip and saves it in the sound library, and a button appears in #soundboard. Pressing a button plays the sound back into the call.](how-polly-works.svg)

Red marks the clipping path. Saying "clip that" and pressing the button lead to the same step. Sounds are only ever played with buttons, never by voice.

## From "clip that" to a button, in about a second

1. **Someone says "clip that".** No need to say "Polly" first. "Flip that" also counts, because Whisper (the speech recognition) sometimes mishears it.
2. **Whisper hears it.** Each person's speech is checked separately, so talking over each other doesn't confuse it. A check takes 0.3–0.5 seconds.
3. **Polly saves the last 15 seconds**, without the "clip that" itself: the voice of whoever said it goes quiet just as they start the phrase, while everyone else is kept. The clip is named after the last thing said in it, such as *The goat has the car keys* (or *clip 1*, *clip 2*… if there's nothing to go on), and posted in the **#clips** channel with an MP3 to listen to and a caption of who said what in it.
4. **Its button appears** on the soundboard. Its post in #clips also has a picture of the clip, with one row per person showing how loud they were, so you can see who talked when. Two menus, **Starts at** and **Ends at**, trim it (each lists only times that fit with the other), and ¼ s buttons fine-tune. The picture and the post's MP3 update each time, so you can listen before playing it to everyone. **Undo trim** brings back the whole clip. **Rename** gives its button a better name, and **Delete** removes it.

Only people in the call can clip it.

Measured in Polly Lab: a clip was posted 1.2 seconds after a pause, or 2.6–3.2 seconds when said mid-sentence. Anyone can clip again straight away, as often as things stay funny, even right after someone else. Each clip is always the full 15 seconds, so clips close together share some of the same moments. Only one person saying "clip that, clip that!" within 3 seconds makes one clip.

## It joins and leaves by itself

When someone joins voice, Polly joins the busiest voice channel (never the AFK one) and puts a short notice in #clips saying it's listening. The notice goes away when Polly leaves. When only bots are left, it leaves. If its connection to voice drops (a blip in the internet), it comes back by itself within about a minute, unless someone sent it away with `/leave`. `/autojoin off` stops all this, and `/join` or `/leave` do it by hand.

## Audio is forgotten after 60 seconds

Polly keeps the compressed audio in memory only and saves nothing until someone clips. It also forgets everything when it leaves or moves to another channel. The words Whisper hears are kept in memory for just 60 seconds too, so a clip's post can show who said what in it. The only words kept after that are the ones in a clip's caption and its name. For a clip's picture Polly also saves how loud each person was in that clip (a list of numbers, not their voice); the log only notes who said "clip that", the clip's name, and how many people were in the call. `/privacy` leaves your voice out of clips, and `/voiceclip off` turns off the spoken trigger for the server.

## The soundboard is a channel of buttons

The **#soundboard** channel has a start message with **Clip that**, **Add a sound**, **Stop** and **How to use** buttons, then a button for every sound, clips and uploads alike, oldest first and 25 to a message, so buttons stay put and new ones go at the end. Polly puts it there by itself, and adds each new sound's button straight away. Anything else posted in that channel disappears after a minute, so it stays tidy, until someone deletes the start message. It holds up to 500 sounds. Polly's news (new clips, new sounds, "I'm listening") goes to **#clips** instead. A server without a #clips channel gets it in the voice channel's chat.

## Polly runs on a Mac that stays on

The real Polly runs all the time on the owner's Mac: it starts when the Mac does, restarts itself after a crash and keeps the Mac from sleeping. There's only one Polly. New features are tried out on it for a few minutes before they're kept, so now and then Polly may restart, or behave a little differently while something is being tried.

**Rename or delete any sound** (uploads too): press **Edit sounds** on the soundboard, pick the sound from the list, then **Rename** or **Delete**. Only the person who added a sound, or someone who can manage the server, can delete it.

## Every command

| Command | What it does |
|---|---|
| `/clip [seconds]` | Save the last 60 seconds of the call, or fewer (5 to 60) if you say how many |
| `/trim` | Cut seconds off the start or end of a sound by typing numbers, always from the full original (clips are easier to trim from their post) |
| `/rename`, `/delete` | Name or remove a sound (or **Edit sounds** on the soundboard; clips also have **Rename** and **Delete** on their post) |
| `/upload` | Add a sound file (the **Add a sound** button does the same) |
| `/play`, `/stop` | Play a sound by name, or stop the one playing |
| `/sounds` | List all sounds |
| `/panel` | Post the soundboard in this channel (Polly does this in #soundboard by itself). Only for people who can manage the server |
| `/join`, `/leave` | Bring Polly into your voice channel, or send it away |
| `/autojoin`, `/voiceclip` | Turn auto-joining or the spoken "clip that" on or off |
| `/privacy` | Choose whether your voice can be in clips |
| `/help` | How to use Polly in a few steps |

## What's left

- A two-person test of "clip that", including both saying it at once and saying it mid-sentence.
- Watch for false clips. If they happen, require "Polly" before "clip that" again.
- Maybe later: a web page with big sound tiles and search.

Polly runs on one of our own computers and stays there. When that computer is off, Polly is too.

For step-by-step instructions, see [How to use Polly](how-to-use-polly.md).
