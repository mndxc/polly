"""Polly's Discord side: slash commands, button presses and panel updates."""

from __future__ import annotations

import asyncio
import logging
import tempfile
from pathlib import Path

import discord
from discord import app_commands

from . import audio, panel, player
from .library import InvalidName, Library, Sound

log = logging.getLogger(__name__)

MAX_UPLOAD_BYTES = 25 * 1024 * 1024


class Polly(discord.Client):
    def __init__(self, library: Library, sync_commands: bool = True):
        intents = discord.Intents.default()  # guilds and voice states; no message content needed
        super().__init__(intents=intents)
        self.library = library
        self.sync_commands = sync_commands
        self.tree = app_commands.CommandTree(self)
        self._panel_locks: dict[int, asyncio.Lock] = {}
        self.tree.on_error = self.on_command_error  # type: ignore[method-assign]
        add_commands(self)

    async def on_command_error(self, interaction: discord.Interaction, error: app_commands.AppCommandError) -> None:
        if isinstance(error, app_commands.CommandNotFound):
            return  # another program using the same bot token (the test clip bot) handles it
        log.error("Command failed", exc_info=error)
        if not interaction.response.is_done():
            await interaction.response.send_message("Something went wrong.", ephemeral=True)

    async def setup_hook(self) -> None:
        self.add_dynamic_items(panel.PlayButton)
        if self.sync_commands:
            # Global commands: they don't clash with a test bot's per-server commands
            # (the Gameyplum clip bot shares the owner's test token for now).
            synced = await self.tree.sync()
            log.info("Registered %d slash commands", len(synced))

    async def on_ready(self) -> None:
        log.info("Logged in as %s in %d server(s)", self.user, len(self.guilds))

    async def on_voice_state_update(self, member: discord.Member, before, after) -> None:
        vc = member.guild.voice_client
        if vc is not None and player.only_bots_left(vc.channel):
            log.info("Everyone left %s; leaving too", vc.channel)
            await vc.disconnect(force=False)

    # --- playing ---

    async def play_sound(self, interaction: discord.Interaction, sound: Sound) -> None:
        assert isinstance(interaction.user, discord.Member)
        path = self.library.sound_path(sound.guild_id, sound.id)
        if not path.exists():
            await interaction.response.send_message(f"The file for “{sound.name}” is missing.", ephemeral=True)
            return
        try:
            await player.play(interaction.user, path)
        except player.PlayError as e:
            await interaction.response.send_message(str(e), ephemeral=True)
            return
        except (discord.ClientException, asyncio.TimeoutError) as e:
            log.exception("Couldn't join voice")
            await interaction.response.send_message(f"Couldn't join your voice channel: {e}", ephemeral=True)
            return
        self.library.count_play(sound.id)
        if not interaction.response.is_done():
            await interaction.response.defer()  # buttons: acknowledge without posting anything

    async def play_button_pressed(self, interaction: discord.Interaction, sound_id: int) -> None:
        sound = self.library.get(interaction.guild_id or 0, sound_id)
        if sound is None:
            await interaction.response.send_message("That sound was deleted.", ephemeral=True)
            return
        await self.play_sound(interaction, sound)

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

    async def post_panel(self, channel: discord.abc.Messageable, guild: discord.Guild) -> None:
        sound_pages = panel.pages(self.library.sounds(guild.id))
        await self._update_channel(channel, [], sound_pages, guild_id=guild.id)

    async def _update_channel(self, channel, existing, sound_pages, guild_id: int | None = None) -> None:
        guild_id = guild_id or channel.guild.id
        existing = sorted(existing, key=lambda p: p.page)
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


