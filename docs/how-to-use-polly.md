# How to use Polly

Polly is a soundboard for our Discord voice calls. You press a button and everyone in the call hears the sound. When something funny happens, press **🎬 Clip that** and the last 30 seconds become a new sound.

You don't need to install anything or type any commands. Everything is a button in the **soundboard channel**.

---

## Play a sound

1. **Join a voice channel.** On the left side of Discord, under *Voice Channels*, click the channel's name.
2. **Go to the soundboard channel.** Scroll up to the message that says **🔊 Polly soundboard**. It's pinned, so you can also click the 📌 pin icon at the top right to find it.
3. **Press a sound's button.** Polly joins your voice channel and plays it. Everyone in the call hears it.

To stop a sound early, press the red **⏹️ Stop** button.
If you press another sound while one is playing, the new one replaces the old one.

---

## Clip a funny moment

1. **Polly needs to be in your voice channel.** It joins when someone plays a sound. If it isn't there yet, press **🎬 Clip that** once (or type `/join`): Polly joins and starts listening.
2. When something funny happens, press **🎬 Clip that**.
3. A few seconds later Polly posts the clip, for example *clip 3*, with a little player so you can listen to it yourself first. Its button is on the soundboard too.
4. **Give it a good name:** type `/rename`, pick *clip 3*, and type the new name.
5. **Too long?** Type `/trim`, pick the sound, and say how many seconds to cut off the start (`cut_start`) and the end (`cut_end`). Polly shows you the result. If it's wrong, just run `/trim` again with different numbers: it always starts from the whole clip. `0` and `0` puts it back.

Good to know:
- Polly only remembers the **last 60 seconds**, in memory. Nothing is saved unless someone presses Clip that, and it forgets everything when it leaves.
- **Don't want your voice in clips?** Type `/privacy` and choose *Leave me out of clips*.
- Sounds Polly plays itself aren't in clips, only people's voices.

---

## Add your own sound

1. Press the green **➕ Add a sound** button.
2. A small window opens. Click the **Sound file** box and pick a sound from your computer.
   - Most sound files work: mp3, wav, m4a, ogg…
   - It can be up to 60 seconds long.
3. In **Button name**, type a short name, like `bruh`. If you leave it empty, Polly uses the file's name.
4. Press **Submit**.
5. Wait a few seconds. Polly says "added", and a new button appears on the soundboard.

Buttons are in A to Z order.

---

## If something goes wrong

| What you see | What to do |
|---|---|
| "Join a voice channel first" | Click a voice channel on the left, then press the button again. |
| "Nobody said anything in the last 30 seconds" | Polly heard only silence. Is your microphone on? Discord's push-to-talk only sends sound while you hold the key. |
| "There's already a sound called…" | Press **➕ Add a sound** again and pick a different name. |
| Nothing happens when you press a button | Wait 5 seconds and try again. If it still doesn't work, Polly may be switched off: tell whoever runs Polly. |
| You can't find the soundboard | Click the 📌 pin icon at the top right of the soundboard channel. |

You can't break anything by pressing buttons. Messages that say *"Only you can see this"* are just for you. Click **Dismiss message** to close them.

Forgot something? Press **❓ How to use** on the soundboard for a short version of this page.

---

## For whoever sets Polly up

- In the channel you want as the soundboard, type `/panel` once. Then **pin** the first message it posts (right-click it → *Pin Message*).
- Running `/panel` again replaces the old soundboard in that channel, so it's safe to redo.
- Extra commands for tidying up: `/rename`, `/trim`, `/delete`, `/sounds`, `/leave`. `/clip seconds:60` saves a longer clip. Type `/help` any time for the short guide.
