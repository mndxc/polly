"""Button panels: messages full of play buttons, one button per sound.

Discord allows 25 buttons per message (5 rows of 5), so a big soundboard is
spread over several messages ("pages"). Buttons keep working after Polly
restarts, because each button's ID says which sound it plays.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

import discord

if TYPE_CHECKING:
    from .library import Sound

PAGE_SIZE = 25
BUTTON_ID = "polly:play:{sound_id}"
BUTTON_ID_PATTERN = r"polly:play:(?P<sound_id>[0-9]+)"


def pages(sounds: list[Sound], size: int = PAGE_SIZE) -> list[list[Sound]]:
    """Split sounds into pages of at most `size`. An empty board is one empty page."""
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
        text = "🔊 **Soundboard**: no sounds yet. Add one with `/upload`."
    elif page_count == 1:
        text = "🔊 **Soundboard**: press a button to play it in your voice channel."
    else:
        text = f"🔊 **Soundboard** (page {page + 1} of {page_count})"
    return text, view