def add_commands(bot: Polly) -> None:
    tree = bot.tree
    lib = bot.library

    async def sound_names(interaction: discord.Interaction, current: str) -> list[app_commands.Choice[str]]:
        current = current.lower()
        names = [s.name for s in lib.sounds(interaction.guild_id or 0) if current in s.name.lower()]
        return [app_commands.Choice(name=n, value=n) for n in names[:25]]

    async def find_or_say(interaction: discord.Interaction, name: str) -> Sound | None:
        sound = lib.find(interaction.guild_id or 0, name)
        if sound is None:
            await interaction.response.send_message(f"No sound called “{name}”. `/sounds` lists them.", ephemeral=True)
        return sound

    @tree.command(description="Add a sound to the soundboard")
    @app_commands.guild_only()
    @app_commands.describe(file="A sound file (mp3, wav, ogg, flac, m4a…), up to 60 seconds",
                           name="The button label (default: the file name)")
    async def upload(interaction: discord.Interaction, file: discord.Attachment, name: str | None = None):
        assert interaction.guild is not None
        if file.size > MAX_UPLOAD_BYTES:
            await interaction.response.send_message("That file is too big (25 MB at most).", ephemeral=True)
            return
        try:
            sound = lib.reserve(interaction.guild.id, name or Path(file.filename).stem.replace("_", " "),
                                interaction.user.id)
        except InvalidName as e:
            await interaction.response.send_message(str(e), ephemeral=True)
            return
        try:
            await interaction.response.defer(thinking=True)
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
            await interaction.followup.send(f"Couldn't add “{file.filename}”: {e}")
            return
        except Exception:
            lib.delete(interaction.guild.id, sound.id)
            log.exception("Upload failed")
            await interaction.followup.send(f"Something went wrong adding “{file.filename}”.")
            return
        lib.finish(sound.id, prepared.duration)
        await interaction.followup.send(f"🔊 Added **{sound.name}** ({prepared.duration:.1f} s).")
        await bot.refresh_panels(interaction.guild)

    @tree.command(description="Play a sound in your voice channel")
    @app_commands.guild_only()
    @app_commands.autocomplete(name=sound_names)
    async def play(interaction: discord.Interaction, name: str):
        sound = await find_or_say(interaction, name)
        if sound is None:
            return
        await bot.play_sound(interaction, sound)
        if not interaction.response.is_done():
            await interaction.response.send_message(f"▶️ {sound.name}", ephemeral=True)

    @tree.command(name="panel", description="Post a soundboard button panel in this channel")
    @app_commands.guild_only()
    async def post_panel(interaction: discord.Interaction):
        assert interaction.guild is not None and interaction.channel is not None
        await interaction.response.send_message("Posting the soundboard…", ephemeral=True)
        await bot.post_panel(interaction.channel, interaction.guild)  # type: ignore[arg-type]

    @tree.command(description="List the sounds")
    @app_commands.guild_only()
    async def sounds(interaction: discord.Interaction):
        items = lib.sounds(interaction.guild_id or 0)
        if not items:
            await interaction.response.send_message("No sounds yet. Add one with `/upload`.", ephemeral=True)
            return
        lines = [f"• {s.name} ({s.duration:.1f} s, played {s.plays}×)" for s in items]
        text = f"**{len(items)} sounds**\n" + "\n".join(lines)
        await interaction.response.send_message(text[:1990], ephemeral=True)

    @tree.command(description="Rename a sound")
    @app_commands.guild_only()
    @app_commands.autocomplete(name=sound_names)
    async def rename(interaction: discord.Interaction, name: str, new_name: str):
        sound = await find_or_say(interaction, name)
        if sound is None:
            return
        try:
            new_name = lib.rename(sound.guild_id, sound.id, new_name)
        except InvalidName as e:
            await interaction.response.send_message(str(e), ephemeral=True)
            return
        await interaction.response.send_message(f"Renamed **{sound.name}** to **{new_name}**.")
        await bot.refresh_panels(interaction.guild)  # type: ignore[arg-type]

    @tree.command(description="Delete a sound (the person who added it, or someone who can manage the server)")
    @app_commands.guild_only()
    @app_commands.autocomplete(name=sound_names)
    async def delete(interaction: discord.Interaction, name: str):
        sound = await find_or_say(interaction, name)
        if sound is None:
            return
        user = interaction.user
        if sound.added_by != user.id and not (isinstance(user, discord.Member) and user.guild_permissions.manage_guild):
            await interaction.response.send_message(
                "Only the person who added it, or someone who can manage the server, can delete it.", ephemeral=True
            )
            return
        lib.delete(sound.guild_id, sound.id)
        await interaction.response.send_message(f"🗑️ Deleted **{sound.name}**.")
        await bot.refresh_panels(interaction.guild)  # type: ignore[arg-type]

    @tree.command(description="Stop the sound that's playing")
    @app_commands.guild_only()
    async def stop(interaction: discord.Interaction):
        stopped = await player.stop(interaction.guild)  # type: ignore[arg-type]
        await interaction.response.send_message("⏹️ Stopped." if stopped else "Nothing is playing.", ephemeral=True)

    @tree.command(description="Make Polly leave the voice channel")
    @app_commands.guild_only()
    async def leave(interaction: discord.Interaction):
        left = await player.leave(interaction.guild)  # type: ignore[arg-type]
        await interaction.response.send_message("👋 Left." if left else "I'm not in a voice channel.", ephemeral=True)
