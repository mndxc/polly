"""Being in voice: joining where people are, leaving when they've gone, and listening."""

from __future__ import annotations

import asyncio
import logging
import time

import discord
from discord.ext import voice_recv

from . import activity, player, recorder
from .base import PollyBase

log = logging.getLogger(__name__)

VOICE_CHECK_SECONDS = 30  # how often Polly checks it's still in voice where people are (and still listening)
FORGET_EVERY_SECONDS = 1
VOICE_STUCK_CHECKS = 3  # a voice connection still reconnecting after this many checks is given up and joined afresh
NOTICE_START = "🎙️ Polly is listening"  # how Polly recognizes its own notices
LISTENING_NOTICE = (
    NOTICE_START + " in {channel} so you can clip funny moments. It only remembers the last "
    "60 seconds, and nothing is saved unless someone says **“Polly, clip that”** or presses **🎬 Clip that**. "
    "Don't want to be in clips? Type `/privacy`."
)


class Presence(PollyBase):
    """Keeps Polly in the right voice channel."""

    async def on_voice_state_update(self, member: discord.Member, before, after) -> None:
        if self.user and member.id == self.user.id:
            if after.channel is None:
                buffer = self.buffers.pop(member.guild.id, None)
                if buffer is not None:
                    buffer.stop()  # Polly left: forget what it heard
                self._transcripts.pop(member.guild.id, None)
                self._trackers.pop(member.guild.id, None)
                self._background(self.update_notice(member.guild, before.channel))
            elif before.channel is not None and before.channel != after.channel:
                self.forget_call(member.guild)
                self._background(self.update_notice(member.guild, after.channel))
            # Polly's own comings and goings (often discord.py reconnecting after a network blip) are left to
            # keep_in_voice: joining from here raced that reconnect, and both failed (2026-12-12)
            return
        if before.channel == after.channel:
            return  # muting, deafening, streaming…: nothing to do
        self.sent_away.discard(member.guild.id)
        await self.follow_people(member.guild)

    def forget_call(self, guild: discord.Guild) -> None:
        """Polly is moving to another channel: what was said in this one mustn't be clippable there."""
        buffer = self.buffers.get(guild.id)
        if buffer is not None and buffer.listening_since is not None:
            buffer.start()  # empty, and "clip that" starts over too, because listening_since changes
        self._transcripts.pop(guild.id, None)
        self._trackers.pop(guild.id, None)

    async def forget_old(self) -> None:
        """Keep the promise that audio and words are gone after 60 seconds, also when nobody says anything more."""
        while not self.is_closed():
            await asyncio.sleep(FORGET_EVERY_SECONDS)
            try:
                for buffer in list(self.buffers.values()):
                    buffer.forget_old()
                for transcript in list(self._transcripts.values()):
                    transcript.forget_old(time.monotonic())
            except Exception:
                log.exception("Forgetting old audio failed")

    async def bring_to(self, member: discord.Member) -> discord.VoiceClient:
        """Be in the member's voice channel. Takes turns with follow_people: a sound pressed just as Polly was
        joining used to break off that join and start another."""
        vc = player.voice_client(member.guild)
        if vc is not None and vc.is_connected() and member.voice is not None and member.voice.channel == vc.channel:
            return vc  # there already, so the sound doesn't wait for anything
        async with self._join_locks.setdefault(member.guild.id, asyncio.Lock()):
            return await player.connect(member)

    async def follow_people(self, guild: discord.Guild) -> None:
        """Leave a channel everyone has left; with auto-join on, join (or move to) where people are."""
        lock = self._join_locks.setdefault(guild.id, asyncio.Lock())
        async with lock:  # several people joining at once must not start several joins
            vc = player.voice_client(guild)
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
        vc = player.voice_client(guild)
        if vc is not None and not vc.is_connected():
            stuck[guild.id] = stuck.get(guild.id, 0) + 1
            if stuck[guild.id] < VOICE_STUCK_CHECKS:
                return  # discord.py is probably still reconnecting: give it time
            log.info("Voice in %s has been reconnecting for too long; joining afresh", guild.name)
            await vc.disconnect(force=True)
        stuck.pop(guild.id, None)
        vc = player.voice_client(guild)
        if vc is not None and vc.is_connected():
            if self.start_listening(vc):
                log.info("Listening again in %s after its voice connection came back", vc.channel)
            if player.only_bots_left(vc.channel):
                await self.follow_people(guild)
        elif (self.library.auto_join(guild.id) and guild.id not in self.sent_away
              and player.busiest_channel(guild) is not None):
            log.info("Not in voice in %s although people are there; joining again", guild.name)
            await self.follow_people(guild)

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
        self._background(self.update_notice(guild, vc.channel))
        return True

    async def update_notice(self, guild: discord.Guild, voice_channel=None) -> None:
        """Have one notice up while Polly is listening, and none when it isn't, so they don't pile up in #clips."""
        channel = self.updates_channel(guild, voice_channel)
        if channel is None or self.user is None:
            return
        async with self._notice_locks.setdefault(guild.id, asyncio.Lock()):
            try:
                old = [m async for m in channel.history(limit=500)
                       if m.author.id == self.user.id and m.content.startswith(NOTICE_START)]
                if guild.id in self.buffers and voice_channel is not None:
                    await channel.send(LISTENING_NOTICE.format(channel=voice_channel.mention), silent=True)
                for message in old:
                    await message.delete()
            except (discord.HTTPException, AttributeError) as e:
                log.info("Couldn't update the listening notice in %s: %s", channel, e)
