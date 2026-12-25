"""Playing sounds into a voice channel."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import threading
import wave
from pathlib import Path
from typing import cast

import discord
import numpy as np
from discord.ext import voice_recv

log = logging.getLogger(__name__)


QUIET = 300  # out of 32768 (about -41 dB): anything softer at the start of a sound is skipped
KEEP_BEFORE = 0.03  # seconds kept before the first audible moment, so the start of a word isn't clipped


def audible_from(data: bytes) -> int:
    """Where to start playing 48 kHz stereo 16-bit audio so it's heard at once: a position in bytes.
    0 if there's nothing to skip, or if the whole sound is that quiet."""
    samples = np.frombuffer(data, np.int16).reshape(-1, 2)
    for start in range(0, len(samples), 48000):  # a second at a time: most sounds start in the first one
        second = samples[start : start + 48000]
        loud = ((second > QUIET) | (second < -QUIET)).any(axis=1)
        if loud.any():
            first = start + int(loud.argmax())
            return max(0, first - int(KEEP_BEFORE * 48000)) * 4  # 4 bytes: two channels of 16 bits
    return 0


class WavSource(discord.AudioSource):
    """Plays a 48 kHz stereo 16-bit WAV file (what audio.prepare writes) without FFmpeg.

    The whole file is read up front (60 s is about 11 MB), so it isn't held open while playing:
    on Windows an open file couldn't be trimmed or deleted.
    Quiet at the start is skipped, so a button press is heard sooner. The file isn't changed.
    """

    FRAME_SAMPLES = 960  # 20 ms, what Discord sends per packet

    def __init__(self, path: Path):
        with wave.open(str(path), "rb") as w:
            self._data = w.readframes(w.getnframes())
        self._pos = audible_from(self._data)
        self._ended = False
        self._lock = threading.Lock()  # discord.py reads from its own thread

    def switch_to(self, other: WavSource) -> bool:
        """Carry on with another sound from its start. False if this one has already ended."""
        with self._lock:
            if self._ended:
                return False
            self._data, self._pos = other._data, other._pos
            return True

    def read(self) -> bytes:
        size = discord.opus.Encoder.FRAME_SIZE
        with self._lock:
            data = self._data[self._pos : self._pos + size]
            self._pos += size
            self._ended = not data
        if not data:
            return b""
        if len(data) < size:  # pad the last frame
            data += bytes(size - len(data))
        return data

    def is_opus(self) -> bool:
        return False


class VoiceConnection(voice_recv.VoiceRecvClient):
    """The add-on's voice connection, minus a crash: it assumed Polly is listening whenever somebody leaves."""

    def _remove_ssrc(self, *, user_id: int) -> None:
        if self._reader:
            super()._remove_ssrc(user_id=user_id)
        else:
            with contextlib.suppress(KeyError):
                del self._ssrc_to_id[self._id_to_ssrc.pop(user_id)]


class PlayError(Exception):
    """Why a sound can't be played right now. Shown to the person who asked."""


class JoinError(Exception):
    """Polly couldn't get into the voice channel. Shown to the person who asked."""


def voice_client(guild: discord.Guild) -> discord.VoiceClient | None:
    """Polly's voice connection in this server, if it has one. (discord.py's own type for it is vaguer,
    because other programs can plug in their own kind; Polly's is always a VoiceClient.)"""
    return cast("discord.VoiceClient | None", guild.voice_client)


async def connect(member: discord.Member) -> discord.VoiceClient:
    """Be in the voice channel the member is in, joining or moving there if needed.

    Polly joins undeafened and able to receive audio, so it can keep the last
    60 seconds for clipping.
    """
    voice = member.voice
    if voice is None or voice.channel is None:
        raise PlayError("Join a voice channel first, then press the button.")
    channel = voice.channel
    vc = voice_client(member.guild)
    if vc is None or not vc.is_connected():
        vc = await join_channel(channel)
    elif vc.channel != channel:
        await vc.move_to(channel)
    assert isinstance(vc, discord.VoiceClient)
    return vc


JOIN_SECONDS = 20  # discord.py on its own retries 5 times for 30 s each, which looks like Polly froze


async def join_channel(channel) -> discord.VoiceClient:
    """Join a voice channel, clearing a stuck voice session if Discord doesn't answer.

    If Polly stopped while in voice (a crash, or Ctrl+C), Discord can still think
    it's in the channel and never answer a new join. Telling Discord "not in any
    channel" first clears that (found in the recording test, see docs/archive/status-2026-12.md).
    """
    guild = channel.guild
    for attempt in (1, 2):
        if guild.voice_client is not None:  # half-closed from an earlier try or a network problem
            await guild.voice_client.disconnect(force=True)
        if attempt == 2 or guild.me.voice is not None:  # Discord thinks we're in voice but we aren't
            log.info("Clearing a stuck voice session in %s", guild.name)
            await guild.change_voice_state(channel=None)
            await asyncio.sleep(2)
        try:
            vc = await asyncio.wait_for(
                channel.connect(cls=VoiceConnection, self_deaf=False, timeout=JOIN_SECONDS),
                JOIN_SECONDS + 5,
            )
            assert isinstance(vc, discord.VoiceClient)
            return vc
        except (TimeoutError, discord.ClientException) as e:
            log.warning("Couldn't join %s (attempt %d): %r", channel, attempt, e)
    if guild.voice_client is not None:
        await guild.voice_client.disconnect(force=True)
    raise JoinError("Discord didn't let Polly join your voice channel. Wait a minute and try again. "
                    "If Polly shows in the channel, right-click it → Disconnect first.")


def _played(error: Exception | None) -> None:
    if error:
        log.error("Playback failed: %s", error)


def play(vc: discord.VoiceClient, path: Path) -> None:
    """Play a sound into the call. A new sound cuts off the one that's playing, like a soundboard.

    It takes over the stream that's already going: stopping that one first makes discord.py send
    0.1 s of silence, which everyone would hear before the new sound."""
    sound = WavSource(path)
    if vc.is_playing():
        playing = vc.source
        if isinstance(playing, WavSource) and playing.switch_to(sound):
            return
        stop_playing(vc)
    vc.play(sound, after=_played)


def stop_playing(vc: discord.VoiceClient) -> None:
    """Cut off the sound. (On a listening connection, plain stop() would also stop listening.)"""
    if isinstance(vc, voice_recv.VoiceRecvClient):
        vc.stop_playing()
    else:
        vc.stop()


async def stop(guild: discord.Guild) -> bool:
    vc = guild.voice_client
    if isinstance(vc, discord.VoiceClient) and vc.is_playing():
        stop_playing(vc)
        return True
    return False


async def leave(guild: discord.Guild) -> bool:
    vc = guild.voice_client
    if vc is not None:
        await vc.disconnect(force=False)
        return True
    return False


def busiest_channel(guild: discord.Guild):
    """The voice channel with the most people in it (not bots, not the AFK channel), or None."""
    best, most = None, 0
    for channel in guild.voice_channels:
        if channel == guild.afk_channel or not channel.permissions_for(guild.me).connect:
            continue
        people = sum(not m.bot for m in channel.members)
        if people > most:
            best, most = channel, people
    return best


def only_bots_left(channel: discord.abc.Connectable | None) -> bool:
    members = getattr(channel, "members", None)
    return members is not None and not any(not m.bot for m in members)
