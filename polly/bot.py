"""Polly's Discord side: slash commands, button presses and panel updates."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import os
import re
import shutil
import signal
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import discord
import numpy as np
from discord import app_commands
from discord.ext import voice_recv

from . import activity, audio, panel, picture, player, recorder, trigger
from .library import InvalidName, Library, Sound

log = logging.getLogger(__name__)

MAX_UPLOAD_BYTES = 25 * 1024 * 1024
CLIP_SECONDS = 15  # what 🎬 Clip that saves; /clip can ask for 5 to 60
# Anyone can clip straight after someone else (clips may overlap); clips are saved one at a time, in order
VOICE_COOLDOWN_SECONDS = 3  # one person saying "clip that, clip that!" (or one phrase heard twice) makes one clip
CAPTION_WAIT_SECONDS = 6  # how long a clip's post waits for speech still being turned into text
TRIM_TIP = "Too long? Pick where it starts and ends below. **✏️ Rename** gives it a better name."
MESSAGE_LIMIT = 2000  # Discord's longest message
TRIM_NOTE_ROOM = 150  # kept free in a clip's post for the "✂️ Trimmed to…" line
TRIM_NOTE = "-# ✂️ "

VOICE_CHECK_SECONDS = 30  # how often Polly checks it's still in voice where people are (and still listening)
VOICE_STUCK_CHECKS = 3  # a voice connection still reconnecting after this many checks is given up and joined afresh
TIDY_AFTER_SECONDS = 60  # how long other messages stay below the soundboard before Polly removes them
CLIPS_CHANNEL = "clips"  # Polly posts new clips and sounds in the text channel with this name
SOUNDBOARD_CHANNEL = "soundboard"  # and puts the soundboard there by itself if a server has none yet

LISTENING_NOTICE = (
    "🎙️ Polly is listening in {channel} so you can clip funny moments. It only remembers the last "
    "60 seconds, and nothing is saved unless someone says **“Polly, clip that”** or presses **🎬 Clip that**. "
    "Don't want to be in clips? Type `/privacy`."
)


class Polly(discord.Client):
    def __init__(self, library: Library, sync_commands: bool = True):
        intents = discord.Intents.default()  # guilds and voice states; no message content needed
        super().__init__(intents=intents)
        self.library = library
        self.sync_commands = sync_commands
        self.tree = app_commands.CommandTree(self)
        self._panel_locks: dict[int, asyncio.Lock] = {}
        self._trim_locks: dict[int, asyncio.Lock] = {}  # per sound: quick presses take turns
        self.buffers: dict[int, recorder.VoiceBuffer] = {}  # by server
        self._clip_locks: dict[int, asyncio.Lock] = {}
        self._last_clip: dict[int, tuple[float, str]] = {}  # server -> (when, clip name)
        self._transcripts: dict[int, trigger.Transcript] = {}  # by server: who said what in the last minute
        self._tasks: set[asyncio.Task] = set()
        self._panels_refreshed = False
        self._join_locks: dict[int, asyncio.Lock] = {}
        self.sent_away: set[int] = set()  # guilds where /leave was used: keep_in_voice doesn't rejoin until people move
        self._tidy_warned: set[int] = set()  # servers already told (in the log) that Polly can't delete messages
        self._trackers: dict[int, trigger.SpeechTracker] = {}  # by server: whose speech is checked for "clip that"
        self._said_clip_that: dict[tuple[int, int], float] = {}  # (server, person) -> when their last clipped "clip that" began
        self.clips_channel = CLIPS_CHANNEL
        self.soundboard_channel = SOUNDBOARD_CHANNEL
        self.voice_trigger = os.getenv("POLLY_VOICE_TRIGGER", "on").lower() not in ("off", "0", "false", "no")
        self.tree.on_error = self.on_command_error  # type: ignore[method-assign]
        add_commands(self)

    async def on_command_error(self, interaction: discord.Interaction, error: app_commands.AppCommandError) -> None:
        if isinstance(error, app_commands.CommandNotFound):
            return  # another program using the same bot token (the test clip bot) handles it
        log.error("Command failed", exc_info=error)
        name = interaction.command.name if interaction.command else "?"
        activity.failed(interaction, f"/{name}", str(getattr(error, "original", error)))
        try:
            await say(interaction, "Something went wrong.")
        except discord.HTTPException:
            pass

    async def setup_hook(self) -> None:
        self.add_dynamic_items(panel.PlayButton, panel.TrimButton, panel.TrimAtMenu, panel.RenameButton,
                               panel.BoardRenameButton, panel.DeleteButton, panel.PickMenu)
        self.add_view(panel.StartView())
        if self.sync_commands:
            # Global commands: they don't clash with a test bot's per-server commands
            # (the Gameyplum clip bot shares the owner's test token for now).
            # Only when they changed: Discord makes a bot wait (~40 s) if it re-registers them on every restart
            commands = json.dumps([c.to_dict(self.tree) for c in self.tree.get_commands()], sort_keys=True)
            fingerprint = hashlib.sha256(commands.encode()).hexdigest()
            saved = self.library.data_dir / "commands.sha256"
            if saved.exists() and saved.read_text().strip() == fingerprint:
                log.info("Slash commands unchanged; not registering them again")
            else:
                synced = await self.tree.sync()
                saved.write_text(fingerprint)
                log.info("Registered %d slash commands", len(synced))
        if self.voice_trigger:
            self._background(self.listen_for_clip_that())
        self._background(self.keep_in_voice())
        # "Stop" from macOS (tools/live.py) or Linux: shut down properly, leaving voice first. Ctrl+C already does.
        try:
            asyncio.get_running_loop().add_signal_handler(signal.SIGTERM, lambda: self._background(self.close()))
        except (NotImplementedError, AttributeError):  # Windows has no SIGTERM handlers here
            pass

    async def close(self) -> None:
        """Leave every voice channel before going offline. Otherwise Discord keeps showing Polly in the
        channel for minutes after it has stopped."""
        for vc in list(self.voice_clients):
            try:
                await asyncio.wait_for(vc.disconnect(force=True), timeout=5)
                log.info("Left %s before stopping", vc.channel)
            except Exception as e:
                log.warning("Couldn't leave %s before stopping: %s", vc.channel, e)
        await super().close()

    async def on_ready(self) -> None:
        log.info("Logged in as %s in %d server(s)", self.user, len(self.guilds))
        if not self._panels_refreshed:  # on_ready also runs after reconnects; once is enough
            self._panels_refreshed = True
            for guild in self.guilds:  # so new buttons and wording show up without running /panel again
                try:
                    await self.refresh_panels(guild)
                    await self.set_up_soundboard(guild)
                except discord.HTTPException as e:
                    log.warning("Couldn't update the soundboard in %s: %s", guild.name, e)
                self._background(self.tidy_all(guild))
        for guild in self.guilds:  # people may already be in voice when Polly starts
            self._background(self.follow_people(guild))

    async def on_guild_join(self, guild: discord.Guild) -> None:
        try:
            await self.set_up_soundboard(guild)
        except discord.HTTPException as e:
            log.warning("Couldn't post the soundboard in %s: %s", guild.name, e)

    async def set_up_soundboard(self, guild: discord.Guild) -> None:
        """A server with no soundboard yet gets one in its #soundboard channel, if it has one."""
        if self.library.panels(guild.id):
            return  # it has one already (maybe somewhere else, by /panel): leave it be
        channel = find_text_channel(guild, self.soundboard_channel)
        if channel is None or not can_post(channel):
            return
        await self.post_panel(channel, guild, tidy=True)
        log.info("Posted the soundboard in #%s in %s", channel, guild.name)
        activity.polly(guild, f"posted the soundboard in #{channel} by itself")
        if not channel.permissions_for(guild.me).manage_messages:
            log.warning("Give Polly the Manage Messages permission in #%s (%s) so it can keep it tidy",
                        channel, guild.name)

    # --- keeping the soundboard channel tidy ---

    def _background(self, coro) -> None:
        task = asyncio.create_task(coro)
        self._tasks.add(task)  # keep a reference so it isn't cleaned up before it runs
        task.add_done_callback(self._background_done)

    def _background_done(self, task: asyncio.Task) -> None:
        self._tasks.discard(task)
        if not task.cancelled() and task.exception() is not None:  # otherwise it would vanish without a trace
            log.error("Background task %s failed", task.get_coro().__qualname__, exc_info=task.exception())

    async def on_message(self, message: discord.Message) -> None:
        if message.guild is None or not self.library.is_tidy(message.channel.id):
            return
        if self.user and message.author.id == self.user.id and message.type == discord.MessageType.default:
            return  # Polly's own messages here are soundboard pages (it posts nothing else in this channel)
        self._background(self._tidy_later(message))

    async def _tidy_later(self, message: discord.Message) -> None:
        await asyncio.sleep(TIDY_AFTER_SECONDS)
        await self._tidy(message)

    async def _tidy(self, message: discord.Message) -> None:
        if self.library.is_panel_message(message.id) or message.pinned:
            return
        try:
            await message.delete()
        except discord.NotFound:
            pass
        except discord.Forbidden:
            guild = message.guild
            if guild and guild.id not in self._tidy_warned:
                self._tidy_warned.add(guild.id)
                log.warning("Can't tidy the soundboard channel in %s: give Polly the Manage Messages permission",
                            guild.name)

    async def tidy_all(self, guild: discord.Guild) -> None:
        """Remove what was posted below the soundboard while Polly was off (never anything older)."""
        for channel_id in {p.channel_id for p in self.library.panels(guild.id)}:
            channel = guild.get_channel(channel_id)
            start = self.library.start_message(channel_id)
            if not self.library.is_tidy(channel_id) or start is None or not isinstance(channel, discord.TextChannel):
                continue
            try:
                async for message in channel.history(limit=200, after=discord.Object(start)):
                    await self._tidy(message)
            except discord.HTTPException as e:
                log.warning("Couldn't tidy #%s: %s", channel, e)

    def updates_channel(self, guild: discord.Guild, voice_channel=None):
        """Where Polly posts its news (new clips, new sounds, "I'm listening"): the #clips text channel,
        or, if the server has none Polly can post in, the voice channel's own chat."""
        channel = find_text_channel(guild, self.clips_channel)
        return channel if channel is not None and can_post(channel) else voice_channel

    async def announce(self, guild: discord.Guild, voice_channel, text: str,
                       files: list[discord.File] | None = None, view: discord.ui.View | None = None):
        """Post news in #clips (or the voice channel's chat). The channel it went to, or None if it failed."""
        channel = self.updates_channel(guild, voice_channel)
        if channel is None:
            return None
        try:
            await channel.send(text, **({"files": files} if files else {}), **({"view": view} if view else {}))
            return channel
        except (discord.HTTPException, AttributeError) as e:
            log.info("Couldn't post in %s: %s", channel, e)
            return None

    async def on_interaction(self, interaction: discord.Interaction) -> None:
        # Every button press and command that reaches Polly, so "nothing happened" can be told apart from "never arrived"
        data = interaction.data or {}
        what = data.get("custom_id") or (f"/{data['name']}" if "name" in data else interaction.type.name)
        log.info("Received %s from %s", what, interaction.user)

    async def on_voice_state_update(self, member: discord.Member, before, after) -> None:
        if self.user and member.id == self.user.id:
            if after.channel is None:
                buffer = self.buffers.pop(member.guild.id, None)
                if buffer is not None:
                    buffer.stop()  # Polly left: forget what it heard
            # Polly's own comings and goings (often discord.py reconnecting after a network blip) are left to
            # keep_in_voice: joining from here raced that reconnect, and both failed (2026-12-12)
            return
        if before.channel == after.channel:
            return  # muting, deafening, streaming…: nothing to do
        self.sent_away.discard(member.guild.id)
        await self.follow_people(member.guild)

    async def follow_people(self, guild: discord.Guild) -> None:
        """Leave a channel everyone has left; with auto-join on, join (or move to) where people are."""
        lock = self._join_locks.setdefault(guild.id, asyncio.Lock())
        async with lock:  # several people joining at once must not start several joins
            vc = guild.voice_client
            if vc is not None and player.only_bots_left(vc.channel):
                log.info("Everyone left %s; leaving too", vc.channel)
                activity.polly(guild, f"left #{vc.channel} because everyone else left")
                await vc.disconnect(force=False)
                vc = None
            if not self.library.auto_join(guild.id) or (vc is not None and vc.is_connected()):
                return
            channel = player.busiest_channel(guild)
            if channel is None:
                return
            try:
                vc = await player.join_channel(channel)
            except player.JoinError as e:
                log.warning("Auto-join of %s failed: %s", channel, e)
                return
            activity.polly(guild, f"joined #{channel} by itself because people are there")
            self.start_listening(vc)

    async def keep_in_voice(self) -> None:
        """Every so often, make sure Polly is in voice where people are, and listening.

        Polly otherwise only reacts to people joining or leaving. If its voice connection drops and
        discord.py can't reconnect, nobody moves, so nothing would bring it back.
        """
        await self.wait_until_ready()
        stuck: dict[int, int] = {}  # guild id → checks in a row the voice connection was still reconnecting
        while not self.is_closed():
            await asyncio.sleep(VOICE_CHECK_SECONDS)
            for guild in self.guilds:
                try:
                    await self.check_voice(guild, stuck)
                except Exception:
                    log.exception("Checking voice in %s failed", guild.name)

    async def check_voice(self, guild: discord.Guild, stuck: dict[int, int]) -> None:
        """One look at one server for keep_in_voice."""
        vc = guild.voice_client
        if vc is not None and not vc.is_connected():
            stuck[guild.id] = stuck.get(guild.id, 0) + 1
            if stuck[guild.id] < VOICE_STUCK_CHECKS:
                return  # discord.py is probably still reconnecting: give it time
            log.info("Voice in %s has been reconnecting for too long; joining afresh", guild.name)
            await vc.disconnect(force=True)
        stuck.pop(guild.id, None)
        vc = guild.voice_client
        if vc is not None and vc.is_connected():
            if self.start_listening(vc):
                log.info("Listening again in %s after its voice connection came back", vc.channel)
            if player.only_bots_left(vc.channel):
                await self.follow_people(guild)
        elif (self.library.auto_join(guild.id) and guild.id not in self.sent_away
              and player.busiest_channel(guild) is not None):
            log.info("Not in voice in %s although people are there; joining again", guild.name)
            await self.follow_people(guild)

    # --- playing ---

    async def play_sound(self, interaction: discord.Interaction, sound: Sound, via: str) -> bool:
        """Play a sound for the person who asked. True if it's playing."""
        assert isinstance(interaction.user, discord.Member)
        action = f"play “{sound.name}” ({via})"
        path = self.library.sound_path(sound.guild_id, sound.id)
        if not path.exists():
            activity.failed(interaction, action, "sound file missing")
            await say(interaction, f"The file for “{sound.name}” is missing.")
            return False
        # Acknowledge at the same time as playing, so the sound doesn't wait for a round trip to Discord. It can't
        # be left until afterwards: joining voice can take longer than the 3 s Discord waits for an answer.
        acknowledging = asyncio.create_task(acknowledge(interaction))
        try:
            try:
                vc = await player.play(interaction.user, path)
            finally:  # the messages below need to know whether it's been acknowledged
                (problem,) = await asyncio.gather(acknowledging, return_exceptions=True)
                if problem is not None:
                    log.warning("Couldn't acknowledge %s: %r", action, problem)
        except player.PlayError as e:
            await refuse(interaction, action, str(e))
            return False
        except player.JoinError as e:
            activity.failed(interaction, action, f"couldn't join voice: {e}")
            await say(interaction, str(e))
            return False
        self.start_listening(vc)
        self.library.count_play(sound.id)
        channel = interaction.user.voice.channel if interaction.user.voice else None
        activity.record(interaction, f"{action} in #{channel}")
        return True

    async def play_button_pressed(self, interaction: discord.Interaction, sound_id: int) -> None:
        sound = self.library.get(interaction.guild_id or 0, sound_id)
        if sound is None:
            await refuse(interaction, f"play sound #{sound_id} (button)", "That sound was deleted.")
            return
        try:
            await self.play_sound(interaction, sound, via="button")
        except Exception as e:
            activity.failed(interaction, f"play “{sound.name}” (button)", str(e))
            raise

    # --- listening and clipping ---

    def start_listening(self, vc: discord.VoiceClient) -> bool:
        """Keep the last 60 s of the channel's audio, if not doing so already. True if it just started."""
        if not isinstance(vc, voice_recv.VoiceRecvClient):
            return False
        guild = vc.guild
        self.sent_away.discard(guild.id)  # it's in voice again, so if it drops, bring it back
        if vc.is_listening():
            if guild.id in self.buffers:
                return False
            vc.stop_listening()  # its buffer was dropped (Discord briefly reported Polly as gone): start over
        buffer = self.buffers.setdefault(guild.id, recorder.VoiceBuffer())
        buffer.leave_out(self.library.left_out(guild.id))
        recorder.listen(vc, buffer)
        activity.polly(guild, f"started listening in #{vc.channel}")
        self._background(self.announce(guild, vc.channel, LISTENING_NOTICE.format(channel=vc.channel.mention)))
        return True

    async def clip(self, interaction: discord.Interaction, seconds: int, via: str) -> None:
        """Save the last `seconds` of the call as a new sound."""
        guild, member = interaction.guild, interaction.user
        assert guild is not None and isinstance(member, discord.Member)
        action = f"clip the last {seconds} s ({via})"
        vc = guild.voice_client
        if not (isinstance(vc, voice_recv.VoiceRecvClient) and vc.is_connected()):
            await self.join(interaction, action)  # nothing heard yet, so nothing to clip
            return
        if self.start_listening(vc):  # in voice but had stopped listening (e.g. after an error)
            await refuse(interaction, action, "I've only just started listening, so there's nothing to clip yet. "
                                              "Press 🎬 Clip that again after the next funny moment.")
            return
        end = time.monotonic()  # the moment they pressed, even if another clip is still being saved
        await interaction.response.defer(ephemeral=True, thinking=True)  # private: keeps the soundboard tidy
        if await self._make_clip(interaction, vc, seconds, end, action):
            await self.refresh_panels(guild)

    async def _save_clip(self, guild: discord.Guild, member: discord.abc.User, start: float, end: float,
                         folder: Path, cut: tuple[int, float] | None = None) -> tuple[Sound, float, Path]:
        """Save the call's audio between two moments as a new sound, plus an MP3 preview in `folder`.
        `cut` (person, moment) mutes that person from then on: their "clip that".
        Raises audio.AudioError if nobody said anything then."""
        lib = self.library
        buffer = self.buffers[guild.id]
        streams = buffer.snapshot_by_user()
        sound = lib.reserve(guild.id, lib.next_clip_name(guild.id), member.id)
        preview = folder / f"{sound.name}.mp3"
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

    async def _make_clip(self, interaction: discord.Interaction, vc, seconds: int, end: float, action: str) -> bool:
        """Save the clip and post it. False if there was nothing new to clip."""
        guild, member = interaction.guild, interaction.user
        assert guild is not None
        with tempfile.TemporaryDirectory() as tmp:
            try:
                async with self._clip_locks.setdefault(guild.id, asyncio.Lock()):  # one clip at a time, in order
                    buffer = self.buffers.get(guild.id)
                    if buffer is None:
                        await refuse(interaction, action, "I've just left voice, so there's nothing to clip.")
                        return False
                    start, note = clip_start(end, seconds, buffer.listening_since)
                    sound, duration, preview = await self._save_clip(guild, member, start, end, Path(tmp))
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
            activity.record(interaction, f"{action} → “{sound.name}” ({duration:.1f} s) in #{vc.channel}")
            news = (f"🎬 {member.mention} clipped the last {end - start:.0f} seconds{note} → "
                    f"**{sound.name}** ({duration:.1f} s). Its button is on the soundboard. {TRIM_TIP}")
            files, view = await self.clip_post_parts(guild, sound, preview)
            posted_in = await self.announce(guild, vc.channel, await self.with_captions(guild, news, start, end),
                                            files, view)
            tips = "Give it a name with **✏️ Rename** under its post. Too long? Use the trim buttons there too."
            if posted_in is not None:
                await interaction.followup.send(f"🎬 Saved **{sound.name}** ({duration:.1f} s), posted in "
                                                f"{posted_in.mention}. {tips}", ephemeral=True)
            else:
                files, view = await self.clip_post_parts(guild, sound, preview)
                await interaction.followup.send(f"🎬 Saved **{sound.name}** ({duration:.1f} s). {TRIM_TIP}",
                                                files=files, view=view, ephemeral=True)
        return True

    # --- "Polly, clip that" ---

    async def listen_for_clip_that(self) -> None:
        """Runs as long as Polly does: checks what people say for "clip that", one stretch of speech at a time."""
        loop = asyncio.get_running_loop()
        whisper = trigger.Transcriber()
        executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="whisper")  # Whisper likes one thread
        try:
            await loop.run_in_executor(executor, whisper.load)
        except Exception:
            log.exception("Couldn't start speech recognition, so saying \"clip that\" won't work "
                          "(the 🎬 Clip that button still does)")
            return
        while not self.is_closed():
            await asyncio.sleep(0.2)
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
        with tempfile.TemporaryDirectory() as tmp:
            try:
                async with self._clip_locks.setdefault(guild.id, asyncio.Lock()):  # one clip at a time, in order
                    if self.buffers.get(guild_id) is not buffer:
                        log.info("Heard \"clip that\" but Polly had left voice by then, so no clip")
                        return
                    start, note = clip_start(end, CLIP_SECONDS, buffer.listening_since)
                    cut = (user_id, phrase_from)
                    sound, duration, preview = await self._save_clip(guild, member, start, end, Path(tmp), cut)
            except audio.AudioError:  # nobody said anything but "clip that"
                activity.polly(guild, f"{who} said “clip that”: ignored, nobody said anything else in the last "
                                      f"{end - start:.0f} s")
                return
            except Exception:
                log.exception("Clipping failed")
                activity.polly(guild, f"{who} said “clip that” FAILED: see the error above")
                return
            activity.polly(guild, f"{who} said “clip that” → “{sound.name}” ({duration:.1f} s) in #{vc.channel}")
            news = (f"🎬 {member.mention} said “clip that”: the last {end - start:.0f} seconds{note} "
                    f"→ **{sound.name}** ({duration:.1f} s). Its button is on the soundboard. {TRIM_TIP}")
            files, view = await self.clip_post_parts(guild, sound, preview)
            await self.announce(guild, vc.channel, await self.with_captions(guild, news, start, end, cut),
                                files, view)
        await self.refresh_panels(guild)

    async def with_captions(self, guild: discord.Guild, news: str, start: float, end: float,
                            cut: tuple[int, float] | None = None) -> str:
        """The clip's news plus who said what in it, once the speech in it has been turned into text.
        Just the news if Polly isn't listening for "clip that" here (then nobody's speech is turned into text)."""
        buffer, tracker = self.buffers.get(guild.id), self._trackers.get(guild.id)
        transcript = self._transcripts.get(guild.id)
        if buffer is None or tracker is None or transcript is None or tracker.since != buffer.listening_since:
            return news
        last_spoke: dict[int, float] = {}
        for user_id, streams in buffer.recent(start).items():
            spoke = [p.arrival for s in streams for p in s if p.arrival <= end and p.opus != recorder.OPUS_SILENCE]
            if spoke:
                last_spoke[user_id] = max(spoke)
        deadline = time.monotonic() + CAPTION_WAIT_SECONDS
        while time.monotonic() < deadline and any(
                transcript.done_until.get(u, float("-inf")) < t for u, t in last_spoke.items()):
            await asyncio.sleep(0.2)
        names = {}
        for user_id, _ in (lines := transcript.lines(start, end, self.library.left_out(guild.id), cut)):
            if user_id not in names:
                member = guild.get_member(user_id)
                names[user_id] = discord.utils.escape_markdown(member.display_name) if member else "Someone"
        return add_captions(news, [(names[u], text) for u, text in lines])

    async def join(self, interaction: discord.Interaction, action: str) -> None:
        """Bring Polly into the member's voice channel and start listening."""
        assert isinstance(interaction.user, discord.Member)
        if interaction.user.voice is None or interaction.user.voice.channel is None:
            await refuse(interaction, action, "Join a voice channel first, then try again.")
            return
        await interaction.response.defer(ephemeral=True, thinking=True)  # joining can take a while
        try:
            vc = await player.connect(interaction.user)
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

    async def trim(self, interaction: discord.Interaction, sound: Sound, cut_start: float, cut_end: float) -> None:
        """Cut seconds off a sound's start and end, always measured on its untrimmed version."""
        action = f"trim “{sound.name}” (cut {cut_start:g} s from the start, {cut_end:g} s from the end)"
        await interaction.response.defer(ephemeral=True, thinking=True)
        with tempfile.TemporaryDirectory() as tmp:
            preview = Path(tmp) / f"{sound.name}.mp3"
            try:
                async with self.trim_lock(sound.id):
                    duration, whole = await self._apply_trim(sound, cut_start, cut_end, preview)
            except audio.AudioError as e:
                activity.refused(interaction, action, str(e))
                await interaction.followup.send(f"Couldn't trim **{sound.name}**: {e}", ephemeral=True)
                return
            except Exception:
                log.exception("Trimming failed")
                activity.failed(interaction, action, "see the error above")
                await interaction.followup.send(f"Something went wrong trimming **{sound.name}**.", ephemeral=True)
                return
            activity.record(interaction, f"{action} → {duration:.1f} s")
            undone = cut_start == 0 and cut_end == 0
            await interaction.followup.send(
                (f"↩️ **{sound.name}** is back to its whole length ({whole:.1f} s)." if undone else
                 f"✂️ Trimmed **{sound.name}**: now {duration:.1f} s (untrimmed it's {whole:.1f} s). "
                 f"Listen below. Not right? Run `/trim` again: it always starts from the whole sound, "
                 f"and `cut_start:0 cut_end:0` undoes it."),
                file=discord.File(preview), ephemeral=True)

    async def _apply_trim(self, sound: Sound, cut_start: float, cut_end: float, preview: Path) -> tuple[float, float]:
        """Cut the sound from its untrimmed version and remember the cuts. Returns (new length, untrimmed length).
        Call it holding the sound's trim lock."""
        lib = self.library
        duration, whole = await asyncio.to_thread(
            trim_sound, lib.sound_path(sound.guild_id, sound.id), lib.original_path(sound.guild_id, sound.id),
            cut_start, cut_end, preview)
        lib.finish(sound.id, duration)
        lib.set_cuts(sound.id, cut_start, cut_end)
        return duration, whole

    def trim_lock(self, sound_id: int) -> asyncio.Lock:
        """Trims of one sound take turns, so quick presses each build on the one before."""
        return self._trim_locks.setdefault(sound_id, asyncio.Lock())

    async def clip_post_parts(self, guild: discord.Guild, sound: Sound, preview: Path,
                              cuts: tuple[float, float] = (0.0, 0.0)) -> tuple[list[discord.File], discord.ui.View]:
        """What goes on a clip's post: its MP3 and its picture (drawn next to the MP3), and its trim controls."""
        lib = self.library
        original = lib.original_path(guild.id, sound.id)
        source = original if original.exists() else lib.sound_path(guild.id, sound.id)
        voices = picture.load_voices(lib.voices_path(guild.id, sound.id))
        names = {}
        for user_id, _ in voices[1] if voices else []:
            member = guild.get_member(user_id)
            names[user_id] = member.display_name if member else "someone"
        image = preview.with_suffix(".png")
        whole = await asyncio.to_thread(draw_clip_picture, image, sound.name, source, voices, names, cuts)
        return [discord.File(preview), discord.File(image)], panel.clip_buttons(sound.id, whole, cuts)

    async def trim_button_pressed(self, interaction: discord.Interaction, sound_id: int, edge: str,
                                  seconds: float) -> None:
        """A ¼ s nudge button (or Undo trim) on a clip's post."""
        label = "undo trim" if edge == "undo" else panel.trim_label(edge, round(seconds * 100))

        def move(cuts: tuple[float, float], whole: float) -> tuple[float, float] | str:
            new = panel.moved_cuts(cuts, edge, seconds)
            if new != cuts:
                return new
            return ("It's already the whole clip." if edge == "undo" else
                    f"The {edge} can't move any further that way: it's at the "
                    f"{'beginning' if edge == 'start' else 'end'} of the whole clip.")
        await self.retrim_post(interaction, sound_id, f"{label} button", move)

    async def trim_menu_chosen(self, interaction: discord.Interaction, sound_id: int, edge: str, at: float) -> None:
        """A time picked in the "Starts at" or "Ends at" menu on a clip's post."""
        def move(cuts: tuple[float, float], whole: float) -> tuple[float, float] | str:
            new = (round(at, 2), cuts[1]) if edge == "start" else (cuts[0], round(max(0.0, whole - at), 2))
            if whole - new[0] - new[1] < 0.2:
                return (f"That's after where it ends ({panel.seconds_label(whole - cuts[1])}): move the end first."
                        if edge == "start" else
                        f"That's before where it starts ({panel.seconds_label(cuts[0])}): move the start first.")
            return new
        await self.retrim_post(interaction, sound_id, f"{edge} at {at:g} s menu", move)

    async def retrim_post(self, interaction: discord.Interaction, sound_id: int, what: str, move) -> None:
        """Trim a clip from its post: `move(cuts, whole length)` gives the new cuts, or why not.
        Then put the new sound, picture and controls on the post."""
        sound = self.library.get(interaction.guild_id or 0, sound_id)
        if sound is None or interaction.guild is None:
            await say(interaction, "That sound has been deleted.")
            return
        action = f"trim “{sound.name}” ({what})"
        await interaction.response.defer()  # Polly will update this post
        async with self.trim_lock(sound_id):  # quick presses take turns, each building on the last
            lib = self.library
            original = lib.original_path(sound.guild_id, sound.id)
            whole = audio.wav_seconds(original if original.exists() else lib.sound_path(sound.guild_id, sound.id))
            cuts = lib.cuts(sound_id)
            new = move(cuts, whole)
            if isinstance(new, str):
                await refuse(interaction, action, new)
                return
            with tempfile.TemporaryDirectory() as tmp:
                preview = Path(tmp) / f"{sound.name}.mp3"
                try:
                    duration, whole = await self._apply_trim(sound, *new, preview)
                    files, view = await self.clip_post_parts(interaction.guild, sound, preview, new)
                except audio.AudioError:
                    await refuse(interaction, action, f"That would leave almost nothing of **{sound.name}**.")
                    return
                except Exception:
                    log.exception("Trimming failed")
                    activity.failed(interaction, action, "see the error above")
                    await say(interaction, f"Something went wrong trimming **{sound.name}**.")
                    return
                activity.record(interaction, f"{action} → {duration:.1f} s (cut {new[0]:g} s / {new[1]:g} s)")
                note = None if new == (0, 0) else (
                    f"Trimmed to {duration:.1f} s: {new[0]:g} s cut off the start and {new[1]:g} s off the end "
                    f"of the whole {whole:.1f} s. Play the sound above to hear it.")
                content = with_trim_note(interaction.message.content if interaction.message else "", note)
                try:
                    await interaction.edit_original_response(content=content, attachments=files, view=view)
                except discord.HTTPException as e:
                    log.info("Couldn't update the clip's post: %s", e)
                    await interaction.followup.send(f"✂️ **{sound.name}** is now {duration:.1f} s.",
                                                    file=discord.File(preview), ephemeral=True)

    # --- renaming ---

    async def rename_sound(self, interaction: discord.Interaction, sound: Sound, new_name: str) -> str | None:
        """Rename a sound and update the soundboard. The new name, or None if refused (the person is told why)."""
        action = f"rename “{sound.name}” → “{new_name}”"
        try:
            new_name = self.library.rename(sound.guild_id, sound.id, new_name)
        except InvalidName as e:
            await refuse(interaction, action, f"{e} Try another name.")
            return None
        activity.record(interaction, action)
        return new_name

    async def rename_button_pressed(self, interaction: discord.Interaction, sound_id: int, from_post: bool = True) -> None:
        """✏️ Rename on a clip's post or in the Edit sounds list: open the form with the current name filled in."""
        sound = self.library.get(interaction.guild_id or 0, sound_id)
        if sound is None:
            await say(interaction, "That sound has been deleted.")
            return
        await interaction.response.send_modal(panel.RenameForm(sound_id, sound.name, from_post))

    async def rename_from_list(self, interaction: discord.Interaction, sound_id: int, new_name: str) -> None:
        """The rename form from the Edit sounds list was sent: rename, show the sound again, update the soundboard."""
        sound = self.library.get(interaction.guild_id or 0, sound_id)
        if sound is None or interaction.guild is None:
            await say(interaction, "That sound has been deleted.")
            return
        old = sound.name
        if " ".join(new_name.split()) == old:
            await interaction.response.defer()  # nothing changed
            return
        renamed = await self.rename_sound(interaction, sound, new_name)
        if renamed is None:
            return
        sound = self.library.get(sound.guild_id, sound_id) or sound
        text, view = panel.sound_card(sound)
        await interaction.response.edit_message(content=f"✏️ Renamed **{old}** to **{renamed}**.\n{text}", view=view)
        await self.refresh_panels(interaction.guild)
        for post in await self.clip_posts(interaction.guild, sound_id):  # its post in #clips shows the new name too
            try:
                await post.edit(content=post.content.replace(f"**{old}**", f"**{renamed}**", 1))
            except discord.HTTPException as e:
                log.info("Couldn't put the new name on the clip's post: %s", e)

    # --- the Edit sounds list and deleting ---

    async def edit_sounds_pressed(self, interaction: discord.Interaction) -> None:
        """✏️ Edit sounds (or ↩️ Back to the list): a private list of every sound to pick from."""
        text, view = panel.pick_list(self.library.sounds(interaction.guild_id or 0))
        if is_private(interaction.message):  # "Back to the list": show it in the same private message
            await interaction.response.edit_message(content=text, view=view)
        else:
            activity.record(interaction, "opened Edit sounds")
            await interaction.response.send_message(text, view=view, ephemeral=True)  # type: ignore[arg-type]

    async def sound_picked(self, interaction: discord.Interaction, sound_id: int) -> None:
        sound = self.library.get(interaction.guild_id or 0, sound_id)
        if sound is None:
            text, view = panel.pick_list(self.library.sounds(interaction.guild_id or 0))
            await interaction.response.edit_message(content="That sound was deleted.\n" + text, view=view)
            return
        text, view = panel.sound_card(sound)
        await interaction.response.edit_message(content=text, view=view)

    async def delete_button_pressed(self, interaction: discord.Interaction, sound_id: int, step: str) -> None:
        """🗑️ Delete: ask first ("ask"), then delete ("yes") or not ("no")."""
        sound = self.library.get(interaction.guild_id or 0, sound_id)
        if sound is None:
            if is_private(interaction.message):
                await interaction.response.edit_message(content="That sound was already deleted.", view=None)
            else:
                await say(interaction, "That sound was already deleted.")
            return
        action = f"delete “{sound.name}” ({sound.duration:.1f} s, played {sound.plays}×)"
        if not may_delete(interaction.user, sound):
            await refuse(interaction, action,
                         "Only the person who added it, or someone who can manage the server, can delete it.")
            return
        if step == "ask":
            question = f"Delete **{sound.name}** for everyone? Its soundboard button goes too. This can't be undone."
            if is_private(interaction.message):
                await interaction.response.edit_message(content=question, view=panel.confirm_delete(sound_id))
            else:
                await interaction.response.send_message(question, view=panel.confirm_delete(sound_id), ephemeral=True)
        elif step == "no":
            await interaction.response.edit_message(content=f"Kept **{sound.name}**.", view=None)
        else:
            await interaction.response.edit_message(content=f"🗑️ Deleted **{sound.name}**.", view=None)
            await self.delete_sound(interaction, sound, action)

    async def delete_sound(self, interaction: discord.Interaction, sound: Sound, action: str) -> None:
        """Delete a sound (the person may), then update the soundboard and its post in #clips."""
        guild = interaction.guild
        posts = await self.clip_posts(guild, sound.id) if guild else []  # find them while the sound still exists
        self.library.delete(sound.guild_id, sound.id)
        activity.record(interaction, action)
        if guild is None:
            return
        await self.refresh_panels(guild)
        for post in posts:  # no buttons left that would only say "deleted"
            try:
                await post.edit(content=f"🗑️ **{sound.name}** was deleted by {interaction.user.mention}.",
                                attachments=[], view=None, allowed_mentions=discord.AllowedMentions.none())
            except discord.HTTPException as e:
                log.info("Couldn't update the deleted clip's post: %s", e)

    async def clip_posts(self, guild: discord.Guild, sound_id: int) -> list[discord.Message]:
        """Polly's posts in #clips with this sound's buttons (normally one), among the latest 500 messages."""
        channel = self.updates_channel(guild)
        if channel is None or self.user is None:
            return []
        wanted = panel.RENAME_ID.format(sound_id=sound_id)
        found = []
        try:
            async for message in channel.history(limit=500):
                if message.author.id == self.user.id and any(
                        getattr(item, "custom_id", None) == wanted
                        for row in message.components for item in getattr(row, "children", [])):
                    found.append(message)
        except discord.HTTPException as e:
            log.info("Couldn't look through #%s: %s", channel, e)
        return found

    async def rename_from_post(self, interaction: discord.Interaction, sound_id: int, new_name: str) -> None:
        """The rename form was sent: rename the sound, then put the new name on the post and the soundboard."""
        sound = self.library.get(interaction.guild_id or 0, sound_id)
        if sound is None or interaction.guild is None:
            await say(interaction, "That sound has been deleted.")
            return
        old = sound.name
        if " ".join(new_name.split()) == old:
            await interaction.response.defer()  # nothing changed
            return
        renamed = await self.rename_sound(interaction, sound, new_name)
        if renamed is None:
            return
        await interaction.response.defer()  # Polly will update this post
        sound = self.library.get(sound.guild_id, sound_id) or sound
        message = interaction.message
        if message is not None:
            with tempfile.TemporaryDirectory() as tmp:
                preview = Path(tmp) / f"{renamed}.mp3"
                try:
                    async with self.trim_lock(sound_id):
                        samples = await asyncio.to_thread(audio.decode, self.library.sound_path(sound.guild_id, sound_id))
                        await asyncio.to_thread(audio.write_mp3, preview, samples)
                        files, view = await self.clip_post_parts(interaction.guild, sound, preview,
                                                                 self.library.cuts(sound_id))
                    content = message.content.replace(f"**{old}**", f"**{renamed}**", 1)
                    await interaction.edit_original_response(content=content, attachments=files, view=view)
                except Exception as e:  # the rename itself worked: just say so
                    log.info("Couldn't update the clip's post after renaming: %s", e)
        await interaction.followup.send(f"✏️ Renamed **{old}** to **{renamed}**. Its soundboard button has the new name.",
                                        ephemeral=True)
        await self.refresh_panels(interaction.guild)

    # --- panels ---

    async def refresh_panels(self, guild: discord.Guild) -> None:
        """Bring every panel in this server up to date with the sound list."""
        lock = self._panel_locks.setdefault(guild.id, asyncio.Lock())
        async with lock:
            sound_pages = panel.pages(self.library.sounds(guild.id))
            by_channel: dict[int, list] = {}
            for p in self.library.panels(guild.id):
                by_channel.setdefault(p.channel_id, []).append(p)
            for channel_id, existing in by_channel.items():
                channel = guild.get_channel(channel_id)
                if not isinstance(channel, discord.abc.Messageable):
                    for p in existing:
                        self.library.remove_panel(p.message_id)
                    continue
                await self._update_channel(channel, existing, sound_pages)

    async def post_panel(self, channel: discord.abc.Messageable, guild: discord.Guild, tidy: bool = True) -> None:
        """Post a fresh soundboard at the bottom of this channel, replacing any older one there."""
        lock = self._panel_locks.setdefault(guild.id, asyncio.Lock())
        self.library.set_tidy(guild.id, channel.id, tidy)  # type: ignore[attr-defined]
        async with lock:
            for old in self.library.panels(guild.id):
                if old.channel_id == channel.id:  # type: ignore[attr-defined]
                    self.library.remove_panel(old.message_id)
                    try:
                        await channel.get_partial_message(old.message_id).delete()  # type: ignore[attr-defined]
                    except discord.HTTPException:
                        pass
            start = await channel.send(panel.start_text(tidy), view=panel.StartView())
            self.library.add_panel(guild.id, channel.id, start.id, panel.CONTROLS_PAGE)  # type: ignore[attr-defined]
            sound_pages = panel.pages(self.library.sounds(guild.id))
            await self._update_channel(channel, [], sound_pages, guild_id=guild.id)

    async def _update_channel(self, channel, existing, sound_pages, guild_id: int | None = None) -> None:
        guild_id = guild_id or channel.guild.id
        for start in [p for p in existing if p.page == panel.CONTROLS_PAGE]:
            try:  # keep the start message's wording up to date
                await channel.get_partial_message(start.message_id).edit(
                    content=panel.start_text(self.library.is_tidy(channel.id)), view=panel.StartView())
            except discord.NotFound:
                self.library.remove_panel(start.message_id)
        existing = sorted((p for p in existing if p.page >= 0), key=lambda p: p.page)
        for page, page_sounds in enumerate(sound_pages):
            text, view = panel.build(page_sounds, page, len(sound_pages))
            if page < len(existing):
                try:
                    await channel.get_partial_message(existing[page].message_id).edit(content=text, view=view)
                    continue
                except discord.NotFound:  # someone deleted the message: post a new one
                    self.library.remove_panel(existing[page].message_id)
            message = await channel.send(text, view=view)
            self.library.add_panel(guild_id, channel.id, message.id, page)
        for extra in existing[len(sound_pages):]:  # fewer pages than before
            self.library.remove_panel(extra.message_id)
            try:
                await channel.get_partial_message(extra.message_id).delete()
            except discord.NotFound:
                pass

    # --- the start message's buttons ---

    async def add_button_pressed(self, interaction: discord.Interaction) -> None:
        activity.record(interaction, "opened the Add a sound form")
        await interaction.response.send_modal(panel.AddSoundForm())

    async def stop_button_pressed(self, interaction: discord.Interaction) -> None:
        stopped = await player.stop(interaction.guild)  # type: ignore[arg-type]
        activity.record(interaction, "stop (button)" + ("" if stopped else " (nothing was playing)"))
        if stopped:
            await interaction.response.defer()  # the silence says it worked
        else:
            await interaction.response.send_message("Nothing is playing right now.", ephemeral=True)

    async def help_pressed(self, interaction: discord.Interaction) -> None:
        activity.record(interaction, "read the help")
        await interaction.response.send_message(panel.HELP_TEXT, ephemeral=True)

    # --- adding sounds (from /upload or the Add a sound form) ---

    async def add_sound(self, interaction: discord.Interaction, file: discord.Attachment, name: str | None) -> None:
        assert interaction.guild is not None
        lib = self.library
        action = f"upload “{file.filename}” ({file.size / 1_000_000:.1f} MB)"
        if file.size > MAX_UPLOAD_BYTES:
            await refuse(interaction, action, "That file is too big. It can be 25 MB at most.")
            return
        try:
            sound = lib.reserve(interaction.guild.id, name or Path(file.filename).stem.replace("_", " "),
                                interaction.user.id)
        except InvalidName as e:
            await refuse(interaction, action, f"{e} Try again with a different name.")
            return
        try:
            await interaction.response.defer(ephemeral=True, thinking=True)  # private: keeps the soundboard tidy
        except discord.HTTPException:
            lib.delete(interaction.guild.id, sound.id)  # don't leave a half-made sound blocking its name
            raise
        try:
            with tempfile.TemporaryDirectory() as tmp:
                source = Path(tmp) / f"upload{Path(file.filename).suffix}"
                await file.save(source)
                prepared = await asyncio.to_thread(
                    audio.prepare, source, lib.sound_path(interaction.guild.id, sound.id)
                )
        except audio.AudioError as e:
            lib.delete(interaction.guild.id, sound.id)
            activity.refused(interaction, action, str(e))
            await interaction.followup.send(f"Couldn't add “{file.filename}”: {e}")
            return
        except Exception:
            lib.delete(interaction.guild.id, sound.id)
            log.exception("Upload failed")
            activity.failed(interaction, action, "see the error above")
            await interaction.followup.send(f"Something went wrong adding “{file.filename}”.")
            return
        lib.finish(sound.id, prepared.duration)
        activity.record(interaction, f"{action} → added “{sound.name}” ({prepared.duration:.1f} s)")
        await interaction.followup.send(f"🔊 Added **{sound.name}** ({prepared.duration:.1f} s). "
                                        f"Its button is on the soundboard.", ephemeral=True)
        voice = getattr(interaction.user, "voice", None)
        if voice and voice.channel:  # let the people in the call know
            await self.announce(interaction.guild, voice.channel, f"🔊 {interaction.user.mention} added **{sound.name}** to the soundboard.")
        await self.refresh_panels(interaction.guild)


