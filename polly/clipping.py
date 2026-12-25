"""Making clips: from the Clip that button, /clip, or someone saying "clip that"."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path

import discord
from discord.ext import voice_recv

from . import activity, audio, player, recorder, trigger
from .captions import TRIM_TIP, add_captions
from .clip_files import clip_start, make_clip, mp3_path
from .library import InvalidName, LibraryFull, Sound
from .naming import name_from_words
from .presence import Presence
from .replies import refuse, say
from .soundboard import Soundboard
from .trimming import Trimming

log = logging.getLogger(__name__)

CLIP_SECONDS = 15  # what 🎬 Clip that and saying it save
COMMAND_CLIP_SECONDS = recorder.KEEP_SECONDS  # what /clip saves unless asked for less: everything Polly remembers
# Anyone can clip straight after someone else (clips may overlap); clips are saved one at a time, in order
VOICE_COOLDOWN_SECONDS = 3  # one person saying "clip that, clip that!" (or one phrase heard twice) makes one clip
RETRY_LISTENING_SECONDS = 5  # after an unexpected problem while listening for "clip that"
RETRY_WHISPER_SECONDS = 300  # after speech recognition couldn't start
CAPTION_WAIT_SECONDS = 6  # how long a clip's post waits for speech still being turned into text


class Clipping(Presence, Soundboard, Trimming):
    """Turns the last few seconds of the call into a sound and posts it."""

    async def join(self, interaction: discord.Interaction, action: str) -> None:
        """Bring Polly into the member's voice channel and start listening."""
        assert isinstance(interaction.user, discord.Member)
        if interaction.user.voice is None or interaction.user.voice.channel is None:
            await refuse(interaction, action, "Join a voice channel first, then try again.")
            return
        await interaction.response.defer(ephemeral=True, thinking=True)  # joining can take a while
        try:
            vc = await self.bring_to(interaction.user)
        except player.PlayError:
            await refuse(interaction, action, "Join a voice channel first, then try again.")
            return
        except player.JoinError as e:
            activity.failed(interaction, action, f"couldn't join voice: {e}")
            await say(interaction, str(e))
            return
        if self.start_listening(vc):
            activity.record(interaction, f"{action}: joined #{vc.channel} and started listening")
            await say(interaction, f"🎙️ I've joined **{vc.channel}** and started listening. From now on, "
                                   f"**🎬 Clip that** saves the last {CLIP_SECONDS} seconds.")
        else:
            activity.record(interaction, f"{action}: already listening in #{vc.channel}")
            await say(interaction, f"I'm already in **{vc.channel}** and listening.")

    async def clip_pressed(self, interaction: discord.Interaction) -> None:
        await self.clip(interaction, CLIP_SECONDS, via="button")

    async def clip(self, interaction: discord.Interaction, seconds: int, via: str) -> None:
        """Save the last `seconds` of the call as a new sound."""
        guild, member = interaction.guild, interaction.user
        assert guild is not None and isinstance(member, discord.Member)
        action = f"clip the last {seconds} s ({via})"
        vc = guild.voice_client
        if not (isinstance(vc, voice_recv.VoiceRecvClient) and vc.is_connected()):
            await self.join(interaction, action)  # nothing heard yet, so nothing to clip
            return
        if member.voice is None or member.voice.channel != vc.channel:  # or people could record calls they aren't in
            await refuse(interaction, action, f"You can only clip a call you're in. Polly is in **{vc.channel}** right "
                                              "now: join it there, or type `/join` to bring Polly to you.")
            return
        if self.start_listening(vc):  # in voice but had stopped listening (e.g. after an error)
            await refuse(interaction, action, "I've only just started listening, so there's nothing to clip yet. "
                                              "Press 🎬 Clip that again after the next funny moment.")
            return
        end = time.monotonic()  # the moment they pressed, even if another clip is still being saved
        await interaction.response.defer(ephemeral=True, thinking=True)  # private: keeps the soundboard tidy
        if await self._make_clip(interaction, vc, seconds, end, action):
            await self.refresh_panels(guild)

    async def _make_clip(self, interaction: discord.Interaction, vc, seconds: int, end: float, action: str) -> bool:
        """Save the clip and post it. False if there was nothing new to clip."""
        guild, member = interaction.guild, interaction.user
        assert guild is not None
        buffer = self.buffers.get(guild.id)
        if buffer is None:
            await refuse(interaction, action, "I've just left voice, so there's nothing to clip.")
            return False
        start, note = clip_start(end, seconds, buffer.listening_since)
        streams = buffer.snapshot_by_user()  # now: by the time earlier clips are saved, some of it would be forgotten
        with tempfile.TemporaryDirectory() as tmp, self.words_kept(guild, start):
            try:
                async with self._clip_locks.setdefault(guild.id, asyncio.Lock()):  # one clip at a time, in order
                    sound, duration, preview = await self._save_clip(guild, member, buffer, streams, start, end,
                                                                     Path(tmp))
            except LibraryFull as e:
                await refuse(interaction, action, str(e))
                return False
            except audio.AudioError:
                message = (f"Nobody said anything in the last {end - start:.0f} seconds{note}, "
                           "so there's nothing to clip.")
                activity.refused(interaction, action, message)
                await interaction.followup.send(message)
                return False
            except Exception:
                log.exception("Clipping failed")
                activity.failed(interaction, action, "see the error above")
                await interaction.followup.send("Something went wrong making the clip.")
                return False
            lines, sentences = await self.words_in_clip(guild, start, end)
            sound, preview = self.name_clip(sound, sentences, preview)
            activity.record(interaction, f"{action} → “{sound.name}” ({duration:.1f} s) in #{vc.channel}")
            news = (f"🎬 {member.mention} clipped the last {end - start:.0f} seconds{note} → "
                    f"**{sound.name}** ({duration:.1f} s). Its button is on the soundboard. {TRIM_TIP}")
            files, view = await self.clip_post_parts(guild, sound, preview)
            posted_in = await self.announce(guild, vc.channel, add_captions(news, lines), files, view)
            tips = "Give it a better name with **✏️ Rename** under its post. Too long? Use the trim buttons there too."
            if posted_in is not None:
                await interaction.followup.send(f"🎬 Saved **{sound.name}** ({duration:.1f} s), posted in "
                                                f"{posted_in.mention}. {tips}", ephemeral=True)
            else:
                files, view = await self.clip_post_parts(guild, sound, preview)
                await interaction.followup.send(f"🎬 Saved **{sound.name}** ({duration:.1f} s). {TRIM_TIP}",
                                                files=files, view=view, ephemeral=True)
        return True

    @contextlib.contextmanager
    def words_kept(self, guild: discord.Guild, start: float):
        """While a clip is being made, don't forget the words said from `start` on: its captions still need them."""
        transcript = self._transcripts.get(guild.id)
        if transcript is None:
            yield
            return
        transcript.needed_from.append(start)
        try:
            yield
        finally:
            transcript.needed_from.remove(start)

    async def _save_clip(self, guild: discord.Guild, member: discord.abc.User, buffer: recorder.VoiceBuffer,
                         streams: list[tuple[int, list[recorder.Packet]]], start: float, end: float,
                         folder: Path, cut: tuple[int, float] | None = None) -> tuple[Sound, float, Path]:
        """Save the audio in `streams` between two moments as a new sound, plus an MP3 preview in `folder`.
        `cut` (person, moment) mutes that person from then on: their "clip that".
        Raises audio.AudioError if nobody said anything then."""
        lib = self.library
        lib.check_room(guild.id)
        sound = lib.reserve(guild.id, lib.next_clip_name(guild.id), member.id)
        preview = mp3_path(folder, sound.name)
        try:
            duration = await asyncio.to_thread(make_clip, streams, start, end, lib.sound_path(guild.id, sound.id),
                                               preview, cut, lib.voices_path(guild.id, sound.id))
        except BaseException:
            lib.delete(guild.id, sound.id)
            raise
        lib.finish(sound.id, duration)
        self._last_clip[guild.id] = (time.monotonic(), sound.name)
        c = buffer.counts
        when = sorted(c.dave_failed_when)
        failures = f"{c.dave_failed} DAVE failures" + (
            f" (between {when[0]:.1f} and {when[-1]:.1f} s after Polly started listening)" if when else "")
        log.info("Clip %r: %.1f s from %d stream(s); packets so far: %d kept, %s, %d unknown speaker",
                 sound.name, duration, len(streams), c.kept, failures, c.unknown_speaker)
        return sound, duration, preview

    def name_clip(self, sound: Sound, sentences: list[str], preview: Path) -> tuple[Sound, Path]:
        """Name a new clip after what was said in it. It stays "clip 7" if that gives nothing usable, or if
        someone has renamed it already."""
        lib = self.library
        now = lib.get(sound.guild_id, sound.id)
        name = name_from_words(sentences)
        if now is None or now.name != sound.name or name is None:
            return now or sound, preview
        try:
            name = lib.rename(sound.guild_id, sound.id, lib.free_name(sound.guild_id, name))
        except InvalidName as e:  # the clip is saved, so post it whatever its name
            log.warning("Couldn't name %r after what was said in it: %s", sound.name, e)
            return now, preview
        return replace(now, name=name), preview.rename(mp3_path(preview.parent, name))

    async def words_in_clip(self, guild: discord.Guild, start: float, end: float,
                            cut: tuple[int, float] | None = None) -> tuple[list[tuple[str, str]], list[str]]:
        """Who said what in a clip, for its captions, and the sentences in it, once its speech has been turned
        into text. Nothing if Polly isn't listening for "clip that" here (then nobody's speech is)."""
        buffer, tracker = self.buffers.get(guild.id), self._trackers.get(guild.id)
        transcript = self._transcripts.get(guild.id)
        if buffer is None or tracker is None or transcript is None or tracker.since != buffer.listening_since:
            return [], []
        last_spoke: dict[int, float] = {}
        for user_id, streams in buffer.recent(start).items():
            spoke = [p.arrival for s in streams for p in s if p.arrival <= end and p.opus != recorder.OPUS_SILENCE]
            if spoke:
                last_spoke[user_id] = max(spoke)
        deadline = time.monotonic() + CAPTION_WAIT_SECONDS
        while time.monotonic() < deadline and any(  # noqa: ASYNC110 (a short wait, with a deadline)
                transcript.done_until.get(u, float("-inf")) < t for u, t in last_spoke.items()):
            await asyncio.sleep(0.2)
        names = {}
        left_out = self.library.left_out(guild.id)
        for user_id, _ in (lines := transcript.lines(start, end, left_out, cut)):
            if user_id not in names:
                member = guild.get_member(user_id)
                names[user_id] = discord.utils.escape_markdown(member.display_name) if member else "Someone"
        return [(names[u], text) for u, text in lines], transcript.sentences(start, end, left_out, cut)

    # --- "Polly, clip that" ---

    async def listen_for_clip_that(self) -> None:
        """Runs as long as Polly does: checks what people say for "clip that", one stretch of speech at a time."""
        # Whisper likes one thread
        with ThreadPoolExecutor(max_workers=1, thread_name_prefix="whisper") as executor:
            whisper = await self._load_whisper(executor)
            while not self.is_closed():
                await asyncio.sleep(0.2)
                try:
                    await self._check_speech(whisper, executor)
                except Exception:  # whatever it was, "clip that" has to keep working
                    log.exception("Listening for \"clip that\" hit a problem; carrying on")
                    await asyncio.sleep(RETRY_LISTENING_SECONDS)

    async def _load_whisper(self, executor: ThreadPoolExecutor) -> trigger.Transcriber:
        """Load speech recognition, trying again every so often if it fails (such as no internet the first time)."""
        loop = asyncio.get_running_loop()
        whisper = trigger.Transcriber()
        while True:
            try:
                await loop.run_in_executor(executor, whisper.load)
                return whisper
            except Exception:
                log.exception("Couldn't start speech recognition, so saying \"clip that\" won't work for now "
                              "(the 🎬 Clip that button still does). Trying again in %d s", RETRY_WHISPER_SECONDS)
            await asyncio.sleep(RETRY_WHISPER_SECONDS)

    async def _check_speech(self, whisper: trigger.Transcriber, executor: ThreadPoolExecutor) -> None:
        """One look at what people have said since the last one."""
        loop = asyncio.get_running_loop()
        for guild_id, buffer in list(self.buffers.items()):
            since = buffer.listening_since
            if since is None or not self.library.voice_trigger(guild_id):
                continue
            tracker = self._trackers.get(guild_id)
            if tracker is None or tracker.since != since:  # Polly started listening again: start over
                tracker = self._trackers[guild_id] = trigger.SpeechTracker(since)
                self._transcripts[guild_id] = trigger.Transcript()
            transcript = self._transcripts[guild_id]
            now = time.monotonic()
            for window in tracker.due(buffer.recent(tracker.oldest(now)), now):
                try:
                    words, seconds = await loop.run_in_executor(executor, check_window, whisper, window)
                except Exception:
                    log.exception("Speech recognition failed on %.1f s of speech", window.end - window.start)
                    continue
                if buffer.listening_since != since or window.user_id in self.library.left_out(guild_id):
                    continue  # meanwhile Polly left or moved, or they used /privacy
                transcript.add(window, words)
                found = trigger.find_trigger(words)
                if found is None:
                    continue
                said_at = window.start + found[1].end
                tracker.heard(window.user_id, said_at + 0.5)
                log.info("Heard \"clip that\" from %s (%.1f s of speech checked in %.2f s, %.1f s after they "
                         "said it)", window.user_id, window.end - window.start, seconds,
                         time.monotonic() - said_at)
                self._background(self.voice_clip(guild_id, window.user_id,
                                                 min(said_at + trigger.AFTER_PHRASE, time.monotonic()),
                                                 window.start + found[0].start))
            transcript.caught_up(tracker.checked_until)

    async def voice_clip(self, guild_id: int, user_id: int, end: float, phrase_from: float) -> None:
        """Someone said "clip that" (from `phrase_from` to just before `end`): save the CLIP_SECONDS before
        `end`, with their voice muted from the phrase on so it isn't in the clip, and tell the call."""
        guild = self.get_guild(guild_id)
        buffer = self.buffers.get(guild_id)
        vc = guild.voice_client if guild else None
        if guild is None or buffer is None or buffer.listening_since is None or vc is None:
            log.info("Heard \"clip that\" but Polly had left voice by then, so no clip")
            return
        start, note = clip_start(end, CLIP_SECONDS, buffer.listening_since)
        streams = buffer.snapshot_by_user()  # now, before any of it is forgotten
        # Measured from when they said it, not when Polly finished checking: long speech is checked in
        # overlapping pieces, so one phrase can be heard twice, seconds apart
        key = (guild_id, user_id)
        repeat = abs(phrase_from - self._said_clip_that.get(key, -1e9)) < VOICE_COOLDOWN_SECONDS
        if not repeat:
            self._said_clip_that[key] = phrase_from
        member = guild.get_member(user_id) or await guild.fetch_member(user_id)
        who = f"{member.name} ({member.id})"
        if repeat:
            activity.polly(guild, f"{who} said “clip that” again: ignored, they just clipped")
            return
        cut = (user_id, phrase_from)
        with tempfile.TemporaryDirectory() as tmp, self.words_kept(guild, start):
            try:
                async with self._clip_locks.setdefault(guild.id, asyncio.Lock()):  # one clip at a time, in order
                    sound, duration, preview = await self._save_clip(guild, member, buffer, streams, start, end,
                                                                     Path(tmp), cut)
            except LibraryFull as e:
                activity.polly(guild, f"{who} said “clip that” REFUSED: {e}")
                await self.announce(guild, vc.channel, f"Couldn't save that clip. {e}")
                return
            except audio.AudioError:  # nobody said anything but "clip that"
                activity.polly(guild, f"{who} said “clip that”: ignored, nobody said anything else in the last "
                                      f"{end - start:.0f} s")
                return
            except Exception:
                log.exception("Clipping failed")
                activity.polly(guild, f"{who} said “clip that” FAILED: see the error above")
                return
            lines, sentences = await self.words_in_clip(guild, start, end, cut)
            sound, preview = self.name_clip(sound, sentences, preview)
            activity.polly(guild, f"{who} said “clip that” → “{sound.name}” ({duration:.1f} s) in #{vc.channel} "
                                  f"{activity.details(time.monotonic() - end, vc.channel)}")
            news = (f"🎬 {member.mention} said “clip that”: the last {end - start:.0f} seconds{note} "
                    f"→ **{sound.name}** ({duration:.1f} s). Its button is on the soundboard. {TRIM_TIP}")
            files, view = await self.clip_post_parts(guild, sound, preview)
            await self.announce(guild, vc.channel, add_captions(news, lines), files, view)
        await self.refresh_panels(guild)


def check_window(whisper: trigger.Transcriber, window: trigger.Window) -> tuple[list[trigger.Word], float]:
    """Turn one person's stretch of speech into text. Returns (the words, seconds taken).
    What people said is never logged; it is kept in memory for a minute for clip captions."""
    started = time.perf_counter()
    samples = trigger.for_whisper(recorder.render(window.streams, window.start, window.end, discord.opus.Decoder))
    words = whisper.transcribe(samples)
    if trigger.find_trigger(words) and window.end - window.start < trigger.RECHECK_SHORTER_THAN:
        # Whisper's hint can make it hear "clip that" in a short unclear sound: check again without the hint
        plain = whisper.transcribe(samples, hint=False)
        if not trigger.nearly_trigger(plain):
            log.info("Ignored a \"clip that\" from %s that wasn't there (%.1f s of sound; heard again "
                     "without the hint, it isn't)", window.user_id, window.end - window.start)
            words = plain  # and the captions get what was really said
        elif not trigger.find_trigger(plain):  # so a false clip can be traced to the looser check
            log.info("The next \"clip that\" from %s was only nearly heard the second time", window.user_id)
    return words, time.perf_counter() - started
