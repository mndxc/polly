"""Button panels: a "start here" message, then messages full of play buttons.

The start message explains Polly in three steps and has the buttons for
everything else: clip that, add a sound, stop, how to use. So someone who has never typed
a slash command can use the whole soundboard.

Discord allows 25 buttons per message (5 rows of 5), so a big soundboard is
spread over several messages ("pages"). Buttons keep working after Polly
restarts, because each button's ID says what it does.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

import discord

if TYPE_CHECKING:
    from .library import Sound

PAGE_SIZE = 25
CONTROLS_PAGE = -1  # the page number the start message is stored under
CLIP_ID = "polly:clip"
ADD_ID = "polly:add"
STOP_ID = "polly:stop"
HELP_ID = "polly:help"
BUTTON_ID = "polly:play:{sound_id}"
BUTTON_ID_PATTERN = r"polly:play:(?P<sound_id>[0-9]+)"


def pages(sounds: list[Sound], size: int = PAGE_SIZE) -> list[list[Sound]]:
    """Sort sounds A to Z and split them into pages of at most `size`. An empty board is one empty page."""
    sounds = sorted(sounds, key=lambda s: s.name.casefold())
    return [sounds[i : i + size] for i in range(0, len(sounds), size)] or [[]]


def parse_button_id(custom_id: str) -> int | None:
    match = re.fullmatch(BUTTON_ID_PATTERN, custom_id)
    return int(match["sound_id"]) if match else None


class PlayButton(discord.ui.DynamicItem[discord.ui.Button], template=BUTTON_ID_PATTERN):
    def __init__(self, sound_id: int, label: str = "?"):
        super().__init__(
            discord.ui.Button(
                label=label[:80], style=discord.ButtonStyle.secondary, custom_id=BUTTON_ID.format(sound_id=sound_id)
            )
        )
        self.sound_id = sound_id

    @classmethod
    async def from_custom_id(cls, interaction: discord.Interaction, item: discord.ui.Button, match: re.Match[str], /):
        return cls(int(match["sound_id"]), item.label or "?")

    async def callback(self, interaction: discord.Interaction) -> None:
        await interaction.client.play_button_pressed(interaction, self.sound_id)  # type: ignore[attr-defined]


def build(page_sounds: list[Sound], page: int, page_count: int) -> tuple[str, discord.ui.View]:
    """The text and buttons of one panel message."""
    view = discord.ui.View(timeout=None)
    for sound in page_sounds:
        view.add_item(PlayButton(sound.id, sound.name))
    if not page_sounds:
        text = "No sounds yet. Press **➕ Add a sound** above to add the first one."
    elif page_count == 1:
        text = "**Sounds**"
    else:
        first, last = page_sounds[0].name[:1].upper(), page_sounds[-1].name[:1].upper()
        letters = first if first == last else f"{first}–{last}"
        text = f"**Sounds {letters}** (page {page + 1} of {page_count})"
    return text, view


START_TEXT = """\
## 🔊 Polly soundboard
🟢 **Polly is always on.** It joins your voice channel by itself when you do, and its buttons work any time.

**1.** Join a voice channel.
**2.** Press a sound's button below. Polly comes into your channel and plays it.
**3.** Press **⏹️ Stop** to cut it off.

Something funny just happened? Say **“Polly, clip that”** or press **🎬 Clip that**: the last 30 seconds become a new sound.
To add your own sound file, press **➕ Add a sound**."""

TIDY_NOTE = """

🧹 *This channel is just for the soundboard, so the buttons are always right here. \
Anything else posted below it disappears after a minute. New clips are posted in #clips.*"""


def start_text(tidy: bool) -> str:
    return START_TEXT + (TIDY_NOTE if tidy else "")

HELP_TEXT = """\
## How to use Polly
**Play a sound**
1. Join a voice channel (click its name on the left, under *Voice Channels*).
2. Press a sound's button on the soundboard. Everyone in the call hears it.
3. Pressing another button cuts off the first sound. **⏹️ Stop** cuts it off without playing anything.

**Clip that**
1. Say **“Polly, clip that”** out loud, or press **🎬 Clip that** (or type `/clip`). Polly is already in your voice channel: it joins when you do.
2. The last 30 seconds of the call become a new sound called *clip 1*, *clip 2*… Quiet bits at the start and end are cut off.
3. Give it a better name with `/rename`. Too long? `/trim` cuts seconds off the start or end. Trimming always starts from the whole clip, so you can try again.
It only remembers the last 60 seconds, and nothing is saved unless someone clips. Each clip starts where the last one ended, and its post shows who said what. `/privacy` leaves you out of clips. `/voiceclip off` stops “clip that” from working in this server.

**Add a sound**
1. Press **➕ Add a sound**.
2. Click the file box and pick a sound file from your computer (mp3, wav, m4a…, up to 60 seconds).
3. Type a short name for its button, or leave it empty to use the file's name.
4. Press **Submit**. Wait a few seconds: the new button appears on the soundboard.

**Good to know**
• Polly is always on and joins your voice channel by itself (`/autojoin` turns that off).
• Polly leaves the voice channel by itself when everyone else has left.
• Only you can see this message. Press *Dismiss message* below it to close it.
• Stuck? Ask in the chat. Nothing you press here can break Polly."""


class StartView(discord.ui.View):
    """The buttons on the start message. Their IDs never change, so they work after a restart."""

    def __init__(self) -> None:
        super().__init__(timeout=None)

    @discord.ui.button(label="Clip that", emoji="🎬", style=discord.ButtonStyle.primary, custom_id=CLIP_ID)
    async def clip(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        await interaction.client.clip_pressed(interaction)  # type: ignore[attr-defined]

    @discord.ui.button(label="Add a sound", emoji="➕", style=discord.ButtonStyle.success, custom_id=ADD_ID)
    async def add(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        await interaction.client.add_button_pressed(interaction)  # type: ignore[attr-defined]

    @discord.ui.button(label="Stop", emoji="⏹️", style=discord.ButtonStyle.danger, custom_id=STOP_ID)
    async def stop_sound(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        await interaction.client.stop_button_pressed(interaction)  # type: ignore[attr-defined]

    @discord.ui.button(label="How to use", emoji="❓", style=discord.ButtonStyle.secondary, custom_id=HELP_ID)
    async def help(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        await interaction.client.help_pressed(interaction)  # type: ignore[attr-defined]


class AddSoundForm(discord.ui.Modal, title="Add a sound"):
    """The pop-up form behind ➕ Add a sound: pick a file, give it a name."""

    file = discord.ui.Label(
        text="Sound file",
        description="mp3, wav, m4a, ogg… up to 60 seconds",
        component=discord.ui.FileUpload(custom_id="polly:add:file", min_values=1, max_values=1),
    )
    name = discord.ui.Label(
        text="Button name (optional)",
        description="Leave empty to use the file's name",
        component=discord.ui.TextInput(custom_id="polly:add:name", required=False, max_length=32,
                                       placeholder="e.g. bruh"),
    )

    async def on_submit(self, interaction: discord.Interaction) -> None:
        upload = self.file.component
        text = self.name.component
        assert isinstance(upload, discord.ui.FileUpload) and isinstance(text, discord.ui.TextInput)
        await interaction.client.add_sound(interaction, upload.values[0], text.value or None)  # type: ignore[attr-defined]