def channel_key(name: str) -> str:
    """A channel name with only its letters, so "#clips", "🎬-clips" and "Clips" all match "clips"."""
    return re.sub(r"[^a-z]", "", name.casefold())


def find_text_channel(guild: discord.Guild, name: str) -> discord.TextChannel | None:
    """The server's text channel called `name` (ignoring case, emoji and dashes), if it has one."""
    for channel in guild.text_channels:  # in the order they're listed in Discord
        if channel_key(channel.name) == name:
            return channel
    return None


def can_post(channel: discord.TextChannel) -> bool:
    me = channel.guild.me
    perms = channel.permissions_for(me)
    return perms.view_channel and perms.send_messages and perms.attach_files


def make_clip(streams: list[tuple[int, list[recorder.Packet]]], start: float, end: float, destination: Path,
              preview: Path, cut: tuple[int, float] | None = None, voices: Path | None = None) -> float:
    """Decode, mix, trim silence and level a clip; save it and an MP3 preview. Returns its length in seconds.
    `cut` (person, moment Whisper says their "clip that" starts) mutes that person from the phrase on.
    `voices`: where to save how loud each person was, for the clip's picture."""
    tracks = render_voices(
        lambda chosen: recorder.render(chosen, start, end, discord.opus.Decoder), streams, start, cut)
    samples = mix(tracks, lambda: recorder.render([], start, end, discord.opus.Decoder))
    bounds = audio.silence_bounds(samples)
    if bounds is None:
        raise audio.AudioError("Nobody said anything.")
    first, last = bounds
    leveled, _ = audio.level(samples[first:last])
    audio.write_wav(destination, leveled)
    audio.write_mp3(preview, leveled)
    if voices is not None:
        talking = [(who, picture.levels(track[first:last])) for who, track in tracks]
        picture.save_voices(voices, [(who, lv) for who, lv in talking if max(lv, default=0) > 0])
    return len(leveled) / audio.SAMPLE_RATE


