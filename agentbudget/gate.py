"""The only way out of a sandbox: an HTTPS CONNECT proxy on a unix socket with a host allowlist.

The gate sees no content: it only copies the encrypted stream. Refused hosts are recorded, so
attempts to reach anything else can be audited. With `upstream` (host:port of another HTTPS
proxy) allowed connections go through that proxy, for example one that adds a stored API key.
"""
from __future__ import annotations

import asyncio
import threading
from pathlib import Path


class Gate:
    def __init__(self, socket_path: Path, allowed: tuple[str, ...], upstream: str | None = None):
        self.path = Path(socket_path)
        self.upstream = upstream
        self.allowed = frozenset(allowed)
        self.refused: list[str] = []
        self.opened = 0
        self._ready = threading.Event()

    def __enter__(self) -> "Gate":
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.unlink(missing_ok=True)
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        if not self._ready.wait(10):
            raise RuntimeError("gate did not start")
        return self

    def __exit__(self, *exc) -> None:
        self._loop.call_soon_threadsafe(self._stop.set)
        self._thread.join(5)
        self.path.unlink(missing_ok=True)

    def _run(self) -> None:
        asyncio.run(self._serve())        # cancels connections that are still open at the end

    async def _serve(self) -> None:
        self._loop, self._stop = asyncio.get_running_loop(), asyncio.Event()
        server = await asyncio.start_unix_server(self._handle, str(self.path))
        self._ready.set()
        await self._stop.wait()
        server.close()

    async def _handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        up_writer = None
        try:
            head = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), 30)
            method, target, _ = head.split(b"\r\n", 1)[0].decode("latin-1").split(" ", 2)
            if method != "CONNECT" or target not in self.allowed:
                self.refused.append(f"{method} {target}")
                writer.write(b"HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\n\r\n")
                await writer.drain()
                return
            host, port = (self.upstream or target).rsplit(":", 1)
            up_reader, up_writer = await asyncio.open_connection(host, int(port))
            if self.upstream:
                up_writer.write(f"CONNECT {target} HTTP/1.1\r\nHost: {target}\r\n\r\n".encode())
                await up_writer.drain()
                answer = await asyncio.wait_for(up_reader.readuntil(b"\r\n\r\n"), 30)
                if b" 200" not in answer.split(b"\r\n", 1)[0]:
                    writer.write(b"HTTP/1.1 502 Bad Gateway\r\nContent-Length: 0\r\n\r\n")
                    await writer.drain()
                    return
            self.opened += 1
            writer.write(b"HTTP/1.1 200 Connection established\r\n\r\n")
            await writer.drain()
            await asyncio.gather(self._pipe(reader, up_writer), self._pipe(up_reader, writer))
        except (OSError, ValueError, asyncio.IncompleteReadError, asyncio.LimitOverrunError,
                asyncio.TimeoutError):
            pass
        finally:
            writer.close()
            if up_writer:
                up_writer.close()

    @staticmethod
    async def _pipe(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            while data := await reader.read(65536):
                writer.write(data)
                await writer.drain()
        except OSError:
            pass
        finally:
            try:
                writer.write_eof()
            except OSError:
                pass
