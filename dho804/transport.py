from __future__ import annotations

import socket
from collections.abc import Callable
from typing import Protocol


class Transport(Protocol):
    chunk: int

    def write(self, cmd: str) -> None: ...
    def query(self, cmd: str) -> str: ...
    def block(self, cmd: str) -> bytes: ...
    def reset(self) -> None: ...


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

    def reset(self) -> None:
        if self._sock is not None:
            self._sock.close()
            self._sock = None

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
