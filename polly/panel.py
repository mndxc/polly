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
from collections.abc import Mapping
from typing import TYPE_CHECKING, Any

import discord

from .library import MAX_NAME_LENGTH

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
TRIM_ID = "polly:trim:{sound_id}:{edge}:{step}"
TRIM_ID_PATTERN = r"polly:trim:(?P<sound_id>[0-9]+):(?P<edge>start|end|undo):(?P<step>-?[0-9]+)"
# The nudge buttons on a clip's post: (edge, hundredths of a second to move it, later is positive).
# The "Starts at" and "Ends at" menus do the big moves.
TRIM_STEPS = [("start", -25), ("start", 25), ("end", -25), ("end", 25)]
TRIM_AT_ID = "polly:trimat:{sound_id}:{edge}"
TRIM_AT_ID_PATTERN = r"polly:trimat:(?P<sound_id>[0-9]+):(?P<edge>start|end)"
MENU_CHOICES = 25  # Discord's most per menu
SHORTEST_CLIP = 0.2  # seconds: what a trim must leave
RENAME_ID = "polly:rename:{sound_id}"
RENAME_ID_PATTERN = r"polly:rename:(?P<sound_id>[0-9]+)"
# ✏️ Edit sounds on the soundboard: a private list of sounds; picking one shows its Play, Rename and Delete
EDIT_ID = "polly:edit"
PICK_ID = "polly:pick:{page}"
PICK_ID_PATTERN = r"polly:pick:(?P<page>[0-9]+)"
MAX_PICK_MENUS = 5  # Discord's most rows per message: 125 sounds
BOARD_RENAME_ID = "polly:brename:{sound_id}"
BOARD_RENAME_ID_PATTERN = r"polly:brename:(?P<sound_id>[0-9]+)"
# 🗑️ Delete asks first; "yes" says where it was asked from (a clip's post or the Edit sounds list)
DELETE_ID = "polly:delete:{sound_id}:{step}"
DELETE_ID_PATTERN = r"polly:delete:(?P<sound_id>[0-9]+):(?P<step>ask|yes|no)"



def pages(sounds: list[Sound], size: int = PAGE_SIZE) -> list[list[Sound]]:
    """Sort sounds A to Z and split them into pages of at most `size`. An empty board is one empty page."""
    sounds = sorted(sounds, key=lambda s: s.name.casefold())
    return [sounds[i : i + size] for i in range(0, len(sounds), size)] or [[]]


def parse_button_id(custom_id: str) -> int | None:
    match = re.fullmatch(BUTTON_ID_PATTERN, custom_id)
    return int(match["sound_id"]) if match else None


def picked(interaction: discord.Interaction) -> list[str]:
    """What was chosen in a menu."""
    data: Mapping[str, Any] = interaction.data or {}
    return data.get("values") or ["0"]


class PlayButton(discord.ui.DynamicItem[discord.ui.Button], template=BUTTON_ID_PATTERN):
    def __init__(self, sound_id: int, label: str = "?"):
        super().__init__(
            discord.ui.Button(
                label=label[:80], style=discord.ButtonStyle.secondary, custom_id=BUTTON_ID.format(sound_id=sound_id)
            )
        )
        self.sound_id = sound_id

    @classmethod
    async def from_custom_id(cls, interaction: discord.Interaction, item: discord.ui.Item, match: re.Match[str], /):
        return cls(int(match["sound_id"]), item.label or "?")  # type: ignore[attr-defined]

    async def callback(self, interaction: discord.Interaction) -> None:
        await interaction.client.play_button_pressed(interaction, self.sound_id)  # type: ignore[attr-defined]


def trim_label(edge: str, step: int) -> str:
    amount = {25: "¼ s", 100: "1 s", 300: "3 s"}.get(abs(step), f"{abs(step) / 100:g} s")
    return f"{edge.title()} ◀ {amount}" if step < 0 else f"{edge.title()} {amount} ▶"


class TrimButton(discord.ui.DynamicItem[discord.ui.Button], template=TRIM_ID_PATTERN):
    """Moves a clip's start or end a little (or undoes the trim), from the buttons on its post."""

    def __init__(self, sound_id: int, edge: str, step: int = 0):
        undo = edge == "undo"
        super().__init__(
            discord.ui.Button(
                label="↩️ Undo trim" if undo else trim_label(edge, step),
                style=discord.ButtonStyle.danger if undo else discord.ButtonStyle.primary,
                custom_id=TRIM_ID.format(sound_id=sound_id, edge=edge, step=step),
                row=3 if undo else 2,
            )
        )
        self.sound_id, self.edge, self.step = sound_id, edge, step

    @classmethod
    async def from_custom_id(cls, interaction: discord.Interaction, item: discord.ui.Item, match: re.Match[str], /):
        return cls(int(match["sound_id"]), match["edge"], int(match["step"]))

    async def callback(self, interaction: discord.Interaction) -> None:
        await interaction.client.trim_button_pressed(  # type: ignore[attr-defined]
            interaction, self.sound_id, self.edge, self.step / 100)


