"""The soundboard channel: posting it, keeping it up to date, and keeping it tidy."""

import pytest

from polly import panel, player

from .fake_discord import Guild, Message, Press


@pytest.fixture
def board(server):
    return server["soundboard"]


async def test_a_new_server_gets_a_soundboard_by_itself(polly, server, board):
    await polly.on_guild_join(server)
    start, sounds = board.messages
    assert "Polly soundboard" in start.content and "Clip that" in start.labels
    assert "No sounds yet" in sounds.content
    assert not server["general"].messages


async def test_it_isnt_posted_twice(polly, server, board):
    await polly.set_up_soundboard(server)
    await polly.set_up_soundboard(server)
    assert len(board.messages) == 2


async def test_a_server_without_the_channel_is_left_alone(polly):
    guild = Guild("general")
    await polly.set_up_soundboard(guild)
    assert not guild["general"].messages


async def test_buttons_follow_the_sounds(polly, server, board, add_sound):
    await polly.set_up_soundboard(server)
    first = add_sound("zebra")
    add_sound("airhorn")
    await polly.refresh_panels(server)
    assert board.messages[1].labels == ["zebra", "airhorn"]  # in the order they were added
    polly.library.rename(server.id, first.id, "aardvark")
    await polly.refresh_panels(server)
    assert board.messages[1].labels == ["aardvark", "airhorn"]  # renaming doesn't move a button
    assert len(board.messages) == 2  # updated, not posted again


async def test_a_second_page_comes_and_goes(polly, server, board, add_sound):
    sounds = [add_sound(f"sound {i}", seconds=0.1) for i in range(panel.PAGE_SIZE + 1)]
    await polly.set_up_soundboard(server)
    assert [len(m.labels) for m in board.messages[1:]] == [25, 1]
    polly.library.delete(server.id, sounds[0].id)
    await polly.refresh_panels(server)
    assert [len(m.labels) for m in board.messages[1:]] == [25]


async def test_a_deleted_page_is_posted_again(polly, server, board, add_sound):
    add_sound("airhorn")
    await polly.set_up_soundboard(server)
    await board.messages[1].delete()
    await polly.refresh_panels(server)
    assert board.messages[1].labels == ["airhorn"]


async def test_posting_it_again_replaces_the_old_one(polly, server, board):
    await polly.set_up_soundboard(server)
    old = list(board.messages)
    await polly.post_panel(board, server)
    assert len(board.messages) == 2 and not set(old) & set(board.messages)


async def test_a_deleted_channel_is_forgotten(polly, server):
    await polly.set_up_soundboard(server)
    server.text_channels.clear()
    await polly.refresh_panels(server)
    assert polly.library.panels(server.id) == []


async def test_chat_below_the_soundboard_is_removed_but_nothing_older(polly, server, board):
    older = await board.send("we were here first")
    await polly.set_up_soundboard(server)
    pinned, chat = await board.send("keep me"), await board.send("hello?")
    pinned.pinned = True
    await polly.tidy_all(server)
    assert older in board.messages and pinned in board.messages and chat not in board.messages
    assert len(board.messages) == 4  # the soundboard's own two messages stay


async def test_only_other_peoples_messages_in_that_channel_are_tidied(polly, server, board, monkeypatch):
    monkeypatch.setattr("polly.soundboard.TIDY_AFTER_SECONDS", 0)
    await polly.set_up_soundboard(server)
    chat, own, elsewhere = (Message(board, "hi", author_id=5), Message(board, "a page"),
                            Message(server["general"], "hi", author_id=5))
    board.messages += [chat, own]
    server["general"].messages.append(elsewhere)
    for message in (chat, own, elsewhere):
        await polly.on_message(message)
    for task in list(polly._tasks):
        await task
    assert chat not in board.messages and own in board.messages and elsewhere in server["general"].messages


async def test_without_permission_to_delete_it_carries_on(polly, server, board, caplog):
    await polly.set_up_soundboard(server)
    board.may_delete = False
    chat = await board.send("hello?")
    await polly.tidy_all(server)
    assert chat in board.messages and "Manage Messages" in caplog.text


@pytest.mark.parametrize("playing", [True, False])
async def test_stop_button(polly, server, monkeypatch, playing):
    async def stop(_):
        return playing

    monkeypatch.setattr(player, "stop", stop)
    press = Press(server.add_member("robin"))
    await polly.stop_button_pressed(press)
    assert press.is_done() and [a.content for a in press.answers] == ([] if playing else
                                                                    ["Nothing is playing right now."])


async def test_help_and_add_buttons(polly, server):
    robin = server.add_member("robin")
    await polly.help_pressed(press := Press(robin))
    assert "How to use Polly" in press.answer and press.answers[0].flags.ephemeral
    await polly.add_button_pressed(press := Press(robin))
    assert isinstance(press.form, panel.AddSoundForm)
