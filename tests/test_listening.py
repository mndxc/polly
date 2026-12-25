"""Hooking into a voice connection, with the real voice add-on and a made-up connection."""

import socket
import time
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from discord.ext.voice_recv.reader import AudioReader

from polly import recorder


@pytest.fixture
def connection():
    """A voice connection whose socket is connected, as discord.py's is, to somewhere that just listens."""
    with (socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as discord_side,
          socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as ours):
        discord_side.bind(("127.0.0.1", 0))
        address, port = discord_side.getsockname()
        ours.connect((address, port))
        vc = MagicMock(mode="aead_xchacha20_poly1305_rtpsize", secret_key=bytes(32), _ssrc_to_id={10: 1})
        vc.guild._voice_state_for.return_value = None
        vc._connection = SimpleNamespace(socket=ours, endpoint_ip=address, voice_port=port, dave_session=None,
                                         add_socket_listener=MagicMock(), remove_socket_listener=MagicMock())

        def listen(sink):
            sink._voice_client = vc
            vc._reader = AudioReader(sink, vc)
            vc._reader.start()

        vc.listen = listen
        yield vc
        vc._reader.stop()


def test_listening_doesnt_keep_the_processor_busy(connection):
    recorder.listen(connection, recorder.VoiceBuffer())
    time.sleep(0.1)  # let its threads settle
    before = time.process_time()
    time.sleep(0.5)
    assert time.process_time() - before < 0.25  # it was all of it: the add-on's keepalive retried non-stop on a Mac


def test_packets_reach_the_buffer(connection):
    buffer = recorder.VoiceBuffer()
    recorder.listen(connection, buffer)
    for ssrc, padding, data in [(10, False, b"voice"), (10, True, b"voice\x00\x02"), (99, False, b"who's this?")]:
        connection._reader.packet_router.feed_rtp(
            SimpleNamespace(ssrc=ssrc, sequence=1, timestamp=0, decrypted_data=data, padding=padding))
    ((user, packets),) = buffer.snapshot_by_user()
    assert user == 1 and [p.opus for p in packets] == [b"voice", b"voice"]
    assert buffer.counts.unknown_speaker == 1 and buffer.counts.padding_removed == 1