def menu_step(seconds: float) -> float:
    """How far apart the times in a "Starts at" or "Ends at" menu are, when it covers this many seconds."""
    return 0.5 if seconds <= 15.5 else 1.0 if seconds <= 30.5 else 2.5


def trim_choices(whole: float, edge: str, cuts: tuple[float, float] = (0.0, 0.0)) -> list[float]:
    """The times offered in a clip's "Starts at" or "Ends at" menu, in order, at most MENU_CHOICES: only starts
    before where the clip ends now, and only ends after where it starts now. The clip's very beginning or end is
    always there; the rest are evenly spaced, closer together when there's less of the clip to cover."""
    first, last = (0.0, whole - cuts[1]) if edge == "start" else (cuts[0], whole)
    step = menu_step(last - first)
    inside = [round(k * step, 2) for k in range(1, int(last / step) + 1)
              if first + SHORTEST_CLIP <= round(k * step, 2) <= last - SHORTEST_CLIP]
    if edge == "start":
        return ([0.0] + inside)[:MENU_CHOICES]
    return (inside + [round(whole, 2)])[-MENU_CHOICES:]


class TrimAtMenu(discord.ui.DynamicItem[discord.ui.Select], template=TRIM_AT_ID_PATTERN):
    """The "Starts at" or "Ends at" menu on a clip's post: jump the start or end to a time."""

    def __init__(self, sound_id: int, edge: str, whole: float = 0.0, cuts: tuple[float, float] = (0.0, 0.0)):
        now = cuts[0] if edge == "start" else whole - cuts[1]
        options = [discord.SelectOption(label=f"{edge.title()} at {seconds_label(t)}", value=f"{t:g}")
                   for t in trim_choices(whole, edge, cuts)] or [discord.SelectOption(label="?", value="0")]
        super().__init__(
            discord.ui.Select(
                custom_id=TRIM_AT_ID.format(sound_id=sound_id, edge=edge),
                placeholder=f"{'Starts' if edge == 'start' else 'Ends'} at {seconds_label(now)}  (pick a time)",
                options=options,
                row=0 if edge == "start" else 1,
            )
        )
        self.sound_id, self.edge = sound_id, edge

    @classmethod
    async def from_custom_id(cls, interaction: discord.Interaction, item: discord.ui.Item, match: re.Match[str], /):
        return cls(int(match["sound_id"]), match["edge"])

    async def callback(self, interaction: discord.Interaction) -> None:
        values = picked(interaction)
        await interaction.client.trim_menu_chosen(  # type: ignore[attr-defined]
            interaction, self.sound_id, self.edge, float(values[0]))


class RenameButton(discord.ui.DynamicItem[discord.ui.Button], template=RENAME_ID_PATTERN):
    """✏️ Rename on a clip's post: opens a form to give its soundboard button a better name."""

    def __init__(self, sound_id: int):
        super().__init__(
            discord.ui.Button(label="✏️ Rename", style=discord.ButtonStyle.success,
                              custom_id=RENAME_ID.format(sound_id=sound_id), row=3)
        )
        self.sound_id = sound_id

    @classmethod
    async def from_custom_id(cls, interaction: discord.Interaction, item: discord.ui.Item, match: re.Match[str], /):
        return cls(int(match["sound_id"]))

    async def callback(self, interaction: discord.Interaction) -> None:
        await interaction.client.rename_button_pressed(interaction, self.sound_id)  # type: ignore[attr-defined]


class BoardRenameButton(discord.ui.DynamicItem[discord.ui.Button], template=BOARD_RENAME_ID_PATTERN):
    """✏️ Rename in the Edit sounds list (works for uploads too, which have no post)."""

    def __init__(self, sound_id: int):
        super().__init__(
            discord.ui.Button(label="✏️ Rename", style=discord.ButtonStyle.success,
                              custom_id=BOARD_RENAME_ID.format(sound_id=sound_id))
        )
        self.sound_id = sound_id

    @classmethod
    async def from_custom_id(cls, interaction: discord.Interaction, item: discord.ui.Item, match: re.Match[str], /):
        return cls(int(match["sound_id"]))

    async def callback(self, interaction: discord.Interaction) -> None:
        await interaction.client.rename_button_pressed(  # type: ignore[attr-defined]
            interaction, self.sound_id, from_post=False)


