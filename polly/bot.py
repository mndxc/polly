"""Polly itself: starting up, stopping, and putting its parts together (see base.py)."""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import json
import logging
import os
import signal
from collections.abc import Mapping
from typing import Any

import discord
from discord import app_commands

from . import activity, panel
from .clipping import Clipping
from .commands import add_commands
from .library import Library
from .replies import say
from .sounds import Sounds

log = logging.getLogger(__name__)


class Polly(Clipping, Sounds):
    """The Discord bot."""

    def __init__(self, library: Library, sync_commands: bool = True):
        super().__init__(library)
        self.sync_commands = sync_commands
        self.voice_trigger = os.getenv("POLLY_VOICE_TRIGGER", "on").lower() not in ("off", "0", "false", "no")
        self._panels_refreshed = False
        self.tree = app_commands.CommandTree(self)
        self.tree.on_error = self.on_command_error  # type: ignore[method-assign]
        add_commands(self)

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
        self._background(self.forget_old())
        # "Stop" from macOS (tools/live.py) or Linux: shut down properly, leaving voice first. Ctrl+C already does.
        with contextlib.suppress(NotImplementedError, AttributeError):  # Windows has no SIGTERM handlers here
            asyncio.get_running_loop().add_signal_handler(signal.SIGTERM, lambda: self._background(self.close()))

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
                if guild.id not in self.buffers:
                    self._background(self.update_notice(guild))  # one may be left from before a restart
        for guild in self.guilds:  # people may already be in voice when Polly starts
            self._background(self.follow_people(guild))

    async def on_guild_join(self, guild: discord.Guild) -> None:
        try:
            await self.set_up_soundboard(guild)
        except discord.HTTPException as e:
            log.warning("Couldn't post the soundboard in %s: %s", guild.name, e)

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

    async def on_interaction(self, interaction: discord.Interaction) -> None:
        # Every button press and command that reaches Polly, so "nothing happened" can be told apart
        # from "never arrived"
        data: Mapping[str, Any] = interaction.data or {}
        what = data.get("custom_id") or (f"/{data['name']}" if "name" in data else interaction.type.name)
        log.info("Received %s from %s", what, interaction.user)

    async def on_command_error(self, interaction: discord.Interaction, error: app_commands.AppCommandError) -> None:
        if isinstance(error, app_commands.CommandNotFound):
            return  # another program using the same bot token (the test clip bot) handles it
        log.error("Command failed", exc_info=error)
        name = interaction.command.name if interaction.command else "?"
        activity.failed(interaction, f"/{name}", str(getattr(error, "original", error)))
        with contextlib.suppress(discord.HTTPException):
            await say(interaction, "Something went wrong.")