def render_voices(render, streams: list[tuple[int, list[recorder.Packet]]], start: float,
                  cut: tuple[int, float] | None) -> list[tuple[int, np.ndarray]]:
    """Each person's audio on its own, in the order they appear, with the person in `cut` muted from where
    their "clip that" really starts. Everyone else is kept, even while they say it."""
    by_person: dict[int, list[list[recorder.Packet]]] = {}
    for who, packets in streams:
        by_person.setdefault(who, []).append(packets)
    tracks = []
    for who, packet_lists in by_person.items():
        track = render(packet_lists)
        if cut is not None and who == cut[0]:
            track = audio.mute_from(track, audio.phrase_start(track, cut[1] - start))
        tracks.append((who, track))
    return tracks


def mix(tracks: list[tuple[int, np.ndarray]], silence) -> np.ndarray:
    """Everyone's tracks added together (`silence()` when there are none)."""
    if not tracks:
        return silence()
    return sum((track for _, track in tracks[1:]), tracks[0][1])


def mix_without_phrase(render, streams: list[tuple[int, list[recorder.Packet]]], start: float,
                       cut: tuple[int, float] | None):
    """Everyone's audio mixed, with the person in `cut` muted from where their "clip that" really starts."""
    return mix(render_voices(render, streams, start, cut), lambda: render([]))