class DeleteButton(discord.ui.DynamicItem[discord.ui.Button], template=DELETE_ID_PATTERN):
    """🗑️ Delete (asks first), and the "Yes, delete it" and "Keep it" buttons of that question."""

    LABELS = {"ask": ("🗑️ Delete", discord.ButtonStyle.danger), "yes": ("🗑️ Yes, delete it", discord.ButtonStyle.danger),
              "no": ("Keep it", discord.ButtonStyle.secondary)}

    def __init__(self, sound_id: int, step: str = "ask", row: int | None = None):
        label, style = self.LABELS[step]
        super().__init__(
            discord.ui.Button(label=label, style=style, row=row,
                              custom_id=DELETE_ID.format(sound_id=sound_id, step=step))
        )
        self.sound_id, self.step = sound_id, step

    @classmethod
    async def from_custom_id(cls, interaction: discord.Interaction, item: discord.ui.Item, match: re.Match[str], /):
        return cls(int(match["sound_id"]), match["step"])

    async def callback(self, interaction: discord.Interaction) -> None:
        await interaction.client.delete_button_pressed(  # type: ignore[attr-defined]
            interaction, self.sound_id, self.step)


def confirm_delete(sound_id: int) -> discord.ui.View:
    view = discord.ui.View(timeout=None)
    view.add_item(DeleteButton(sound_id, "yes"))
    view.add_item(DeleteButton(sound_id, "no"))
    return view


class PickMenu(discord.ui.DynamicItem[discord.ui.Select], template=PICK_ID_PATTERN):
    """One menu of sounds in the Edit sounds list (25 to a menu)."""

    def __init__(self, page: int, page_sounds: list[Sound] | None = None, page_count: int = 1):
        options = [discord.SelectOption(label=s.name[:100], value=str(s.id), description=f"{s.duration:.1f} s")
                   for s in page_sounds or []] or [discord.SelectOption(label="?", value="0")]
        if page_sounds and page_count > 1:
            first, last = page_sounds[0].name[:1].upper(), page_sounds[-1].name[:1].upper()
            placeholder = f"Pick a sound: {first}–{last}" if first != last else f"Pick a sound: {first}"
        else:
            placeholder = "Pick a sound"
        super().__init__(
            discord.ui.Select(custom_id=PICK_ID.format(page=page), placeholder=placeholder, options=options))

    @classmethod
    async def from_custom_id(cls, interaction: discord.Interaction, item: discord.ui.Item, match: re.Match[str], /):
        return cls(int(match["page"]))

    async def callback(self, interaction: discord.Interaction) -> None:
        values = picked(interaction)
        await interaction.client.sound_picked(interaction, int(values[0]))  # type: ignore[attr-defined]


def pick_list(sounds: list[Sound]) -> tuple[str, discord.ui.View | None]:
    """The Edit sounds list: menus of sounds, A to Z."""
    if not sounds:
        return "No sounds yet.", None
    menus = pages(sounds, MENU_CHOICES)
    view = discord.ui.View(timeout=None)
    for page, page_sounds in enumerate(menus[:MAX_PICK_MENUS]):
        view.add_item(PickMenu(page, page_sounds, len(menus)))
    text = "✏️ **Edit sounds**: pick one to rename or delete it."
    if len(menus) > MAX_PICK_MENUS:
        text += f" Only the first {MAX_PICK_MENUS * MENU_CHOICES} fit here; use `/rename` or `/delete` for the rest."
    return text, view


def sound_card(sound: Sound) -> tuple[str, discord.ui.View]:
    """One sound in the Edit sounds list: Play, Rename, Delete, and back to the list."""
    view = discord.ui.View(timeout=None)
    view.add_item(PlayButton(sound.id, "🔊 Play in voice"))
    view.add_item(BoardRenameButton(sound.id))
    view.add_item(DeleteButton(sound.id))
    view.add_item(discord.ui.Button(label="↩️ Back to the list", style=discord.ButtonStyle.secondary, custom_id=EDIT_ID))
    return f"**{sound.name}** ({sound.duration:.1f} s, added by <@{sound.added_by}>, played {sound.plays}×)", view


