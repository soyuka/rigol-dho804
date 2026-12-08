from __future__ import annotations

import os
import time
from collections.abc import Callable

import numpy as np

from .transport import LanTransport, Transport, UsbtmcTransport

USBTMC_PATH = "/dev/usbtmc0"


def mdep_cmd(n: int) -> str:
    # the scope rejects :ACQ:MDEP 5000000 (error -222): it wants 5M / 500k
    if n % 1_000_000 == 0:
        return f"{n // 1_000_000}M"
    return f"{n // 1000}k"


def volts_from(raw: np.ndarray, pre: list[float]) -> np.ndarray:
    return (raw.astype(float) - pre[9] - pre[8]) * pre[7]


class Scope:
    def __init__(
        self,
        transport: Transport,
        chunk: int | None = None,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.transport = transport
        self.chunk = chunk if chunk is not None else transport.chunk
        self._sleep = sleep
        self._clock = clock

    @classmethod
    def auto(
        cls,
        host: str = "192.168.100.2",
        prefer_usb: bool = False,
        exists: Callable[[str], bool] = os.path.exists,
    ) -> Scope:
        if prefer_usb and exists(USBTMC_PATH):
            return cls(UsbtmcTransport(USBTMC_PATH))
        return cls(LanTransport(host))

    def w(self, cmd: str) -> None:
        self.transport.write(cmd)

    def q(self, cmd: str) -> str:
        return self.transport.query(cmd)

    def block(self, cmd: str) -> bytes:
        return self.transport.block(cmd)

    def idn(self) -> str:
        return self.q("*IDN?")

    def error(self) -> str:
        return self.q(":SYST:ERR?")

    def set_mdep(self, n: int) -> None:
        self.w(f":ACQ:MDEP {mdep_cmd(n)}")

    def timebase(self, scale: float, offset: float | None = None) -> None:
        # slow timebases (>= 100 ms/div) switch to roll mode and :SING no longer arms; 'OFF' is refused (-120)
        if scale >= 0.1:
            self.w(":TIM:ROLL 0")
        self.w(f":TIM:MAIN:SCAL {scale}")
        if offset is not None:
            # :TIM:MAIN:OFFS clamps at about 70 ms
            self.w(f":TIM:MAIN:OFFS {offset}")

    def trig_status(self) -> str:
        return self.q(":TRIG:STAT?")

    def wait_stop(self, timeout: float = 10.0, poll: float = 0.05) -> None:
        t = self._clock()
        while self.trig_status() != "STOP":
            if self._clock() - t >= timeout:
                raise TimeoutError("scope did not reach STOP")
            self._sleep(poll)

    def single(self, settle: float = 1.5, timeout: float = 2.5) -> None:
        # *OPC? stays 0 on this scope: without a pause it re-applies settings after :SING,
        # restarts the acquisition and the RAW memory is empty
        self._sleep(settle)
        self.w(":SING")
        t = self._clock()
        while self.trig_status() not in ("WAIT", "RUN"):
            if self._clock() - t >= timeout:
                raise TimeoutError("scope did not arm after :SING")
            self._sleep(0.05)

    def wait_acquired(self, timeout: float = 5.0, stable: float = 0.6) -> None:
        t = self._clock()
        while self.trig_status() == "STOP":
            if self._clock() - t > timeout:
                raise RuntimeError("scope does not leave STOP after :SING")
            self._sleep(0.002)
        # STOP shows up for ~0.3 s mid-acquisition: only trust one that holds
        while True:
            if self.trig_status() == "STOP":
                self._sleep(stable)
                if self.trig_status() == "STOP":
                    return
            if self._clock() - t > timeout:
                raise RuntimeError("no trigger after re-arm")
            self._sleep(0.005)

    def _chunk(self, s0: int, s1: int, tries: int = 4) -> bytes:
        for k in range(tries):
            try:
                # STOP before STAR: the scope ignores a STAR above the current STOP
                self.w(f":WAV:STOP {s1}")
                self.w(f":WAV:STAR {s0}")
                data = self.block(":WAV:DATA?")
                if len(data) == s1 - s0 + 1:
                    return data
                # truncated chunk with no visible error (CH1 at 4.75M points, 2026-11-17)
                self.w(":WAV:STAR 1")
            except TimeoutError:
                # usbtmc loses a read now and then (2026-11-13): clear, then read the chunk again
                clear = getattr(self.transport, "clear", None)
                if clear is not None:
                    clear()
                if k == tries - 1:
                    raise
        raise OSError(f"chunk {s0}-{s1} still truncated after {tries} tries")

    def raw_bytes(self, ch: int) -> tuple[np.ndarray, list[float]]:
        self.w(f":WAV:SOUR CHAN{ch}")
        self.w(":WAV:MODE RAW")
        self.w(":WAV:FORM BYTE")
        pre = [float(x) for x in self.q(":WAV:PRE?").split(",")]
        # pre[2] only reflects the current STAR/STOP window (100000 with MDEP 5M)
        n = int(float(self.q(":ACQ:MDEP?")))
        parts: list[np.ndarray] = []
        # the scope ignores STAR > current STOP and STOP < current STAR: restart from STAR 1
        self.w(":WAV:STAR 1")
        for s0 in range(1, n + 1, self.chunk):
            parts.append(np.frombuffer(self._chunk(s0, min(n, s0 + self.chunk - 1)), dtype=np.uint8))
        return np.concatenate(parts), pre

    def volts(self, ch: int) -> tuple[float, np.ndarray]:
        raw, pre = self.raw_bytes(ch)
        return pre[4], volts_from(raw, pre)

    def screenshot(self, fmt: str = "PNG") -> bytes:
        # UNTESTED on the hardware
        return self.block(f":DISP:DATA? {fmt}")
