"""The soundboard: a channel of buttons that Polly posts, updates and keeps tidy."""

from __future__ import annotations

import asyncio
import contextlib
import logging

import discord

from . import activity, panel, player
from .base import PollyBase
from .channels import can_post, find_text_channel

log = logging.getLogger(__name__)

TIDY_AFTER_SECONDS = 60  # how long other messages stay below the soundboard before Polly removes them


class Soundboard(PollyBase):
    """Posts the soundboard and answers its start message's buttons."""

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
                    with contextlib.suppress(discord.HTTPException):
                        await channel.get_partial_message(old.message_id).delete()  # type: ignore[attr-defined]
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
                self.start_message_gone(guild_id, channel.id, start.message_id)
        whole_board = self.library.start_message(channel.id) is not None
        existing = sorted((p for p in existing if p.page >= 0), key=lambda p: p.page)
        for page, page_sounds in enumerate(sound_pages):
            text, view = panel.build(page_sounds, page, len(sound_pages))
            if page < len(existing):
                try:
                    await channel.get_partial_message(existing[page].message_id).edit(content=text, view=view)
                    continue
                except discord.NotFound:  # someone deleted the message: post a new one
                    self.library.remove_panel(existing[page].message_id)
            if not whole_board:
                continue  # someone is taking the soundboard down: don't put it back
            message = await channel.send(text, view=view)
            self.library.add_panel(guild_id, channel.id, message.id, page)
        for extra in existing[len(sound_pages):]:  # fewer pages than before
            self.library.remove_panel(extra.message_id)
            with contextlib.suppress(discord.NotFound):
                await channel.get_partial_message(extra.message_id).delete()

    # --- keeping the channel tidy ---

    def start_message_gone(self, guild_id: int, channel_id: int, message_id: int) -> None:
        """Someone deleted the soundboard's start message: from now on the channel is a normal one again."""
        self.library.remove_panel(message_id)
        self.library.set_tidy(guild_id, channel_id, False)
        log.info("The soundboard's start message was deleted, so channel %s isn't kept tidy any more. "
                 "/panel puts the soundboard back", channel_id)

    async def on_raw_message_delete(self, payload: discord.RawMessageDeleteEvent) -> None:
        if payload.guild_id and self.library.start_message(payload.channel_id) == payload.message_id:
            self.start_message_gone(payload.guild_id, payload.channel_id, payload.message_id)

    async def on_raw_bulk_message_delete(self, payload: discord.RawBulkMessageDeleteEvent) -> None:
        start = self.library.start_message(payload.channel_id)
        if payload.guild_id and start in payload.message_ids:
            assert start is not None
            self.start_message_gone(payload.guild_id, payload.channel_id, start)

    async def on_message(self, message: discord.Message) -> None:
        if message.guild is None or not self.library.is_tidy(message.channel.id):
            return
        if self.user and message.author.id == self.user.id and message.type == discord.MessageType.default:
            return  # Polly's own messages here are soundboard pages (it posts nothing else in this channel)
        self._background(self._tidy_later(message))

    async def _tidy_later(self, message: discord.Message) -> None:
        await asyncio.sleep(TIDY_AFTER_SECONDS)
        if self.library.is_tidy(message.channel.id):  # it may have been turned off meanwhile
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
