import os

import numpy as np
import pytest

from dho804 import LanTransport, Scope, UsbtmcTransport
from dho804.scope import volts_from
from fakes import FakeTransport

def _clock():
    n = [0.0]

    def c():
        n[0] += 0.5
        return n[0]

    return c


PRE = "0,0,100,1,2e-9,0,0,0.04,-3,127"


def make(extra=None, data=None, n=10, chunk=4):
    data = bytes(range(n)) if data is None else data
    state = {"stat": "STOP"}

    def handler(cmd):
        if extra and cmd in extra:
            return extra[cmd]() if callable(extra[cmd]) else extra[cmd]
        if cmd == ":TRIG:STAT?":
            return state["stat"]
        if cmd == ":ACQ:MDEP?":
            return str(n)
        if cmd == ":WAV:PRE?":
            return PRE
        if cmd == ":WAV:DATA?":
            lo = int(handler.star) - 1
            hi = int(handler.stop)
            return data[lo:hi]
        return None

    handler.star = handler.stop = 0
    t = FakeTransport()
    orig_write = t.write

    def write(cmd):
        if cmd.startswith(":WAV:STAR "):
            handler.star = int(cmd.split()[1])
        if cmd.startswith(":WAV:STOP "):
            handler.stop = int(cmd.split()[1])
        orig_write(cmd)

    t.write = write
    t.handler = handler
    t.chunk = chunk
    return Scope(t, sleep=lambda s: None, clock=_clock()), t, handler


def test_idn_error():
    s, t, h = make({"*IDN?": "RIGOL", ":SYST:ERR?": '0,"No error"'})
    assert s.idn() == "RIGOL"
    assert s.error() == '0,"No error"'


def test_raw_bytes_sequence_and_data():
    s, t, h = make()
    arr, pre = s.raw_bytes(2)
    assert arr.dtype == np.uint8
    assert arr.tolist() == list(range(10))
    assert pre[7] == 0.04
    assert t.writes == [
        ":WAV:SOUR CHAN2",
        ":WAV:MODE RAW",
        ":WAV:FORM BYTE",
        ":WAV:PRE?",
        ":ACQ:MDEP?",
        ":WAV:STAR 1",
        ":WAV:STOP 4",
        ":WAV:STAR 1",
        ":WAV:DATA?",
        ":WAV:STOP 8",
        ":WAV:STAR 5",
        ":WAV:DATA?",
        ":WAV:STOP 10",
        ":WAV:STAR 9",
        ":WAV:DATA?",
    ]


def test_star1_reset_precedes_first_chunk_and_stop_before_star():
    s, t, h = make()
    s.raw_bytes(1)
    w = t.writes
    first_stop = w.index(":WAV:STOP 4")
    assert w[first_stop - 1] == ":WAV:STAR 1"
    for i, c in enumerate(w):
        if c.startswith(":WAV:STAR ") and i > first_stop - 1 and c != ":WAV:STAR 1":
            assert w[i - 1].startswith(":WAV:STOP ")


def test_truncated_chunk_retried_with_star1_reset():
    calls = {"n": 0}
    s, t, h = make(n=4, chunk=4)
    good = h

    def handler(cmd):
        if cmd == ":WAV:DATA?":
            calls["n"] += 1
            if calls["n"] == 1:
                return b"\x00\x01"
        return good(cmd)

    t.handler = handler
    arr, _ = s.raw_bytes(1)
    assert arr.tolist() == [0, 1, 2, 3]
    w = t.writes
    first = w.index(":WAV:DATA?")
    assert w[first + 1 : first + 4] == [":WAV:STAR 1", ":WAV:STOP 4", ":WAV:STAR 1"]


def test_truncated_always_raises():
    s, t, h = make(n=4)
    t.handler = lambda cmd: b"\x00" if cmd == ":WAV:DATA?" else h(cmd)
    with pytest.raises(IOError):
        s.raw_bytes(1)


def test_timeout_clears_and_retries():
    calls = {"n": 0}
    s, t, h = make(n=4)

    def handler(cmd):
        if cmd == ":WAV:DATA?":
            calls["n"] += 1
            if calls["n"] == 1:
                return TimeoutError()
        return h(cmd)

    t.handler = handler
    arr, _ = s.raw_bytes(1)
    assert arr.tolist() == [0, 1, 2, 3]
    assert t.cleared == 1


