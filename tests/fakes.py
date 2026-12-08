from __future__ import annotations

from collections.abc import Callable


class FakeSocket:
    def __init__(self, chunks: list[bytes]) -> None:
        self.chunks = [bytes(c) for c in chunks]
        self.sent: list[bytes] = []
        self.recv_sizes: list[int] = []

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


class FakeUsbIO:
    def __init__(self, reads: list[bytes | type[BaseException]]) -> None:
        self.reads = list(reads)
        self.log: list[tuple] = []

    def open(self, path: str) -> int:
        self.log.append(("open", path))
        return 7

    def ioctl(self, fd: int, request: int, arg: bytes | int = 0) -> None:
        self.log.append(("ioctl", request, arg))

    def read(self, fd: int, n: int) -> bytes:
        self.log.append(("read", n))
        if not self.reads:
            raise TimeoutError
        item = self.reads.pop(0)
        if isinstance(item, type):
            raise item
        return item

    def write(self, fd: int, data: bytes) -> None:
        self.log.append(("write", data))

    def close(self, fd: int) -> None:
        self.log.append(("close",))


class FakeTransport:
    chunk = 4

    def __init__(self, handler: Callable[[str], bytes | str | BaseException | None] | None = None) -> None:
        self.handler = handler or (lambda cmd: None)
        self.writes: list[str] = []
        self.cleared = 0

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

    def clear(self) -> None:
        self.cleared += 1
