# Reused from the Week 2 delivery harness (src/delivery_harness/world.py). Only the logger name changed.
"""MCP client for anything the harness talks to: the world, and the relay.

The harness never guesses a tool schema. `tools/list` on the world is the
authority (the contract guide says so explicitly, and the brief and the website
have already disagreed on tool names once).
"""

from __future__ import annotations

import asyncio
import json
import logging
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import Any

import httpx2
from mcp import ClientSession
from mcp.client.streamable_http import create_mcp_http_client, streamable_http_client  # pyright: ignore[reportPrivateImportUsage]

log = logging.getLogger("desk.world")


class WorldError(RuntimeError):
    """A tool call that did not return usable output."""


def _streams(streams: Any) -> tuple[Any, Any]:
    """TransportStreams is either a 2-tuple or an object with read/write streams."""
    if hasattr(streams, "read_stream"):
        return streams.read_stream, streams.write_stream
    if isinstance(streams, (tuple, list)):
        return streams[0], streams[1]
    raise WorldError(f"unexpected transport streams: {type(streams)!r}")


def parse_result(result: Any) -> Any:
    """Flatten a CallToolResult into python data.

    The world returns JSON text blocks. Some tools return a single object, some
    return a list. Anything that is not JSON is returned as text so the caller
    sees the raw answer instead of a parse error.
    """
    if getattr(result, "is_error", False) or getattr(result, "isError", False):
        raise WorldError(_text_of(result) or "tool returned isError")

    blocks = getattr(result, "structured_content", None) or getattr(result, "structuredContent", None)
    if blocks:
        if isinstance(blocks, dict) and len(blocks) == 1 and "result" in blocks:
            return blocks["result"]
        return blocks

    text = _text_of(result)
    if text is None:
        return None
    try:
        return json.loads(text)
    except (json.JSONDecodeError, TypeError):
        return text


def _transient(parsed: Any) -> bool:
    """True when a tool answered with a temporary outage instead of a result."""
    if not isinstance(parsed, dict):
        return False
    err = parsed.get("error")
    code = err.get("code") if isinstance(err, dict) else err
    status = parsed.get("status")
    if isinstance(err, dict) and err.get("status") is not None:
        status = err.get("status")
    return str(code or "").lower() in {"service_unavailable", "unavailable"} or str(status) == "503"


def _text_of(result: Any) -> str | None:
    content = getattr(result, "content", None) or []
    parts = []
    for block in content:
        t = getattr(block, "text", None)
        if t:
            parts.append(t)
    return "\n".join(parts) if parts else None


OPEN_TIMEOUT_S = 30.0  # a world that does not answer the handshake in this time is not answering


