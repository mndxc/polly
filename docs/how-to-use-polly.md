# How to use Polly

Polly is a soundboard for our Discord voice calls. You press a button and everyone in the call hears the sound. When something funny happens, say **“Polly, clip that”** (or press **🎬 Clip that**) and the last 15 seconds become a new sound.

You don't need to install anything or type any commands. **Polly is always on** and joins your voice channel by itself when you do. Everything is a button in the **soundboard channel**, and Polly keeps that channel tidy so the buttons are always at the bottom.

![The soundboard channel: Polly's message with the control buttons, and a button for every sound below it](images/soundboard.png)

*What the channel looks like, drawn with made-up sounds. Buttons appear and change by themselves as people clip, add, rename and delete sounds.*

Want to see what happens behind the scenes? [How Polly works](how-polly-works.md) has a diagram.

---

## Play a sound

1. **Join a voice channel.** On the left side of Discord, under *Voice Channels*, click the channel's name.
2. **Go to the soundboard channel.** The buttons are right there at the bottom.
3. **Press a sound's button.** Everyone in the call hears it.

To stop a sound early, press the red **⏹️ Stop** button.
If you press another sound while one is playing, the new one replaces the old one.

---

## Clip a funny moment

1. Polly is already in your voice channel: it joins by itself when you do.
2. When something funny happens, just say **“Polly, clip that”**. (Plain “clip that” works too.) Or press **🎬 Clip that** on the soundboard.
3. A moment later Polly posts the clip, named after the last thing someone said (or *clip 3* if it can't tell), in the **#clips** channel, with a little player so you can listen to it first, and a caption of who said what. Its button is on the soundboard too.
4. **Want a better name?** Press **✏️ Rename** under the clip's post in #clips, type the new name and press **Submit**. The soundboard button changes straight away. Don't want it? **🗑️ Delete** removes it (Polly asks first).
5. **Too long?** The clip's post in #clips has a picture with a row for each person who talked, showing how loud they were over time, with a seconds ruler underneath. The part that's kept is orange. Look where the funny bit is, then pick a time in **Starts at** and **Ends at**. (Once you've picked a start, **Ends at** only lists times after it.) Use the **¼ s** buttons to fine-tune. After each change the picture and the player on the post show the new version, so listen and adjust until it's right. **🔊 Play in voice** plays it to everyone; **↩️ Undo trim** brings back the whole clip. (For an uploaded sound, type `/trim` with the seconds to cut instead.)

Good to know:
- While you're in voice, Polly is listening, but it only remembers the **last 60 seconds**, in memory. Nothing is saved unless someone clips, and it forgets everything when it leaves or moves to another channel. Only people in the call can clip it.
- To hear “clip that”, Polly turns what you say into text **on its own computer** (nothing is sent to an outside company) and checks it for the phrase. It keeps the text in memory for 60 seconds, like the audio, so a clip's post can show who said what. The only text ever saved is that caption and the clip's name, which quotes the last thing said. For the clip's picture Polly also saves how loud each person was in it (just loudness, not their voice).
- **Clip as often as you like**, even right after someone else. Each clip is the last 15 seconds, without your “clip that” at the end.
- **Don't want your voice in clips?** Type `/privacy` and choose *Leave me out of clips*.
- Sounds Polly plays itself aren't in clips, only people's voices.

---

## Rename or delete any sound

1. On the soundboard, press **✏️ Edit sounds**. A list of every sound appears that only you can see.
2. Pick the sound. You get **🔊 Play in voice**, **✏️ Rename** and **🗑️ Delete**.
3. **Rename:** type the new name and press **Submit**. **Delete:** press **Yes, delete it** to be sure. Its button leaves the soundboard, and its post in #clips goes too.

Only the person who added a sound (or whoever said “clip that”), or someone who can manage the server, can delete it. Anyone can rename.

---

## Add your own sound

1. Press the green **➕ Add a sound** button.
2. A small window opens. Click the **Sound file** box and pick a sound from your computer.
   - Most sound files work: mp3, wav, m4a, ogg…
   - It can be up to 60 seconds long.
3. In **Button name**, type a short name, like `bruh`. If you leave it empty, Polly uses the file's name.
4. Press **Submit**.
5. Wait a few seconds. Polly says "added", and a new button appears on the soundboard.

Buttons stay where they are: new ones go at the end, and renaming one doesn't move it. Looking for a name? **✏️ Edit sounds** lists them A to Z.

---

## If something goes wrong

| What you see | What to do |
|---|---|
| "Join a voice channel first" | Click a voice channel on the left, then press the button again. |
| "Nobody said anything in the last 15 seconds" | Polly heard only silence. Is your microphone on? Discord's push-to-talk only sends sound while you hold the key. |
| "You can only clip a call you're in" | Join the voice channel Polly is in, or type `/join` to bring it to yours. |
| "The soundboard is full" | It holds 500 sounds. Delete one you don't use. |
| "There's already a sound called…" | Press **➕ Add a sound** again and pick a different name. |
| Nothing happens when you press a button | Wait 5 seconds and try again. If it still doesn't work, Polly may be switched off: tell whoever runs Polly. |
| Your message in the soundboard channel disappeared | That channel is just for the buttons. Chat in another channel. |

You can't break anything by pressing buttons. Messages that say *"Only you can see this"* are just for you. Click **Dismiss message** to close them.

Forgot something? Press **❓ How to use** on the soundboard for a short version of this page.

---

## For whoever sets Polly up

- Make a text channel called `#soundboard`: Polly puts the soundboard there by itself (or type `/panel` in any channel; you need **Manage Server** for that). Give Polly the **Manage Messages** permission in that channel so it can keep it tidy.
- Make a text channel called `#clips`: Polly posts new clips and sounds there. Without one, it posts them in the voice channel's chat.
- Running `/panel` again replaces the old soundboard in that channel, so it's safe to redo. To take a soundboard down, delete its messages: Polly then leaves that channel's chat alone.
- `/autojoin off` stops Polly joining voice by itself; `/autojoin on` turns it back on.
- If Polly drops out of voice while you're still there, wait a minute: it comes back by itself. If it doesn't, type `/join`.
- `/voiceclip off` stops “clip that” from making clips (the button still works); `/voiceclip on` turns it back on.
- Extra commands for tidying up: `/rename`, `/trim`, `/delete`, `/sounds`, `/leave`. `/clip` saves the whole last minute, for when something good ran long (`/clip seconds:30` saves less). Type `/help` any time for the short guide.
