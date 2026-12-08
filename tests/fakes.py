from __future__ import annotations

from collections.abc import Callable


class FakeSocket:
    def __init__(self, chunks: list[bytes]) -> None:
        self.chunks = [bytes(c) for c in chunks]
        self.sent: list[bytes] = []
        self.recv_sizes: list[int] = []
        self.closed = False

    def close(self) -> None:
        self.closed = True

    def sendall(self, data: bytes) -> None:
        self.sent.append(data)

    def recv(self, n: int) -> bytes:
        self.recv_sizes.append(n)
        if not self.chunks:
            return b""
        head = self.chunks[0]
        if len(head) > n:
            self.chunks[0] = head[n:]
            return head[:n]
        return self.chunks.pop(0)


class FakeTransport:
    chunk = 4

    def __init__(self, handler: Callable[[str], bytes | str | BaseException | None] | None = None) -> None:
        self.handler = handler or (lambda cmd: None)
        self.writes: list[str] = []
        self.resets = 0

    def write(self, cmd: str) -> None:
        self.writes.append(cmd)

    def query(self, cmd: str) -> str:
        self.writes.append(cmd)
        return self._answer(cmd)

    def block(self, cmd: str) -> bytes:
        self.writes.append(cmd)
        return self._answer(cmd)

    def _answer(self, cmd: str):
        r = self.handler(cmd)
        if isinstance(r, BaseException):
            raise r
        return r

    def reset(self) -> None:
        self.resets += 1
