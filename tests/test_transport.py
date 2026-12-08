import pytest

from dho804 import LanTransport
from fakes import FakeSocket

BLOCK = b"#9000000010" + b"0123456789"


def lan(chunks):
    sock = FakeSocket(chunks)
    calls = []

    def connect(addr, timeout):
        calls.append((addr, timeout))
        return sock

    return LanTransport(connect=connect), sock, calls


def test_lan_connects_lazily_with_defaults():
    t, sock, calls = lan([b"x\n"])
    assert calls == []
    t.query("*IDN?")
    assert calls == [(("192.168.100.2", 5555), 10)]


def test_lan_write_and_query():
    t, sock, _ = lan([b"RIGOL,DHO804\n"])
    t.write(":STOP")
    assert t.query("*IDN?") == "RIGOL,DHO804"
    assert sock.sent == [b":STOP\n", b"*IDN?\n"]


def test_lan_block_split_across_many_recv():
    stream = [BLOCK[i : i + 3] for i in range(0, len(BLOCK), 3)] + [b"\n"]
    t, sock, _ = lan(stream)
    assert t.block(":WAV:DATA?") == b"0123456789"
    assert sock.chunks == []


def test_lan_block_rejects_non_block():
    t, _, _ = lan([b"abc\n"])
    with pytest.raises(ValueError):
        t.block(":X?")


def test_lan_disconnect():
    t, _, _ = lan([b"#9000000010", b"012"])
    with pytest.raises(ConnectionError):
        t.block(":X?")


def test_lan_reset_reconnects():
    t, sock, calls = lan([b"a\n", b"b\n"])
    t.query("*IDN?")
    t.reset()
    assert sock.closed
    t.query("*IDN?")
    assert len(calls) == 2