def test_timeout_reraised_on_last_try():
    s, t, h = make(n=4)
    t.handler = lambda cmd: TimeoutError() if cmd == ":WAV:DATA?" else h(cmd)
    with pytest.raises(TimeoutError):
        s.raw_bytes(1)
    assert t.cleared == 4


def test_volts_known_preamble():
    pre = [float(x) for x in PRE.split(",")]
    v = volts_from(np.array([0, 127, 255], dtype=np.uint8), pre)
    np.testing.assert_allclose(v, [(0 - 127 + 3) * 0.04, (127 - 127 + 3) * 0.04, (255 - 127 + 3) * 0.04])


def test_volts_returns_xinc():
    s, t, h = make(n=4)
    xinc, v = s.volts(1)
    assert xinc == 2e-9
    np.testing.assert_allclose(v, (np.arange(4) - 127 + 3) * 0.04)


def test_wait_stop_timeout():
    s, t, h = make({":TRIG:STAT?": "RUN"})
    with pytest.raises(TimeoutError):
        s.wait_stop(timeout=0.0)


def test_single_waits_for_wait_or_run():
    seq = iter(["STOP", "WAIT"])
    s, t, h = make({":TRIG:STAT?": lambda: next(seq)})
    s.single()
    assert t.writes[0] == ":SING"
    assert t.writes.count(":TRIG:STAT?") == 2


def test_wait_acquired_ignores_transient_stop():
    seq = iter(["RUN", "STOP", "RUN", "STOP", "STOP", "STOP"])
    s, t, h = make({":TRIG:STAT?": lambda: next(seq)})
    s.wait_acquired(timeout=1000)


def test_screenshot():
    s, t, h = make({":DISP:DATA? PNG": b"\x89PNG"})
    assert s.screenshot() == b"\x89PNG"


def test_auto_uses_usb_only_when_asked_and_present():
    s = Scope.auto(prefer_usb=True, exists=lambda p: p == "/dev/usbtmc0")
    assert isinstance(s.transport, UsbtmcTransport)


def test_auto_lan_when_absent_or_not_preferred():
    s = Scope.auto(host="1.2.3.4", exists=lambda p: False)
    assert isinstance(s.transport, LanTransport) and s.transport.host == "1.2.3.4"
    s = Scope.auto(exists=lambda p: True)
    assert isinstance(s.transport, LanTransport)


def test_chunk_defaults_by_transport():
    assert Scope(UsbtmcTransport()).chunk == 100000
    assert Scope(LanTransport()).chunk == 250000


def test_mdep_cmd():
    from dho804.scope import mdep_cmd

    assert mdep_cmd(5_000_000) == "5M"
    assert mdep_cmd(500_000) == "500k"
    assert mdep_cmd(25_000_000) == "25M"


def test_point_count_from_mdep_not_preamble():
    s, t, h = make(n=10, chunk=100)
    arr, pre = s.raw_bytes(1)
    assert pre[2] == 100 and len(arr) == 10


def test_single_settles_before_sing():
    sleeps = []
    t = FakeTransport(lambda c: "WAIT")
    s = Scope(t, sleep=sleeps.append)
    s.single()
    assert sleeps[0] == 1.5 and t.writes[0] == ":SING"


def test_timebase_roll_off_only_for_slow_scales():
    t = FakeTransport()
    s = Scope(t)
    s.timebase(0.0035)
    assert ":TIM:ROLL 0" not in t.writes
    s.timebase(0.1)
    assert t.writes[-2:] == [":TIM:ROLL 0", ":TIM:MAIN:SCAL 0.1"]


def test_set_mdep():
    t = FakeTransport()
    Scope(t).set_mdep(5_000_000)
    assert t.writes == [":ACQ:MDEP 5M"]


def test_wait_acquired_needs_stable_stop():
    seq = iter(["RUN", "STOP", "RUN", "STOP", "STOP"])
    sleeps = []
    t = FakeTransport(lambda c: next(seq))
    Scope(t, sleep=sleeps.append).wait_acquired()
    assert sleeps.count(0.6) == 2


def test_wait_acquired_never_leaves_stop():
    now = [0.0]

    def sleep(d):
        now[0] += d

    t = FakeTransport(lambda c: "STOP")
    with pytest.raises(RuntimeError):
        Scope(t, sleep=sleep, clock=lambda: now[0]).wait_acquired(timeout=1.0)
