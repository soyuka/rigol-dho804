from __future__ import annotations

from .scope import Scope, mdep_cmd


def can_bus(scope: Scope, tscale: float = 50e-6, level: float = 3.0) -> None:
    for ch in range(1, 5):
        scope.w(f":CHAN{ch}:DISP ON")
    for ch in (1, 2):
        # :CHANn:PROB? reads 1 after a reboot even with a physical x10 probe: always set it
        scope.w(f":CHAN{ch}:PROB 10")
        scope.w(f":CHAN{ch}:SCAL 1")
        scope.w(f":CHAN{ch}:OFFS -2.5")
        scope.w(f":CHAN{ch}:COUP DC")
    scope.w(f":TIM:MAIN:SCAL {tscale}")
    scope.w(f":TIM:MAIN:OFFS {4 * tscale}")
    scope.w(":TRIG:MODE EDGE")
    scope.w(":TRIG:EDGE:SOUR CHAN1")
    scope.w(":TRIG:EDGE:SLOP POS")
    scope.w(f":TRIG:EDGE:LEV {level}")
    scope.w(":TRIG:SWE NORM")


def rgb_video(scope: Scope, mdep: int = 5_000_000, tscale: float = 0.0035) -> None:
    scope.w(":STOP")
    # all 4 channels ON is required: firmware bug, in RAW with CH1 off the data is attributed to the wrong channels
    for ch in (1, 2, 3, 4):
        scope.w(f":CHAN{ch}:DISP ON")
        scope.w(f":CHAN{ch}:PROB 10")
    for ch in (1, 2, 3):
        scope.w(f":CHAN{ch}:SCAL 0.2")
        scope.w(f":CHAN{ch}:OFFS -0.6")
    scope.w(":CHAN4:SCAL 2")
    # after PROB: the trigger level is rescaled when the probe changes
    for cmd in (
        ":TRIG:MODE PULS",
        ":TRIG:PULS:SOUR CHAN1",
        ":TRIG:PULS:POL NEG",
        ":TRIG:PULS:WHEN GRE",
        ":TRIG:PULS:LWID 1e-5",
        ":TRIG:PULS:LEV 0.2",
    ):
        scope.w(cmd)
    scope.timebase(tscale)
    scope.w(f":ACQ:MDEP {mdep_cmd(mdep)}")