def check_window(whisper: trigger.Transcriber, window: trigger.Window) -> tuple[list[trigger.Word], float]:
    """Turn one person's stretch of speech into text. Returns (the words, seconds taken).
    What people said is never logged; it is kept in memory for a minute for clip captions."""
    started = time.perf_counter()
    samples = trigger.for_whisper(recorder.render(window.streams, window.start, window.end, discord.opus.Decoder))
    words = whisper.transcribe(samples)
    if trigger.find_trigger(words) and window.end - window.start < trigger.RECHECK_SHORTER_THAN:
        # Whisper's hint can make it hear "clip that" in a short unclear sound: check again without the hint
        plain = whisper.transcribe(samples, hint=False)
        if not trigger.find_trigger(plain):
            log.info("Ignored a \"clip that\" from %s that wasn't there (%.1f s of sound; heard again "
                     "without the hint, it isn't)", window.user_id, window.end - window.start)
            words = plain  # and the captions get what was really said
    return words, time.perf_counter() - started


def clip_start(end: float, seconds: float, listening_since: float | None) -> tuple[float, str]:
    """Where a clip of the `seconds` before `end` starts, and a note for its post explaining a shorter one."""
    since = end if listening_since is None else listening_since
    if since > end - seconds:
        return since, f" (Polly had only been listening for {end - since:.0f} s)"
    return end - seconds, ""


