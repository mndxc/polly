"""Polly's slash commands. Each one hands over to the part of Polly that does the work."""

from __future__ import annotations

from typing import TYPE_CHECKING

import discord
from discord import app_commands

from . import activity, player
from .clipping import COMMAND_CLIP_SECONDS
from .library import Sound
from .replies import refuse
from .sounds import may_delete

if TYPE_CHECKING:
    from .bot import Polly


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
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.describe(keep_clean="Remove anything else posted below the soundboard after a minute (default: yes). "
                                      "Say no if people chat in this channel.")
    async def post_panel(interaction: discord.Interaction, keep_clean: bool = True):
        assert interaction.guild is not None and interaction.channel is not None
        # Checked here too: a server's settings can give the command to more people
        if not interaction.permissions.manage_guild:
            await refuse(interaction, f"/panel in #{interaction.channel}",
                         "Only someone who can manage the server can do that, because Polly then removes other "
                         "messages from the channel.")
            return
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
            await interaction.response.send_message(
                "No sounds yet. Add one with `/upload` or the soundboard's **➕ Add a sound** button.", ephemeral=True)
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
        renamed = await bot.rename_sound(interaction, sound, new_name)
        if renamed is None:
            return
        await interaction.response.send_message(f"Renamed **{old}** to **{renamed}**.", ephemeral=True)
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

    @tree.command(description=f"Save the last {COMMAND_CLIP_SECONDS} seconds of the call as a new sound, or fewer")
    @app_commands.guild_only()
    @app_commands.describe(seconds=f"How many seconds to save, 5 to 60 (all {COMMAND_CLIP_SECONDS} if left out)")
    async def clip(interaction: discord.Interaction, seconds: app_commands.Range[int, 5, 60] = COMMAND_CLIP_SECONDS):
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
        if leave_out and guild_id in bot._transcripts:
            bot._transcripts[guild_id].forget_person(interaction.user.id)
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
                                   app_commands.Choice(name="Off: only the 🎬 Clip that button and /clip",
                                                       value="off")])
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