@dataclass
class McpEndpoint:
    """One authenticated MCP connection, opened once and reused."""

    url: str
    token: str
    name: str = "world"
    session: ClientSession | None = None
    tools: dict[str, Any] = field(default_factory=dict)
    _owner: asyncio.Task[None] | None = field(default=None, repr=False)
    _stop: asyncio.Event | None = field(default=None, repr=False)

    async def open(self) -> "McpEndpoint":
        """Open the connection in a task of its own.

        The MCP transport runs its HTTP requests in a task group owned by the task that opens it.
        When a request fails there (a ReadTimeout from a stalled server), the group cancels its
        owner. Owned by the caller, that cancelled the relay loop and stopped the harness. Owned
        by this task, it only ends this connection; calls then fail and their callers reconnect.
        """
        ready: asyncio.Future[ClientSession] = asyncio.get_running_loop().create_future()
        self._stop = asyncio.Event()
        self._owner = asyncio.create_task(self._own(ready, self._stop), name=f"mcp-{self.name}")
        try:
            async with asyncio.timeout(OPEN_TIMEOUT_S):
                self.session = await asyncio.shield(ready)
                for attempt in range(3):
                    try:
                        await self.refresh_tools()
                        break
                    except Exception as exc:
                        # 19 Dec: the relay refused tools/list now and then ("Server returned an error response")
                        # and the harness died at start-up. Ask again; with no list the calls still work.
                        log.warning("%s tools/list failed (try %d): %s", self.name, attempt + 1, _first_error(exc))
                        await asyncio.sleep(1.0 + attempt)
        except BaseException:
            await self.close()
            raise
        return self

    async def _own(self, ready: "asyncio.Future[ClientSession]", stop: asyncio.Event) -> None:
        client = create_mcp_http_client(
            headers={"Authorization": f"Bearer {self.token}"},
            timeout=httpx2.Timeout(120.0),
        )
        try:
            async with client, streamable_http_client(self.url, http_client=client) as streams:
                read, write = _streams(streams)
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    if not ready.done():
                        ready.set_result(session)
                    await stop.wait()
        except BaseException as exc:
            if not ready.done():
                if isinstance(exc, Exception):
                    ready.set_exception(exc)
                else:
                    ready.cancel()
            if not isinstance(exc, (Exception, asyncio.CancelledError)):
                raise
            if isinstance(exc, Exception):
                log.warning("%s connection ended: %s", self.name, _first_error(exc))
        finally:
            self.session = None

    @property
    def alive(self) -> bool:
        return self.session is not None and self._owner is not None and not self._owner.done()

    async def refresh_tools(self) -> dict[str, Any]:
        if self.session is None:
            return {}
        listing = await self.session.list_tools()
        self.tools = {t.name: t for t in getattr(listing, "tools", [])}
        log.info("%s exposes %d tools: %s", self.name, len(self.tools), ", ".join(sorted(self.tools)))
        return self.tools

    async def call(self, tool: str, arguments: dict[str, Any] | None = None, *, attempts: int = 6) -> Any:
        if self.session is None:
            raise WorldError("endpoint is not open")
        args = arguments or {}
        last: Exception | None = None
        for attempt in range(1, attempts + 1):
            try:
                result = await self._call_once(tool, args)
                parsed = parse_result(result)
                if _transient(parsed):
                    # The help desk outage answers as data ({"error": "service_unavailable", "status": 503}),
                    # not as an MCP error. Retry it with the same arguments, so the same idempotency key.
                    raise WorldError(f"503 service_unavailable from {tool}")
                return parsed
            except WorldError as exc:
                last = exc
                msg = str(exc).lower()
                # 503s and transient upstream errors are expected in the shift.
                if not any(s in msg for s in ("503", "unavailable", "timeout", "transient")):
                    raise
            except Exception as exc:  # transport level
                last = exc
            if attempt < attempts:
                await asyncio.sleep(min(0.4 * 2 ** attempt, 8.0))  # about 20 s in all, inside the 60 s deliver budget
        raise WorldError(f"{tool} failed after {attempts} attempts: {last}")

    async def _call_once(self, tool: str, args: dict[str, Any]) -> Any:
        session, owner = self.session, self._owner
        if session is None or (owner is not None and owner.done()):
            raise WorldError(f"{self.name} connection is closed")
        if owner is None:  # a session handed in directly, as the tests do
            return await session.call_tool(tool, args)
        call = asyncio.ensure_future(session.call_tool(tool, args))
        done, _ = await asyncio.wait({call, owner}, return_when=asyncio.FIRST_COMPLETED)
        if call in done:
            return call.result()
        call.cancel()
        raise WorldError(f"{self.name} connection ended during {tool}")

    async def close(self) -> None:
        owner, stop, was_up = self._owner, self._stop, self.session is not None
        self.session = None
        if stop is not None:
            stop.set()
        if owner is not None and not owner.done():
            try:
                if not was_up:  # still in the handshake: nothing to close politely
                    raise TimeoutError
                await asyncio.wait_for(asyncio.shield(owner), 5.0)
            except BaseException:
                owner.cancel()
                await asyncio.gather(owner, return_exceptions=True)

    def schema(self, tool: str) -> dict[str, Any]:
        t = self.tools.get(tool)
        return getattr(t, "input_schema", None) or getattr(t, "inputSchema", None) or {}


def _first_error(exc: BaseException) -> str:
    while isinstance(exc, BaseExceptionGroup) and exc.exceptions:
        exc = exc.exceptions[0]
    return f"{type(exc).__name__}: {exc}"


@asynccontextmanager
async def endpoint(url: str, token: str, name: str = "world"):
    ep = McpEndpoint(url=url, token=token, name=name)
    await ep.open()
    try:
        yield ep
    finally:
        await ep.close()
