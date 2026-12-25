"""A clip's post in #clips: its picture and MP3, and trimming it from there or with /trim."""

from __future__ import annotations

import asyncio
import logging
import tempfile
from pathlib import Path

import discord

from . import activity, audio, panel, picture
from .base import PollyBase
from .captions import with_trim_note
from .clip_files import draw_clip_picture, mp3_path, trim_sound
from .library import Sound
from .replies import refuse, say

log = logging.getLogger(__name__)


class Trimming(PollyBase):
    """Trims sounds, always from the untrimmed version."""

    async def trim(self, interaction: discord.Interaction, sound: Sound, cut_start: float, cut_end: float) -> None:
        """Cut seconds off a sound's start and end, always measured on its untrimmed version."""
        action = f"trim “{sound.name}” (cut {cut_start:g} s from the start, {cut_end:g} s from the end)"
        await interaction.response.defer(ephemeral=True, thinking=True)
        with tempfile.TemporaryDirectory() as tmp:
            preview = mp3_path(Path(tmp), sound.name)
            try:
                async with self.trim_lock(sound.id):
                    if self.library.get(sound.guild_id, sound.id) is None:
                        raise audio.AudioError("it has just been deleted.")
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
        async with self._heavy_work:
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

    # --- the controls on a clip's post ---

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
            if whole - new[0] - new[1] < panel.SHORTEST_CLIP:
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
            await refuse(interaction, f"trim sound #{sound_id}", "That sound has been deleted.")
            return
        action = f"trim “{sound.name}” ({what})"
        await interaction.response.defer()  # Polly will update this post
        async with self.trim_lock(sound_id):  # quick presses take turns, each building on the last
            lib = self.library
            if (sound := lib.get(sound.guild_id, sound.id)) is None:
                await refuse(interaction, action, "That sound has just been deleted.")
                return
            original = lib.original_path(sound.guild_id, sound.id)
            whole = audio.wav_seconds(original if original.exists() else lib.sound_path(sound.guild_id, sound.id))
            cuts = lib.cuts(sound_id)
            new = move(cuts, whole)
            if isinstance(new, str):
                await refuse(interaction, action, new)
                return
            with tempfile.TemporaryDirectory() as tmp:
                preview = mp3_path(Path(tmp), sound.name)
                try:
                    duration, whole = await self._apply_trim(sound, new[0], new[1], preview)
                    files, view = await self.clip_post_parts(interaction.guild, sound, preview, new)
                except audio.AudioError:
                    await refuse(interaction, action, f"That would leave almost nothing of **{sound.name}**.")
                    return
                except Exception:
                    log.exception("Trimming failed")
                    activity.failed(interaction, action, "see the error above")
                    await say(interaction, f"Something went wrong trimming **{sound.name}**.")
                    return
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
                finally:  # now, so the log's time includes showing it
                    activity.record(interaction, f"{action} → {duration:.1f} s (cut {new[0]:g} s / {new[1]:g} s)")
