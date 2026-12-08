from __future__ import annotations

import fcntl
import os
import socket
import struct
import time
from collections.abc import Callable
from typing import Protocol

USB_READ = 1 << 14
USBTMC_CLEAR = (ord("[") << 8) | 2
USBTMC_SET_TIMEOUT = 0x40045B0A


class Transport(Protocol):
    chunk: int

    def write(self, cmd: str) -> None: ...
    def query(self, cmd: str) -> str: ...
    def block(self, cmd: str) -> bytes: ...


def parse_block_header(buf: bytes) -> int | None:
    if len(buf) < 2:
        return None
    nd = int(buf[1:2])
    if len(buf) < 2 + nd:
        return None
    return 2 + nd + int(buf[2 : 2 + nd])


class LanTransport:
    chunk = 250000

    def __init__(
        self,
        host: str = "192.168.100.2",
        port: int = 5555,
        timeout: float = 10,
        connect: Callable[[tuple[str, int], float], socket.socket] = socket.create_connection,
    ) -> None:
        self.host = host
        self.port = port
        self.timeout = timeout
        self._connect = connect
        self._sock: socket.socket | None = None

    def _conn(self) -> socket.socket:
        if self._sock is None:
            self._sock = self._connect((self.host, self.port), self.timeout)
        return self._sock

    def _readn(self, n: int) -> bytes:
        s, buf = self._conn(), bytearray()
        while len(buf) < n:
            c = s.recv(min(65536, n - len(buf)))
            if not c:
                raise ConnectionError("scope disconnected")
            buf += c
        return bytes(buf)

    def _readline(self) -> bytes:
        s, buf = self._conn(), b""
        while not buf.endswith(b"\n"):
            c = s.recv(1)
            if not c:
                raise ConnectionError("scope disconnected")
            buf += c
        return buf

    def write(self, cmd: str) -> None:
        self._conn().sendall(cmd.encode() + b"\n")

    def query(self, cmd: str) -> str:
        self.write(cmd)
        return self._readline().decode(errors="replace").strip()

    def block(self, cmd: str) -> bytes:
        self.write(cmd)
        if self._readn(1) != b"#":
            raise ValueError("IEEE 488.2 block expected")
        ndigits = int(self._readn(1))
        length = int(self._readn(ndigits))
        data = self._readn(length)
        self._readn(1)
        return data


class OsUsbtmcIO:
    def open(self, path: str) -> int:
        return os.open(path, os.O_RDWR)

    def ioctl(self, fd: int, request: int, arg: bytes | int = 0) -> None:
        fcntl.ioctl(fd, request, arg)

    def read(self, fd: int, n: int) -> bytes:
        return os.read(fd, n)

    def write(self, fd: int, data: bytes) -> None:
        os.write(fd, data)

    def close(self, fd: int) -> None:
        os.close(fd)


class UsbtmcTransport:
    chunk = 100000

    def __init__(
        self,
        path: str = "/dev/usbtmc0",
        io: OsUsbtmcIO | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.path = path
        self._io = io or OsUsbtmcIO()
        self._sleep = sleep

    def clear(self) -> None:
        fd = self._io.open(self.path)
        try:
            self._io.ioctl(fd, USBTMC_CLEAR)
        finally:
            self._io.close(fd)

    def _exchange(self, cmd: str, read: bool) -> bytes | None:
        io = self._io
        fd = io.open(self.path)
        try:
            io.ioctl(fd, USBTMC_SET_TIMEOUT, struct.pack("I", 3000))
            io.write(fd, cmd.encode() + b"\n")
            if not read:
                return None
            buf = b""
            while True:
                # reads of 16 KiB max: bigger and usbtmc blocks then the scope crashes (2026-10-28)
                buf += io.read(fd, USB_READ)
                if buf.startswith(b"#") and len(buf) > 2:
                    total = parse_block_header(buf)
                    if total is not None and len(buf) >= total:
                        # the trailing \n may come in a separate transfer: left unread it desyncs the next read
                        if len(buf) == total:
                            try:
                                io.read(fd, USB_READ)
                            except TimeoutError:
                                pass
                        nd = int(buf[1:2])
                        return buf[2 + nd : total]
                elif buf.endswith(b"\n"):
                    return buf
        finally:
            io.close(fd)

    def write(self, cmd: str) -> None:
        self._exchange(cmd, False)
        # usb write needs ~50 ms before the next command
        self._sleep(0.05)

    def query(self, cmd: str) -> str:
        data = self._exchange(cmd, True)
        assert data is not None
        return data.decode(errors="replace").strip()

    def block(self, cmd: str) -> bytes:
        data = self._exchange(cmd, True)
        assert data is not None
        return data