def add_captions(news: str, lines: list[tuple[str, str]]) -> str:
    """The news, then one `> **Name:** words` line per phrase, cut short to fit in one message."""
    text = news
    for name, words in lines:
        line = f"\n> **{name}:** {words}"
        if len(text) + len(line) > MESSAGE_LIMIT - 4 - TRIM_NOTE_ROOM:
            return text + "\n> …"
        text += line
    return text


def draw_clip_picture(image: Path, title: str, source: Path,
                      voices: tuple[float, list[tuple[int, list[float]]]] | None, names: dict[int, str],
                      cuts: tuple[float, float]) -> float:
    """Draw a sound's picture: a row per person if their levels were saved, else one row from the sound.
    Returns the whole (untrimmed) sound's length."""
    whole = audio.wav_seconds(source)
    if voices is not None and voices[1]:
        step, by_person = voices
        rows = picture.rows_for_picture([(names.get(u, "someone"), lv) for u, lv in by_person])
    else:
        step, rows = picture.STEP, [("", picture.levels(audio.decode(source)))]
    picture.draw(image, title, rows, step, whole, cuts[0], whole - cuts[1])
    return whole


def with_trim_note(content: str, note: str | None) -> str:
    """A clip's post with its "✂️ Trimmed to…" line replaced (or removed, for None)."""
    lines = [line for line in content.split("\n") if not line.startswith(TRIM_NOTE)]
    if note is not None:
        lines.append(TRIM_NOTE + note)
    return "\n".join(lines)[:MESSAGE_LIMIT]


