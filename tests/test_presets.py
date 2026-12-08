from dho804 import presets
from fakes import FakeTransport
from dho804 import Scope


def scope():
    t = FakeTransport()
    return Scope(t, sleep=lambda s: None), t


def test_can_bus_prob_before_trigger_level():
    s, t = scope()
    presets.can_bus(s)
    assert ":CHAN1:PROB 10" in t.writes
    assert t.writes.index(":CHAN1:PROB 10") < t.writes.index(":TRIG:EDGE:LEV 3.0")
    assert ":TIM:MAIN:SCAL 5e-05" in t.writes


def test_rgb_video_all_channels_on_before_trigger():
    s, t = scope()
    presets.rgb_video(s)
    for ch in range(1, 5):
        assert f":CHAN{ch}:DISP ON" in t.writes
    assert t.writes.index(":CHAN4:PROB 10") < t.writes.index(":TRIG:PULS:LEV 0.2")
