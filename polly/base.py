"""What every part of Polly shares: what it remembers while running, and posting news.

Polly is one Discord client, split by job into classes that build on this one:

    presence.py    being in the right voice channel, and listening
    soundboard.py  the channel of buttons
    trimming.py    a clip's post and its trim controls
    clipping.py    making clips, from the button or from "clip that"
    sounds.py      playing, adding, renaming and deleting sounds

bot.py puts them together.
"""

from __future__ import annotations

import asyncio
import logging

import discord

from . import recorder, trigger
from .channels import CLIPS_CHANNEL, SOUNDBOARD_CHANNEL, can_post, find_text_channel
from .library import Library

log = logging.getLogger(__name__)


class PollyBase(discord.Client):
    """Polly's memory, background tasks and news."""

    def __init__(self, library: Library):
        intents = discord.Intents.default()  # guilds and voice states; no message content needed
        # Names and captions are other people's words: "@everyone" in one mustn't notify anybody
        super().__init__(intents=intents, allowed_mentions=discord.AllowedMentions.none())
        self.library = library
        self.buffers: dict[int, recorder.VoiceBuffer] = {}  # by server
        self.sent_away: set[int] = set()  # guilds where /leave was used: keep_in_voice doesn't rejoin until people move
        self.clips_channel = CLIPS_CHANNEL
        self.soundboard_channel = SOUNDBOARD_CHANNEL
        self._tasks: set[asyncio.Task] = set()
        self._panel_locks: dict[int, asyncio.Lock] = {}
        self._tidy_warned: set[int] = set()  # servers already told (in the log) that Polly can't delete messages
        self._join_locks: dict[int, asyncio.Lock] = {}
        self._notice_locks: dict[int, asyncio.Lock] = {}
        self._trim_locks: dict[int, asyncio.Lock] = {}  # per sound: quick presses take turns
        # Uploads and trims take over 100 MB each while they're worked on: two at a time, the rest wait their turn
        self._heavy_work = asyncio.Semaphore(2)
        self._clip_locks: dict[int, asyncio.Lock] = {}
        self._last_clip: dict[int, tuple[float, str]] = {}  # server -> (when, clip name)
        self._transcripts: dict[int, trigger.Transcript] = {}  # by server: who said what in the last minute
        self._trackers: dict[int, trigger.SpeechTracker] = {}  # by server: whose speech is checked for "clip that"
        # (server, person) -> when their last clipped "clip that" began
        self._said_clip_that: dict[tuple[int, int], float] = {}

    def _background(self, coro) -> None:
        task = asyncio.create_task(coro)
        self._tasks.add(task)  # keep a reference so it isn't cleaned up before it runs
        task.add_done_callback(self._background_done)

    def _background_done(self, task: asyncio.Task) -> None:
        self._tasks.discard(task)
        if not task.cancelled() and task.exception() is not None:  # otherwise it would vanish without a trace
            name = getattr(task.get_coro(), "__qualname__", task.get_name())
            log.error("Background task %s failed", name, exc_info=task.exception())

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