class RenameForm(discord.ui.Modal, title="Rename this sound"):
    """The pop-up form behind ✏️ Rename, with the current name filled in."""

    def __init__(self, sound_id: int, current: str, from_post: bool = True):
        super().__init__()
        self.sound_id = sound_id
        self.from_post = from_post
        self.new_name: discord.ui.TextInput = discord.ui.TextInput(label="Button name", default=current[:MAX_NAME_LENGTH],
                                             max_length=MAX_NAME_LENGTH, placeholder="e.g. bruh")
        self.add_item(self.new_name)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        client = interaction.client
        if self.from_post:
            await client.rename_from_post(interaction, self.sound_id, self.new_name.value)  # type: ignore[attr-defined]
        else:
            await client.rename_from_list(interaction, self.sound_id, self.new_name.value)  # type: ignore[attr-defined]


def seconds_label(x: float) -> str:
    return f"{round(x, 2):g} s"


def clip_buttons(sound_id: int, whole: float, cuts: tuple[float, float] = (0.0, 0.0)) -> discord.ui.View:
    """The controls under a clip's post: "Starts at" and "Ends at" menus, ¼ s nudges, undo,
    play in voice, rename, delete."""
    view = discord.ui.View(timeout=None)
    view.add_item(TrimAtMenu(sound_id, "start", whole, cuts))
    view.add_item(TrimAtMenu(sound_id, "end", whole, cuts))
    for edge, step in TRIM_STEPS:
        view.add_item(TrimButton(sound_id, edge, step))
    view.add_item(TrimButton(sound_id, "undo"))
    play = PlayButton(sound_id, "🔊 Play in voice")
    play.item.row = 3
    view.add_item(play)
    view.add_item(RenameButton(sound_id))
    view.add_item(DeleteButton(sound_id, row=3))
    return view


def moved_cuts(cuts: tuple[float, float], edge: str, seconds: float) -> tuple[float, float]:
    """The cuts after moving the start or the end `seconds` later (negative: earlier). Never below 0."""
    cut_start, cut_end = cuts
    if edge == "undo":
        return 0.0, 0.0
    if edge == "start":
        cut_start = round(max(0.0, cut_start + seconds), 2)
    else:
        cut_end = round(max(0.0, cut_end - seconds), 2)
    return cut_start, cut_end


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

Something funny just happened? Say **“Polly, clip that”** or press **🎬 Clip that**: the last 15 seconds become a new sound.
To add your own sound file, press **➕ Add a sound**. To rename or delete one, press **✏️ Edit sounds**."""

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
1. Say **“Polly, clip that”** out loud, or press **🎬 Clip that** (`/clip` saves 60 s). Polly is already in your voice channel: it joins when you do.
2. The last 15 seconds of the call become a new sound, named after the last thing said. Quiet bits at the start and end are cut off.
3. Too long? Its post in #clips has a picture of how loud each person is over the clip. Pick a time in **Starts at** and **Ends at**, and fine-tune with the ¼ s buttons; the picture and the sound on the post update so you can listen. **↩️ Undo trim** brings back the whole clip. **✏️ Rename** gives its button a better name. **🗑️ Delete** removes it.
It only remembers the last 60 seconds, and nothing is saved unless someone clips. The “clip that” itself is left out, and the post shows who said what. `/privacy` leaves you out of clips. `/voiceclip off` stops “clip that” from working in this server.

**Add a sound**
1. Press **➕ Add a sound**.
2. Click the file box and pick a sound file from your computer (mp3, wav, m4a…, up to 60 seconds).
3. Type a short name for its button, or leave it empty to use the file's name.
4. Press **Submit**. Wait a few seconds: the new button appears on the soundboard.

**Rename or delete a sound**: press **✏️ Edit sounds** and pick it. Only whoever added a sound (or a server manager) can delete it.

**Good to know**
• Polly is always on and joins your voice channel by itself (`/autojoin` turns that off).
• Polly leaves the voice channel by itself when everyone else has left.
• Only you can see this message.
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

    @discord.ui.button(label="Edit sounds", emoji="✏️", style=discord.ButtonStyle.secondary, custom_id=EDIT_ID)
    async def edit(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        await interaction.client.edit_sounds_pressed(interaction)  # type: ignore[attr-defined]

    @discord.ui.button(label="How to use", emoji="❓", style=discord.ButtonStyle.secondary, custom_id=HELP_ID)
    async def help(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        await interaction.client.help_pressed(interaction)  # type: ignore[attr-defined]


class AddSoundForm(discord.ui.Modal, title="Add a sound"):
    """The pop-up form behind ➕ Add a sound: pick a file, give it a name."""

    file: discord.ui.Label = discord.ui.Label(
        text="Sound file",
        description="mp3, wav, m4a, ogg… up to 60 seconds",
        component=discord.ui.FileUpload(custom_id="polly:add:file", min_values=1, max_values=1),
    )
    name: discord.ui.Label = discord.ui.Label(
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
