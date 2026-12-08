import pytest

from dho804 import LanTransport, UsbtmcTransport
from fakes import FakeSocket, FakeUsbIO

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


def usb(reads, sleeps=None):
    io = FakeUsbIO(reads)
    return UsbtmcTransport(io=io, sleep=(sleeps.append if sleeps is not None else lambda s: None)), io


def test_usb_block_reads_16k_max():
    t, io = usb([BLOCK + b"\n"])
    assert t.block(":WAV:DATA?") == b"0123456789"
    assert ("read", 1 << 14) in io.log
    assert all(e[1] <= 1 << 14 for e in io.log if e[0] == "read")


def test_usb_block_across_reads_drains_separate_newline():
    t, io = usb([BLOCK[:7], BLOCK[7:], b"\n"])
    assert t.block(":WAV:DATA?") == b"0123456789"
    assert io.reads == []
    assert io.log[-1] == ("close",)


def test_usb_block_drain_tolerates_missing_newline():
    t, io = usb([BLOCK])
    assert t.block(":WAV:DATA?") == b"0123456789"


def test_usb_block_no_drain_when_newline_already_read():
    t, io = usb([BLOCK + b"\n", b"STALE"])
    t.block(":X?")
    assert io.reads == [b"STALE"]


def test_usb_query_text():
    t, io = usb([b"RIGOL", b",DHO804\n"])
    assert t.query("*IDN?") == "RIGOL,DHO804"
    assert ("write", b"*IDN?\n") in io.log


def test_usb_write_sleeps_50ms():
    sleeps = []
    t, io = usb([], sleeps)
    t.write(":STOP")
    assert sleeps == [0.05]
    assert ("write", b":STOP\n") in io.log
    assert ("ioctl", 0x40045B0A, b"\xb8\x0b\x00\x00") in io.log


def test_usb_clear_ioctl():
    t, io = usb([])
    t.clear()
    assert ("ioctl", (ord("[") << 8) | 2, 0) in io.log
    assert io.log[-1] == ("close",)


def test_usb_closes_fd_on_timeout():
    t, io = usb([])
    with pytest.raises(TimeoutError):
        t.query("*IDN?")
    assert io.log[-1] == ("close",)
