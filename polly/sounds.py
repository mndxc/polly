"""Looking after the sounds: playing, adding, renaming and deleting them."""

from __future__ import annotations

import asyncio
import logging
import tempfile
from pathlib import Path

import discord

from . import activity, audio, panel, player
from .clip_files import mp3_path
from .library import InvalidName, LibraryFull, Sound
from .presence import Presence
from .replies import acknowledge, is_private, refuse, say
from .soundboard import Soundboard
from .trimming import Trimming

log = logging.getLogger(__name__)

MAX_UPLOAD_BYTES = 25 * 1024 * 1024


class Sounds(Presence, Soundboard, Trimming):
    """Everything people do with a sound that's already on the soundboard, or that they add."""

    # --- playing ---

    async def play_sound(self, interaction: discord.Interaction, sound: Sound, via: str) -> bool:
        """Play a sound for the person who asked. True if it's playing."""
        assert isinstance(interaction.user, discord.Member)
        action = f"play “{sound.name}” ({via})"
        path = self.library.sound_path(sound.guild_id, sound.id)
        if not path.exists():
            activity.failed(interaction, action, "sound file missing")
            await say(interaction, f"The file for “{sound.name}” is missing.")
            return False
        # Acknowledge at the same time as playing, so the sound doesn't wait for a round trip to Discord. It can't
        # be left until afterwards: joining voice can take longer than the 3 s Discord waits for an answer.
        acknowledging = asyncio.create_task(acknowledge(interaction))
        try:
            try:
                vc = await self.bring_to(interaction.user)
                player.play(vc, path)
                took = activity.seconds_since(interaction)
            finally:  # the messages below need to know whether it's been acknowledged
                (problem,) = await asyncio.gather(acknowledging, return_exceptions=True)
                if problem is not None:
                    log.warning("Couldn't acknowledge %s: %r", action, problem)
        except player.PlayError as e:
            await refuse(interaction, action, str(e))
            return False
        except player.JoinError as e:
            activity.failed(interaction, action, f"couldn't join voice: {e}")
            await say(interaction, str(e))
            return False
        self.start_listening(vc)
        self.library.count_play(sound.id)
        channel = interaction.user.voice.channel if interaction.user.voice else None
        activity.record(interaction, f"{action} in #{channel}", took)
        return True

    async def play_button_pressed(self, interaction: discord.Interaction, sound_id: int) -> None:
        sound = self.library.get(interaction.guild_id or 0, sound_id)
        if sound is None:
            await refuse(interaction, f"play sound #{sound_id} (button)", "That sound was deleted.")
            return
        try:
            await self.play_sound(interaction, sound, via="button")
        except Exception as e:
            activity.failed(interaction, f"play “{sound.name}” (button)", str(e))
            raise

    # --- adding (from /upload or the Add a sound form) ---

    async def add_sound(self, interaction: discord.Interaction, file: discord.Attachment, name: str | None) -> None:
        assert interaction.guild is not None
        lib = self.library
        action = f"upload “{file.filename}” ({file.size / 1_000_000:.1f} MB)"
        if file.size > MAX_UPLOAD_BYTES:
            await refuse(interaction, action, "That file is too big. It can be 25 MB at most.")
            return
        try:
            lib.check_room(interaction.guild.id)
            sound = lib.reserve(interaction.guild.id, name or Path(file.filename).stem.replace("_", " "),
                                interaction.user.id)
        except InvalidName as e:
            await refuse(interaction, action, f"{e} Try again with a different name.")
            return
        except LibraryFull as e:
            await refuse(interaction, action, str(e))
            return
        try:
            await interaction.response.defer(ephemeral=True, thinking=True)  # private: keeps the soundboard tidy
        except discord.HTTPException:
            lib.delete(interaction.guild.id, sound.id)  # don't leave a half-made sound blocking its name
            raise
        try:
            async with self._heavy_work:
                with tempfile.TemporaryDirectory() as tmp:
                    source = Path(tmp) / f"upload{Path(file.filename).suffix}"
                    await file.save(source)
                    prepared = await asyncio.to_thread(
                        audio.prepare, source, lib.sound_path(interaction.guild.id, sound.id)
                    )
        except audio.AudioError as e:
            lib.delete(interaction.guild.id, sound.id)
            activity.refused(interaction, action, str(e))
            await interaction.followup.send(f"Couldn't add “{file.filename}”: {e}")
            return
        except Exception:
            lib.delete(interaction.guild.id, sound.id)
            log.exception("Upload failed")
            activity.failed(interaction, action, "see the error above")
            await interaction.followup.send(f"Something went wrong adding “{file.filename}”.")
            return
        lib.finish(sound.id, prepared.duration)
        activity.record(interaction, f"{action} → added “{sound.name}” ({prepared.duration:.1f} s)")
        await interaction.followup.send(f"🔊 Added **{sound.name}** ({prepared.duration:.1f} s). "
                                        f"Its button is on the soundboard.", ephemeral=True)
        voice = getattr(interaction.user, "voice", None)
        if voice and voice.channel:  # let the people in the call know
            await self.announce(interaction.guild, voice.channel,
                                f"🔊 {interaction.user.mention} added **{sound.name}** to the soundboard.")
        await self.refresh_panels(interaction.guild)

    # --- renaming ---

    async def rename_sound(self, interaction: discord.Interaction, sound: Sound, new_name: str) -> str | None:
        """Rename a sound and update the soundboard. The new name, or None if refused (the person is told why)."""
        action = f"rename “{sound.name}” → “{new_name}”"
        try:
            new_name = self.library.rename(sound.guild_id, sound.id, new_name)
        except InvalidName as e:
            await refuse(interaction, action, f"{e} Try another name.")
            return None
        activity.record(interaction, action)
        return new_name

    async def rename_button_pressed(self, interaction: discord.Interaction, sound_id: int,
                                    from_post: bool = True) -> None:
        """✏️ Rename on a clip's post or in the Edit sounds list: open the form with the current name filled in."""
        sound = self.library.get(interaction.guild_id or 0, sound_id)
        if sound is None:
            await refuse(interaction, f"rename sound #{sound_id}", "That sound has been deleted.")
            return
        activity.record(interaction, f"opened the rename form for “{sound.name}”")
        await interaction.response.send_modal(panel.RenameForm(sound_id, sound.name, from_post))

    async def rename_from_list(self, interaction: discord.Interaction, sound_id: int, new_name: str) -> None:
        """The rename form from the Edit sounds list was sent: rename, show the sound again, update the soundboard."""
        sound = self.library.get(interaction.guild_id or 0, sound_id)
        if sound is None or interaction.guild is None:
            await refuse(interaction, f"rename sound #{sound_id}", "That sound has been deleted.")
            return
        old = sound.name
        if " ".join(new_name.split()) == old:
            activity.record(interaction, f"kept the name “{old}”")
            await interaction.response.defer()  # nothing changed
            return
        renamed = await self.rename_sound(interaction, sound, new_name)
        if renamed is None:
            return
        sound = self.library.get(sound.guild_id, sound_id) or sound
        text, view = panel.sound_card(sound)
        await interaction.response.edit_message(content=f"✏️ Renamed **{old}** to **{renamed}**.\n{text}", view=view)
        await self.refresh_panels(interaction.guild)
        for post in await self.clip_posts(interaction.guild, sound_id):  # its post in #clips shows the new name too
            try:
                await post.edit(content=post.content.replace(f"**{old}**", f"**{renamed}**", 1))
            except discord.HTTPException as e:
                log.info("Couldn't put the new name on the clip's post: %s", e)

    async def rename_from_post(self, interaction: discord.Interaction, sound_id: int, new_name: str) -> None:
        """The rename form was sent: rename the sound, then put the new name on the post and the soundboard."""
        sound = self.library.get(interaction.guild_id or 0, sound_id)
        if sound is None or interaction.guild is None:
            await refuse(interaction, f"rename sound #{sound_id}", "That sound has been deleted.")
            return
        old = sound.name
        if " ".join(new_name.split()) == old:
            activity.record(interaction, f"kept the name “{old}”")
            await interaction.response.defer()  # nothing changed
            return
        renamed = await self.rename_sound(interaction, sound, new_name)
        if renamed is None:
            return
        await interaction.response.defer()  # Polly will update this post
        sound = self.library.get(sound.guild_id, sound_id) or sound
        message = interaction.message
        if message is not None:
            with tempfile.TemporaryDirectory() as tmp:
                preview = mp3_path(Path(tmp), renamed)
                try:
                    async with self.trim_lock(sound_id), self._heavy_work:
                        path = self.library.sound_path(sound.guild_id, sound_id)
                        samples = await asyncio.to_thread(audio.decode, path)
                        await asyncio.to_thread(audio.write_mp3, preview, samples)
                        files, view = await self.clip_post_parts(interaction.guild, sound, preview,
                                                                 self.library.cuts(sound_id))
                    content = message.content.replace(f"**{old}**", f"**{renamed}**", 1)
                    await interaction.edit_original_response(content=content, attachments=files, view=view)
                except Exception as e:  # the rename itself worked: just say so
                    log.info("Couldn't update the clip's post after renaming: %s", e)
        await interaction.followup.send(f"✏️ Renamed **{old}** to **{renamed}**. Its soundboard button "
                                        "has the new name.", ephemeral=True)
        await self.refresh_panels(interaction.guild)

    # --- the Edit sounds list and deleting ---

    async def edit_sounds_pressed(self, interaction: discord.Interaction) -> None:
        """✏️ Edit sounds (or ↩️ Back to the list): a private list of every sound to pick from."""
        text, view = panel.pick_list(self.library.sounds(interaction.guild_id or 0))
        if is_private(interaction.message):  # "Back to the list": show it in the same private message
            await interaction.response.edit_message(content=text, view=view)
        else:
            activity.record(interaction, "opened Edit sounds")
            await interaction.response.send_message(text, view=view, ephemeral=True)  # type: ignore[arg-type]

    async def sound_picked(self, interaction: discord.Interaction, sound_id: int) -> None:
        sound = self.library.get(interaction.guild_id or 0, sound_id)
        if sound is None:
            text, view = panel.pick_list(self.library.sounds(interaction.guild_id or 0))
            await interaction.response.edit_message(content="That sound was deleted.\n" + text, view=view)
            return
        activity.record(interaction, f"picked “{sound.name}” in Edit sounds")
        text, view = panel.sound_card(sound)
        await interaction.response.edit_message(content=text, view=view)

    async def delete_button_pressed(self, interaction: discord.Interaction, sound_id: int, step: str) -> None:
        """🗑️ Delete: ask first ("ask"), then delete ("yes") or not ("no")."""
        sound = self.library.get(interaction.guild_id or 0, sound_id)
        if sound is None:
            if is_private(interaction.message):
                await interaction.response.edit_message(content="That sound was already deleted.", view=None)
            else:
                await say(interaction, "That sound was already deleted.")
            return
        action = f"delete “{sound.name}” ({sound.duration:.1f} s, played {sound.plays}×)"
        if not may_delete(interaction.user, sound):
            await refuse(interaction, action,
                         "Only the person who added it, or someone who can manage the server, can delete it.")
            return
        if step == "ask":
            activity.record(interaction, f"asked to delete “{sound.name}”")
            question = f"Delete **{sound.name}** for everyone? Its soundboard button goes too. This can't be undone."
            if is_private(interaction.message):
                await interaction.response.edit_message(content=question, view=panel.confirm_delete(sound_id))
            else:
                await interaction.response.send_message(question, view=panel.confirm_delete(sound_id), ephemeral=True)
        elif step == "no":
            activity.record(interaction, f"kept “{sound.name}” after all")
            await interaction.response.edit_message(content=f"Kept **{sound.name}**.", view=None)
        else:
            await interaction.response.edit_message(content=f"🗑️ Deleted **{sound.name}**.", view=None)
            await self.delete_sound(interaction, sound, action)

    async def delete_sound(self, interaction: discord.Interaction, sound: Sound, action: str) -> None:
        """Delete a sound (the person may), then update the soundboard and remove its post in #clips."""
        guild = interaction.guild
        posts = await self.clip_posts(guild, sound.id) if guild else []  # find them while the sound still exists
        async with self.trim_lock(sound.id):  # a trim in progress would put the files back
            self.library.delete(sound.guild_id, sound.id)
        self._trim_locks.pop(sound.id, None)
        activity.record(interaction, action)
        if guild is None:
            return
        await self.refresh_panels(guild)
        for post in posts:  # the activity log still says who deleted it
            try:
                await post.delete()
            except discord.HTTPException as e:
                log.info("Couldn't remove the deleted clip's post: %s", e)

    async def clip_posts(self, guild: discord.Guild, sound_id: int) -> list[discord.Message]:
        """Polly's posts in #clips with this sound's buttons (normally one), among the latest 500 messages."""
        channel = self.updates_channel(guild)
        if channel is None or self.user is None:
            return []
        wanted = panel.RENAME_ID.format(sound_id=sound_id)
        found = []
        try:
            async for message in channel.history(limit=500):
                if message.author.id == self.user.id and any(
                        getattr(item, "custom_id", None) == wanted
                        for row in message.components for item in getattr(row, "children", [])):
                    found.append(message)
        except discord.HTTPException as e:
            log.info("Couldn't look through #%s: %s", channel, e)
        return found


def may_delete(user: discord.abc.User, sound: Sound) -> bool:
    """The person who added a sound, or someone who can manage the server."""
    return sound.added_by == user.id or (isinstance(user, discord.Member) and user.guild_permissions.manage_guild)
