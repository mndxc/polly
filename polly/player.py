"""Playing sounds into a voice channel."""

from __future__ import annotations

import logging
import wave
from pathlib import Path

import discord
from discord.ext import voice_recv

log = logging.getLogger(__name__)


class WavSource(discord.AudioSource):
    """Plays a 48 kHz stereo 16-bit WAV file (what audio.prepare writes) without FFmpeg.

    The whole file is read up front (60 s is about 11 MB), so it isn't held open while playing:
    on Windows an open file couldn't be trimmed or deleted.
    """

    FRAME_SAMPLES = 960  # 20 ms, what Discord sends per packet

    def __init__(self, path: Path):
        with wave.open(str(path), "rb") as w:
            self._data = w.readframes(w.getnframes())
        self._pos = 0

    def read(self) -> bytes:
        size = discord.opus.Encoder.FRAME_SIZE
        data = self._data[self._pos : self._pos + size]
        self._pos += size
        if not data:
            return b""
        if len(data) < size:  # pad the last frame
            data += bytes(size - len(data))
        return data

    def is_opus(self) -> bool:
        return False


class PlayError(Exception):
    """Why a sound can't be played right now. Shown to the person who asked."""


async def connect(member: discord.Member) -> discord.VoiceClient:
    """Be in the voice channel the member is in, joining or moving there if needed.

    Polly joins undeafened and able to receive audio, so it can keep the last
    60 seconds for clipping.
    """
    voice = member.voice
    if voice is None or voice.channel is None:
        raise PlayError("Join a voice channel first, then press the button.")
    channel = voice.channel
    vc = member.guild.voice_client
    if vc is None or not vc.is_connected():
        if vc is not None:  # half-closed after a network problem
            await vc.disconnect(force=True)
        vc = await channel.connect(cls=voice_recv.VoiceRecvClient, self_deaf=False)
    elif vc.channel != channel:
        await vc.move_to(channel)
    assert isinstance(vc, discord.VoiceClient)
    return vc


async def play(member: discord.Member, path: Path) -> discord.VoiceClient:
    """Play a sound in the member's voice channel. A new sound cuts off the one that's playing, like a soundboard."""
    vc = await connect(member)
    if vc.is_playing():
        stop_playing(vc)
    vc.play(WavSource(path), after=lambda e: e and log.error("Playback failed: %s", e))
    return vc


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


def only_bots_left(channel: discord.abc.Connectable | None) -> bool:
    members = getattr(channel, "members", None)
    return members is not None and not any(not m.bot for m in members)