def trim_sound(current: Path, original: Path, cut_start: float, cut_end: float, preview: Path) -> tuple[float, float]:
    """Trim from the untrimmed version (saved the first time). Returns (new length, untrimmed length)."""
    if not original.exists():
        shutil.copyfile(current, original)
    whole = audio.decode(original)
    kept = audio.cut(whole, cut_start, cut_end)
    leveled, _ = audio.level(kept)
    audio.write_wav(current, leveled)
    audio.write_mp3(preview, leveled)
    if cut_start == 0 and cut_end == 0:
        original.unlink()  # back to whole: nothing to remember
    return len(leveled) / audio.SAMPLE_RATE, len(whole) / audio.SAMPLE_RATE


def may_delete(user: discord.abc.User, sound: Sound) -> bool:
    """The person who added a sound, or someone who can manage the server."""
    return sound.added_by == user.id or (isinstance(user, discord.Member) and user.guild_permissions.manage_guild)


def is_private(message: discord.Message | None) -> bool:
    """Whether a button was pressed on a message only this person sees (Polly's private replies)."""
    return message is not None and message.flags.ephemeral


async def refuse(interaction: discord.Interaction, action: str, message: str) -> None:
    """Tell only this person why Polly won't do it, and note it in the activity log."""
    activity.refused(interaction, action, message)
    await say(interaction, message)


