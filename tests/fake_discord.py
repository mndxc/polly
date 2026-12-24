"""A stand-in for Discord: a server with channels that remember their messages, and people who press buttons.

The tests using it run the real bot, with a real database and real sound files. Only Discord itself is made up.
"""

from __future__ import annotations

import itertools
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import MagicMock

import discord

POLLY_ID = 999
_ids = itertools.count(1000)


def not_found() -> discord.NotFound:
    return discord.NotFound(SimpleNamespace(status=404, reason="Not Found"), "gone")  # type: ignore[arg-type]


def forbidden() -> discord.Forbidden:
    return discord.Forbidden(SimpleNamespace(status=403, reason="Forbidden"), "no")  # type: ignore[arg-type]


def sent(files) -> list[str]:
    """The names of the files on a message. Like discord.py, closes them once they're sent."""
    names = [f.filename for f in files]
    for f in files:
        f.close()
    return names


def labels(view: discord.ui.View | None) -> list[str]:
    """What the buttons under a message say."""
    items = [getattr(item, "item", item) for item in view.children] if view else []
    return [item.label for item in items if isinstance(item, discord.ui.Button)]


class Message:
    def __init__(self, channel, content="", view=None, files=(), author_id=POLLY_ID, private=False):
        self.id = next(_ids)
        self.channel, self.content, self.view, self.files = channel, content, view, sent(files)
        self.guild = channel.guild if channel else None
        self.author = SimpleNamespace(id=author_id)
        self.flags = SimpleNamespace(ephemeral=private)
        self.type = discord.MessageType.default
        self.pinned = False

    @property
    def components(self):
        return [self.view] if self.view else []

    @property
    def labels(self) -> list[str]:
        return labels(self.view)

    async def edit(self, content=None, view=discord.utils.MISSING, attachments=None, allowed_mentions=None):
        if content is not None:
            self.content = content
        if view is not discord.utils.MISSING:
            self.view = view
        if attachments is not None:
            self.files = sent(attachments)

    async def delete(self):
        if not self.channel.may_delete:
            raise forbidden()
        if self not in self.channel.messages:
            raise not_found()
        self.channel.messages.remove(self)


class TextChannel(discord.TextChannel):
    """A real TextChannel as far as isinstance() can tell, but its messages are kept in a list."""

    def __init__(self, guild, name: str):
        self.id, self.name, self.guild = next(_ids), name, guild
        self.messages: list[Message] = []
        self.may_delete = True

    def permissions_for(self, _):
        return discord.Permissions.all()

    async def send(self, content="", view=None, files=(), silent=False):
        self.messages.append(Message(self, content, view, files))
        return self.messages[-1]

    def get_partial_message(self, message_id: int):
        gone = SimpleNamespace(edit=self._gone, delete=self._gone)
        return next((m for m in self.messages if m.id == message_id), gone)

    async def _gone(self, **_):
        raise not_found()

    async def history(self, limit=None, after=None):
        for message in [m for m in self.messages if after is None or m.id > after.id][:limit]:
            yield message


class VoiceChannel:
    mention = "#General"

    def __init__(self):
        self.members: list[MagicMock] = []

    def __str__(self):
        return "General"


class Guild:
    def __init__(self, *channels: str):
        self.id, self.name, self.me = next(_ids), "Game Night", SimpleNamespace(id=POLLY_ID)
        self.text_channels = [TextChannel(self, name) for name in channels]
        self.voice = VoiceChannel()
        self.members: dict[int, MagicMock] = {}
        self.voice_client = None

    def __getitem__(self, name: str) -> TextChannel:
        return next(c for c in self.text_channels if c.name == name)

    def get_channel(self, channel_id: int):
        return next((c for c in self.text_channels if c.id == channel_id), None)

    def get_member(self, user_id: int):
        return self.members.get(user_id)

    def add_member(self, name: str, manager: bool = False) -> MagicMock:
        member = MagicMock(spec=discord.Member)
        member.id, member.name, member.display_name, member.mention = next(_ids), name, name, f"@{name}"
        member.bot, member.guild, member.voice = False, self, None
        member.guild_permissions = discord.Permissions(manage_guild=manager)
        self.members[member.id] = member
        return member


class Press:
    """Someone pressing a button, picking from a menu or sending a form. `answers` is what only they see."""

    def __init__(self, user, message: Message | None = None):
        self.user, self.guild, self.guild_id, self.message = user, user.guild, user.guild.id, message
        self.type = discord.InteractionType.component
        self.created_at = datetime.now(UTC)
        self.answers: list[Message] = []
        self.form: discord.ui.Modal | None = None
        self.response = self.followup = self  # Discord splits these up; one object is enough here
        self._done = False

    @property
    def answer(self) -> str:
        """The last thing Polly told them."""
        return self.answers[-1].content

    def is_done(self) -> bool:
        return self._done

    def _answer_once(self) -> None:
        assert not self._done, "Discord refuses a second answer to the same press"
        self._done = True

    async def defer(self, ephemeral=False, thinking=False):
        self._answer_once()

    async def send_message(self, content, view=None, ephemeral=False):
        self._answer_once()
        self.answers.append(Message(None, content, view, private=ephemeral))

    async def edit_message(self, content=None, view=discord.utils.MISSING):
        self._answer_once()
        await self.message.edit(content=content, view=view)

    async def send_modal(self, form):
        self._answer_once()
        self.form = form

    async def send(self, content, view=None, ephemeral=False, file=None, files=()):
        assert self._done, "a follow-up only works after the first answer"
        self.answers.append(Message(None, content, view, [file] if file else files, private=ephemeral))

    async def edit_original_response(self, content=None, attachments=None, view=discord.utils.MISSING):
        assert self._done
        await self.message.edit(content=content, attachments=attachments, view=view)
