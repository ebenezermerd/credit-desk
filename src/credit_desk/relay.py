"""The relay transport: this app connects out to Sim Hours, so it needs no public address.

Adapted from the Week 2 delivery harness (src/delivery_harness/relay.py). What changed:
* Items are logged by id and tool only. start_session carries the world token.
* An item is not acknowledged before its work is saved. If this process dies, Sim Hours offers the same
  message again after 30 seconds, and the saved state turns the repeat into a resume.
"""

from __future__ import annotations

import asyncio
import logging
from collections import OrderedDict
from typing import Any, Awaitable, Callable

from .redact import redact, scrub_text
from .world import McpEndpoint, WorldError

log = logging.getLogger("desk.relay")
Handler = Callable[[dict[str, Any]], Awaitable[Any]]


class Relay:
    def __init__(self, url: str, key: str, handlers: dict[str, Handler], *, wait_s: int = 2, pollers: int = 2):
        self.url, self.key, self.handlers = url, key, handlers
        self.wait_s, self.pollers = max(0, min(5, wait_s)), max(1, min(3, pollers))
        self.reply_ep: McpEndpoint | None = None
        self._reopen = asyncio.Lock()
        self._busy: set[str] = set()
        self._replied: OrderedDict[str, None] = OrderedDict()
        self._tasks: set[asyncio.Task[Any]] = set()

    async def _open(self, name: str) -> McpEndpoint:
        ep = McpEndpoint(url=self.url, token=self.key, name=name)
        await ep.open()
        return ep

    def _spawn(self, coro: Any) -> None:
        t = asyncio.create_task(coro)
        self._tasks.add(t)
        t.add_done_callback(self._tasks.discard)

    async def run_forever(self) -> None:
        self.reply_ep = await self._open("relay-reply")
        log.info("connected to the relay")
        await asyncio.gather(*(self._poll(i) for i in range(self.pollers)))

    async def _poll(self, i: int) -> None:
        ep: McpEndpoint | None = None
        backoff = 0.5
        while True:
            try:
                if ep is None or not ep.alive:
                    ep = await self._open(f"relay-poll-{i + 1}")
                # A stalled poll must not hold a whole week: give up after 15 s and poll again.
                got = await asyncio.wait_for(ep.call("endpoint_inbox_next", {"wait_s": self.wait_s}, attempts=1), 15.0)
                backoff = 0.5
                item = got.get("item") if isinstance(got, dict) else None
                if isinstance(item, dict):
                    self.accept(item)
                elif self.wait_s == 0:
                    await asyncio.sleep(0.3)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                log.warning("poller %d: %s; reconnecting in %.1f s", i, type(exc).__name__, backoff)
                if ep is not None:
                    self._spawn(ep.close())
                    ep = None
                await asyncio.sleep(backoff)
                backoff = min(backoff * 2, 10.0)

    def accept(self, item: dict[str, Any]) -> bool:
        """False when this message is already being worked on or was answered."""
        mid = str(item.get("message_id") or "")
        if not mid:
            log.error("relay item without a message id, keys %s", sorted(item))
            return False
        if mid in self._busy or mid in self._replied:
            return False
        self._busy.add(mid)
        self._spawn(self._handle(mid, item))
        return True

    async def _handle(self, mid: str, item: dict[str, Any]) -> None:
        kind = str(item.get("kind") or "").lower()
        tool = item.get("tool") or item.get("name") or (item.get("call") or {}).get("tool")
        log.info("item %s kind=%s tool=%s", mid, kind, tool)
        try:
            try:
                if kind == "call":
                    args = item.get("arguments") or item.get("args") or item.get("input") or (item.get("call") or {}).get("arguments") or {}
                    if tool not in self.handlers:
                        raise WorldError(f"tool {tool!r} does not exist")
                    args = dict(args)
                    if tool == "deliver" and item.get("deadline_ms") is not None:
                        args["_deadline_ms"] = item["deadline_ms"]
                    body = {"output": await self.handlers[tool](args)}
                elif kind == "webhook" and "webhook" in self.handlers:
                    body = {"output": await self.handlers["webhook"](item)}
                elif kind == "health":
                    body = {"output": await self.handlers["describe"]({})}
                else:
                    log.warning("unhandled item kind %r: %s", kind, redact({k: v for k, v in item.items() if k != "arguments"}))
                    body = {"error": {"code": "unsupported", "message": f"item kind {kind!r} is not supported"}}
            except Exception as exc:
                log.exception("item %s failed", mid)
                body = {"error": {"code": "operator_error", "message": scrub_text(str(exc))[:1800]}}
            await self._reply({"message_id": mid, **body})
            self._replied[mid] = None
            while len(self._replied) > 5000:
                self._replied.popitem(last=False)
        except Exception as exc:
            log.error("reply for %s did not get through: %s", mid, type(exc).__name__)
        finally:
            self._busy.discard(mid)

    async def _reply(self, payload: dict[str, Any]) -> None:
        for attempt in range(3):
            ep = self.reply_ep
            try:
                if ep is None or not ep.alive:
                    raise WorldError("reply connection is closed")
                await ep.call("endpoint_reply", payload, attempts=2)
                return
            except Exception:
                if attempt == 2:
                    raise
                async with self._reopen:
                    if self.reply_ep is ep:
                        self.reply_ep = await self._open("relay-reply")
                        if ep is not None:
                            self._spawn(ep.close())