async def say(interaction: discord.Interaction, message: str) -> None:
    """Answer only this person, whether or not Polly has already acknowledged the interaction."""
    if interaction.response.is_done():
        await interaction.followup.send(message, ephemeral=True)
    else:
        await interaction.response.send_message(message, ephemeral=True)


async def acknowledge(interaction: discord.Interaction) -> None:
    """Tell Discord Polly is on it. A button shows nothing; a slash command shows "thinking…" only to its sender."""
    if interaction.response.is_done():
        return
    if interaction.type == discord.InteractionType.component:
        await interaction.response.defer()
    else:
        await interaction.response.defer(ephemeral=True, thinking=True)


def add_commands(bot: Polly) -> None:
    tree = bot.tree
    lib = bot.library

    async def sound_names(interaction: discord.Interaction, current: str) -> list[app_commands.Choice[str]]:
        current = current.lower()
        names = [s.name for s in lib.sounds(interaction.guild_id or 0) if current in s.name.lower()]
        return [app_commands.Choice(name=n, value=n) for n in names[:25]]

    async def find_or_say(interaction: discord.Interaction, name: str, action: str) -> Sound | None:
        sound = lib.find(interaction.guild_id or 0, name)
        if sound is None:
            await refuse(interaction, f"{action} “{name}”", f"No sound called “{name}”. `/sounds` lists them.")
        return sound

    @tree.command(description="Add a sound to the soundboard")
    @app_commands.guild_only()
    @app_commands.describe(file="A sound file (mp3, wav, ogg, flac, m4a…), up to 60 seconds",
                           name="The button label (default: the file name)")
    async def upload(interaction: discord.Interaction, file: discord.Attachment, name: str | None = None):
        await bot.add_sound(interaction, file, name)

    @tree.command(name="help", description="How to use Polly, in a few simple steps")
    async def help_command(interaction: discord.Interaction):
        await bot.help_pressed(interaction)

    @tree.command(description="Play a sound in your voice channel")
    @app_commands.guild_only()
    @app_commands.autocomplete(name=sound_names)
    async def play(interaction: discord.Interaction, name: str):
        sound = await find_or_say(interaction, name, "play")
        if sound is None:
            return
        if await bot.play_sound(interaction, sound, via="/play"):
            await interaction.followup.send(f"▶️ {sound.name}", ephemeral=True)

    @tree.command(name="panel", description="Post the soundboard in this channel (replaces an older one here)")
    @app_commands.guild_only()
    @app_commands.describe(keep_clean="Remove anything else posted below the soundboard after a minute (default: yes). "
                                      "Say no if people chat in this channel.")
    async def post_panel(interaction: discord.Interaction, keep_clean: bool = True):
        assert interaction.guild is not None and interaction.channel is not None
        activity.record(interaction, f"/panel in #{interaction.channel}" + (" (kept clean)" if keep_clean else ""))
        tidy_note = (" This channel is now kept clean: anything posted below the soundboard disappears after a "
                     "minute (older messages are left alone). Polly needs the **Manage Messages** permission here "
                     "to remove other people's messages. `/panel keep_clean:False` turns this off."
                     if keep_clean else "")
        await interaction.response.send_message("Posting the soundboard." + tidy_note, ephemeral=True)
        await bot.post_panel(interaction.channel, interaction.guild, tidy=keep_clean)  # type: ignore[arg-type]

    @tree.command(description="List the sounds")
    @app_commands.guild_only()
    async def sounds(interaction: discord.Interaction):
        items = lib.sounds(interaction.guild_id or 0)
        activity.record(interaction, f"/sounds ({len(items)} listed)")
        if not items:
            await interaction.response.send_message("No sounds yet. Add one with `/upload` or the soundboard's **➕ Add a sound** button.", ephemeral=True)
            return
        lines = [f"• {s.name} ({s.duration:.1f} s, played {s.plays}×)" for s in items]
        text = f"**{len(items)} sounds**\n" + "\n".join(lines)
        await interaction.response.send_message(text[:1990], ephemeral=True)

    @tree.command(description="Rename a sound")
    @app_commands.guild_only()
    @app_commands.autocomplete(name=sound_names)
    async def rename(interaction: discord.Interaction, name: str, new_name: str):
        sound = await find_or_say(interaction, name, "rename")
        if sound is None:
            return
        old = sound.name
        new_name = await bot.rename_sound(interaction, sound, new_name)
        if new_name is None:
            return
        await interaction.response.send_message(f"Renamed **{old}** to **{new_name}**.", ephemeral=True)
        await bot.refresh_panels(interaction.guild)  # type: ignore[arg-type]

    @tree.command(description="Delete a sound (the person who added it, or someone who can manage the server)")
    @app_commands.guild_only()
    @app_commands.autocomplete(name=sound_names)
    async def delete(interaction: discord.Interaction, name: str):
        sound = await find_or_say(interaction, name, "delete")
        if sound is None:
            return
        action = f"delete “{sound.name}” ({sound.duration:.1f} s, played {sound.plays}×)"
        if not may_delete(interaction.user, sound):
            await refuse(interaction, action,
                         "Only the person who added it, or someone who can manage the server, can delete it.")
            return
        await interaction.response.send_message(f"🗑️ Deleted **{sound.name}**.", ephemeral=True)
        await bot.delete_sound(interaction, sound, action)

    @tree.command(description="Save the last few seconds of the voice call as a new sound")
    @app_commands.guild_only()
    @app_commands.describe(seconds=f"How many seconds to save (default {CLIP_SECONDS})")
    async def clip(interaction: discord.Interaction, seconds: app_commands.Range[int, 5, 60] = CLIP_SECONDS):
        await bot.clip(interaction, seconds, via="/clip")

    @tree.command(description="Bring Polly into your voice channel, so you can clip funny moments")
    @app_commands.guild_only()
    async def join(interaction: discord.Interaction):
        await bot.join(interaction, "/join")

    @tree.command(description="Cut seconds off the start or end of a sound (always from the whole sound)")
    @app_commands.guild_only()
    @app_commands.autocomplete(name=sound_names)
    @app_commands.describe(cut_start="Seconds to cut off the beginning", cut_end="Seconds to cut off the end")
    async def trim(interaction: discord.Interaction, name: str, cut_start: app_commands.Range[float, 0, 60] = 0.0,
                   cut_end: app_commands.Range[float, 0, 60] = 0.0):
        sound = await find_or_say(interaction, name, "trim")
        if sound is not None:
            await bot.trim(interaction, sound, cut_start, cut_end)

    @tree.command(description="Choose whether your voice can be in clips")
    @app_commands.guild_only()
    @app_commands.describe(clips="Leave you out of clips, or include you again")
    @app_commands.choices(clips=[app_commands.Choice(name="Leave me out of clips", value="out"),
                                 app_commands.Choice(name="Include me in clips", value="in")])
    async def privacy(interaction: discord.Interaction, clips: app_commands.Choice[str]):
        guild_id = interaction.guild_id or 0
        leave_out = clips.value == "out"
        lib.set_left_out(guild_id, interaction.user.id, leave_out)
        if guild_id in bot.buffers:
            bot.buffers[guild_id].leave_out(lib.left_out(guild_id))
        activity.record(interaction, f"/privacy: {clips.name}")
        await interaction.response.send_message(
            "🔇 Done: your voice is left out of clips from now on, and what Polly heard from you is forgotten."
            if leave_out else "🔊 Done: your voice can be in clips again.", ephemeral=True)

    @tree.command(description="Should Polly join voice by itself when people are there?")
    @app_commands.guild_only()
    @app_commands.choices(setting=[app_commands.Choice(name="On: join whenever people are in voice", value="on"),
                                   app_commands.Choice(name="Off: only join when someone plays a sound or clips",
                                                       value="off")])
    async def autojoin(interaction: discord.Interaction, setting: app_commands.Choice[str]):
        guild_id = interaction.guild_id or 0
        lib.set_auto_join(guild_id, setting.value == "on")
        activity.record(interaction, f"/autojoin {setting.value}")
        await interaction.response.send_message(
            "✅ Polly will join voice by itself whenever people are there." if setting.value == "on" else
            "✅ Polly will only join when someone plays a sound or presses 🎬 Clip that.", ephemeral=True)
        if setting.value == "on":
            await bot.follow_people(interaction.guild)  # type: ignore[arg-type]

    @tree.command(description="Should saying “Polly, clip that” in voice make a clip?")
    @app_commands.guild_only()
    @app_commands.choices(setting=[app_commands.Choice(name="On: saying “clip that” makes a clip", value="on"),
                                   app_commands.Choice(name="Off: only the 🎬 Clip that button and /clip", value="off")])
    async def voiceclip(interaction: discord.Interaction, setting: app_commands.Choice[str]):
        lib.set_voice_trigger(interaction.guild_id or 0, setting.value == "on")
        activity.record(interaction, f"/voiceclip {setting.value}")
        await interaction.response.send_message(
            "✅ Saying **“Polly, clip that”** in voice makes a clip." if setting.value == "on" else
            "✅ Saying “clip that” no longer makes a clip. The 🎬 Clip that button and `/clip` still do.",
            ephemeral=True)

    @tree.command(description="Stop the sound that's playing")
    @app_commands.guild_only()
    async def stop(interaction: discord.Interaction):
        stopped = await player.stop(interaction.guild)  # type: ignore[arg-type]
        activity.record(interaction, "/stop" + ("" if stopped else " (nothing was playing)"))
        await interaction.response.send_message("⏹️ Stopped." if stopped else "Nothing is playing.", ephemeral=True)

    @tree.command(description="Make Polly leave the voice channel")
    @app_commands.guild_only()
    async def leave(interaction: discord.Interaction):
        bot.sent_away.add(interaction.guild_id or 0)  # so the voice check leaves it out until people move
        left = await player.leave(interaction.guild)  # type: ignore[arg-type]
        activity.record(interaction, "/leave" + ("" if left else " (wasn't in voice)"))
        back = (" I'll come back by myself the next time someone joins voice (`/autojoin` turns that off)."
                if lib.auto_join(interaction.guild_id or 0) else "")
        await interaction.response.send_message(("👋 Left." + back) if left else "I'm not in a voice channel.",
                                                ephemeral=True)
