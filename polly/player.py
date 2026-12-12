"""Playing sounds into a voice channel."""

from __future__ import annotations

import logging
import wave
from pathlib import Path

import discord

log = logging.getLogger(__name__)


class WavSource(discord.AudioSource):
    """Plays a 48 kHz stereo 16-bit WAV file (what audio.prepare writes) without FFmpeg."""

    FRAME_SAMPLES = 960  # 20 ms, what Discord sends per packet

    def __init__(self, path: Path):
        self._wav = wave.open(str(path), "rb")

    def read(self) -> bytes:
        data = self._wav.readframes(self.FRAME_SAMPLES)
        if not data:
            return b""
        if len(data) < discord.opus.Encoder.FRAME_SIZE:  # pad the last frame
            data += bytes(discord.opus.Encoder.FRAME_SIZE - len(data))
        return data

    def is_opus(self) -> bool:
        return False

    def cleanup(self) -> None:
        self._wav.close()


class PlayError(Exception):
    """Why a sound can't be played right now. Shown to the person who asked."""


async def play(member: discord.Member, path: Path) -> None:
    """Play a sound in the voice channel the member is in, joining or moving there if needed.

    A new sound cuts off the one that's playing, like a soundboard.
    """
    voice = member.voice
    if voice is None or voice.channel is None:
        raise PlayError("Join a voice channel first, then press the button.")
    channel = voice.channel
    guild = member.guild
    vc = guild.voice_client
    if vc is None or not vc.is_connected():
        vc = await channel.connect(self_deaf=True)
    elif vc.channel != channel:
        await vc.move_to(channel)
    assert isinstance(vc, discord.VoiceClient)
    if vc.is_playing():
        vc.stop()
    vc.play(WavSource(path), after=lambda e: e and log.error("Playback failed: %s", e))


async def stop(guild: discord.Guild) -> bool:
    vc = guild.voice_client
    if isinstance(vc, discord.VoiceClient) and vc.is_playing():
        vc.stop()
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
