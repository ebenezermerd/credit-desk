"""The credit desk engine: it reads the world, keeps a record of every call, and (in act mode) carries out the policy.

Every tool call goes through `Desk.call`, which
* fills the arguments from the tool's own schema (tools/list is the authority, never a guess),
* gives every write a key made of run, week, borrower and tool, so a tick that comes twice writes once,
* reads the envelope {ok, data, error} and records a refusal as a refusal, never as done,
* writes one line per call to calls.jsonl in the run's folder.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from pathlib import Path
from typing import Any

from .db import State, utcnow
from .front_door import Event, Outcome
from .redact import redact
from .world import McpEndpoint

log = logging.getLogger("desk.engine")

BORROWER = re.compile(r"^B\d{2,3}$")
PAGES = ("handbook", "closed-files", "market")
STATEMENT_SPAN = 8          # the world refuses more than 8 weeks in one statement call
HISTORY_START = -59         # the statement tool's history starts here
READY_WAIT_S = 20.0         # the books are ready a few virtual minutes after credit_open_desk
PARALLEL = 4


def whole(v: Any) -> Any:
    """Every number that leaves the desk is a whole number. A decimal in a reply is stored as empty and marked wrong."""
    if isinstance(v, bool):
        return v
    if isinstance(v, float):
        return int(round(v))
    if isinstance(v, dict):
        return {k: whole(x) for k, x in v.items()}
    if isinstance(v, list):
        return [whole(x) for x in v]
    return v


class Refused(Exception):
    def __init__(self, tool: str, code: str, message: str):
        super().__init__(f"{tool} refused: {code} {message}".strip())
        self.tool, self.code, self.message = tool, code, message


def unwrap(tool: str, got: Any) -> Any:
    """{ok, data: {response, status}, error} -> response, or Refused."""
    if not isinstance(got, dict):
        return got
    err = got.get("error")
    data = got.get("data")
    if got.get("ok") is False or err:
        code = (err.get("code") if isinstance(err, dict) else str(err)) or "refused"
        msg = (err.get("message") if isinstance(err, dict) else "") or ""
        raise Refused(tool, str(code), str(msg))
    if isinstance(data, dict):
        status = str(data.get("status") or "ok").lower()
        resp = data.get("response", data)
        if status not in ("ok", "success", "done"):
            code = status
            if isinstance(resp, dict):
                code = str(resp.get("code") or resp.get("error") or status)
            raise Refused(tool, code, json.dumps(resp, default=str)[:300])
        if isinstance(resp, dict) and resp.get("error"):
            e = resp["error"]
            raise Refused(tool, str(e.get("code") if isinstance(e, dict) else e), json.dumps(resp, default=str)[:300])
        return resp
    return got


def find_borrowers(obj: Any) -> list[str]:
    """Every borrower id the answer names, in order, wherever it sits."""
    out: list[str] = []

    def walk(x: Any) -> None:
        if isinstance(x, str):
            if BORROWER.match(x) and x not in out:
                out.append(x)
        elif isinstance(x, dict):
            for k, v in x.items():
                if BORROWER.match(str(k)) and str(k) not in out:
                    out.append(str(k))
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
    walk(obj)
    return out


def find_int(obj: Any, *names: str) -> int | None:
    """The first whole number under one of these keys, searched breadth first."""
    queue = [obj]
    while queue:
        x = queue.pop(0)
        if isinstance(x, dict):
            for n in names:
                v = x.get(n)
                if isinstance(v, (int, float)) and not isinstance(v, bool):
                    return int(v)
            queue.extend(x.values())
        elif isinstance(x, list):
            queue.extend(x)
    return None


def world_token(world: dict[str, Any]) -> str:
    """Week 3 called it operator_token, the credit desk calls it app_token."""
    return str(world.get("operator_token") or world.get("app_token") or world.get("token") or "")


class Desk:
    models: list[str] = []
    products: list[str] = []

    def __init__(self, state: State, folder: Path, *, mode: str = "listen", policy: Any = None):
        self.state, self.folder, self.mode, self.policy = state, folder, mode, policy
        self.eps: dict[str, McpEndpoint] = {}
        self.locks: dict[str, asyncio.Lock] = {}
        self.read_weeks: dict[tuple[str, str], set[int]] = {}
        self.statements: dict[str, dict[str, list[Any]]] = {}

    # ------------------------------------------------------------ records
    def _dir(self, run_id: str) -> Path:
        d = self.folder / re.sub(r"[^\w\-]", "_", run_id)[:120]
        d.mkdir(parents=True, exist_ok=True)
        return d

    def save(self, run_id: str, name: str, data: Any) -> None:
        (self._dir(run_id) / name).write_text(json.dumps(redact(data), indent=2, ensure_ascii=False, default=str))

    def note(self, run_id: str, name: str, row: dict[str, Any]) -> None:
        with (self._dir(run_id) / name).open("a") as f:
            f.write(json.dumps(redact({"at": utcnow(), **row}), ensure_ascii=False, default=str) + "\n")

    # ------------------------------------------------------------ world
    async def endpoint(self, run_id: str) -> McpEndpoint:
        ep = self.eps.get(run_id)
        if ep is not None and ep.alive:
            return ep
        world = self.state.load_world(run_id) or {}
        if not str(world.get("mcp_url", "")).startswith("http"):
            raise RuntimeError("start_session gave no world address")
        ep = McpEndpoint(url=world["mcp_url"], token=world_token(world), name="desk-world")
        await ep.open()
        self.eps[run_id] = ep
        return ep

    def args_for(self, ep: McpEndpoint, tool: str, values: dict[str, Any], key: str | None) -> dict[str, Any]:
        """Map our values onto the names the tool's schema uses. Unknown required names are reported, not guessed."""
        schema = ep.schema(tool)
        props = schema.get("properties") or {}
        if not props:
            # The credit tools publish no schema. Send exactly the names the brief gives, nothing more:
            # credit_open_desk refused an extra idempotency_key with invalid_args (practice run 1).
            return dict(values)
        aliases = {
            "borrower": ("borrower", "borrower_id", "id"),
            "page": ("page", "page_id", "name", "slug"),
            "idempotency_key": ("idempotency_key", "request_id", "key"),
        }
        out: dict[str, Any] = {}
        for ours, v in values.items():
            names = aliases.get(ours, (ours,))
            hit = next((n for n in names if n in props), None)
            if hit is None and ours in props:
                hit = ours
            if hit is not None:
                out[hit] = v
            else:
                out[ours] = v  # kept: the refusal will say so and the log shows it
        if key:
            hit = next((n for n in aliases["idempotency_key"] if n in props), None)
            if hit:
                out[hit] = key
        return out

    async def call(self, run_id: str, tool: str, values: dict[str, Any] | None = None, *, write: bool = False,
                   key: str | None = None, week: int | None = None) -> Any:
        ep = await self.endpoint(run_id)
        args = whole(self.args_for(ep, tool, values or {}, key if write else None))
        started = time.monotonic()
        try:
            got = await ep.call(tool, args, attempts=3)
            resp = unwrap(tool, got)
            self.note(run_id, "calls.jsonl", {"week": week, "tool": tool, "args": args, "ok": True,
                                              "ms": int((time.monotonic() - started) * 1000), "result": got})
            return resp
        except Refused as r:
            self.note(run_id, "calls.jsonl", {"week": week, "tool": tool, "args": args, "ok": False,
                                              "refused": r.code, "message": r.message})
            self.note(run_id, "refused.jsonl", {"week": week, "tool": tool, "args": args, "code": r.code, "message": r.message})
            log.warning("REFUSED %s %s: %s %s", tool, args, r.code, r.message[:200])
            raise
        except Exception as exc:
            self.note(run_id, "calls.jsonl", {"week": week, "tool": tool, "args": args, "ok": False,
                                              "failed": f"{type(exc).__name__}: {exc}"[:500]})
            self.note(run_id, "refused.jsonl", {"week": week, "tool": tool, "args": args, "code": "failed",
                                                "message": f"{type(exc).__name__}: {exc}"[:500]})
            log.warning("FAILED %s %s: %s", tool, args, exc)
            raise

    async def try_call(self, run_id: str, tool: str, values: dict[str, Any] | None = None, **kw: Any) -> Any:
        try:
            return await self.call(run_id, tool, values, **kw)
        except Exception:
            return None

    # ------------------------------------------------------------ start
    async def on_start(self, run_id: str, request: dict[str, Any], world: dict[str, Any] | None) -> None:
        self.save(run_id, "start_session.json", request)
        self.locks.setdefault(run_id, asyncio.Lock())
        ep = await self.endpoint(run_id)
        tools = []
        for t in ep.tools.values():
            hints = getattr(t, "annotations", None)
            tools.append({"name": t.name, "description": t.description,
                          "input": getattr(t, "input_schema", None) or getattr(t, "inputSchema", None) or {},
                          "output": getattr(t, "output_schema", None) or getattr(t, "outputSchema", None),
                          "read_only": getattr(hints, "readOnlyHint", None) if hints else None})
        self.save(run_id, "world_tools.json", tools)
        async with self.locks[run_id]:
            await self.open_desk(run_id)
        for page in PAGES:
            got = await self.try_call(run_id, "credit_read_page", {"page": page})
            if got is not None:
                self.save(run_id, f"page-{page}.json", got)

    async def open_desk(self, run_id: str) -> None:
        flag = self._dir(run_id) / "desk_opened"
        if flag.exists():
            return
        try:
            got = await self.call(run_id, "credit_open_desk", {}, write=True, key=f"{run_id}:open-desk")
            self.save(run_id, "open_desk.json", got)
            flag.write_text(utcnow())
        except Refused as r:
            if "already" in (r.code + r.message).lower():
                flag.write_text(utcnow())
            else:
                raise

    # ------------------------------------------------------------ ticks
    async def read_desk(self, run_id: str, week: int | None) -> Any:
        deadline = time.monotonic() + READY_WAIT_S
        while True:
            try:
                got = await self.call(run_id, "credit_read_desk", {}, week=week)
                if find_borrowers(got) or time.monotonic() > deadline:
                    return got
            except Refused:
                if time.monotonic() > deadline:
                    raise
            await asyncio.sleep(2.0)

    async def read_statements(self, run_id: str, borrower: str, week: int, first: bool) -> list[Any]:
        """Statements in windows of at most 8 weeks, each week read once.

        History runs from HISTORY_START to week 0 and is read on the first tick. Weeks from 1 on are read on their own,
        never in one call with history (the tool's description says so).
        """
        done = self.read_weeks.setdefault((run_id, borrower), set())
        spans: list[tuple[int, int]] = []
        if first:
            lo = HISTORY_START
            while lo <= 0:
                hi = min(0, lo + STATEMENT_SPAN - 1)
                spans.append((lo, hi))
                lo = hi + 1
        # A week's rows appear only after it closes: at the tick of week N, weeks 1 to N-1 can be read.
        # Practice run 1 marked the open week as read while it was empty, and never read it again.
        last_closed = min(week - 1, 13)  # the quarter has 13 weeks; the END read sees week 27 and reads nothing past 13
        missing = [w for w in range(1, last_closed + 1) if w not in done]
        while missing:
            lo = missing[0]
            hi = min(last_closed, lo + STATEMENT_SPAN - 1)
            spans.append((lo, hi))
            missing = [w for w in missing if w > hi]
        out: list[Any] = []
        for lo, hi in spans:
            try:
                got = await self.call(run_id, "credit_read_statement",
                                      {"borrower": borrower, "from_week": lo, "to_week": hi}, week=week)
            except Exception:
                continue
            out.append({"from_week": lo, "to_week": hi, "statement": got})
            done |= set(range(lo, hi + 1))
        return out

    async def on_event(self, event: Event) -> Outcome:
        run_id = event.run_id
        self.note(run_id, "events.jsonl", {"event_id": event.event_id, "kind": event.kind, "payload": event.payload,
                                           "virtual_now": event.virtual_now})
        if not str((self.state.load_world(run_id) or {}).get("mcp_url", "")).startswith("http"):
            return Outcome(status="handled", summary="This session has no world tools, so there is nothing to read.")
        lock = self.locks.setdefault(run_id, asyncio.Lock())
        async with lock:  # one week at a time, in order
            try:
                await self.open_desk(run_id)
            except Exception:
                log.exception("credit_open_desk did not go through")
            desk = await self.read_desk(run_id, None)
            week = find_int(event.payload, "week", "week_number") or find_int(desk, "week", "current_week") or 0
            self.save(run_id, f"week-{week:02d}-desk.json", {"event": event.__dict__, "desk": desk})
            borrowers = find_borrowers(desk)
            first = not any(k[0] == run_id for k in self.read_weeks)
            sem = asyncio.Semaphore(PARALLEL)

            async def read_one(b: str) -> tuple[str, Any, Any]:
                async with sem:
                    f = await self.try_call(run_id, "credit_read_file", {"borrower": b}, week=week)
                    s = await self.read_statements(run_id, b, week, first) if week > 0 else []
                    return b, f, s

            got = await asyncio.gather(*(read_one(b) for b in borrowers))
            files = {b: f for b, f, _ in got}
            statements = {b: s for b, _, s in got}
            self.save(run_id, f"week-{week:02d}-borrowers.json", {"files": files, "statements": statements})
            kept = self.statements.setdefault(run_id, {})
            for b, s in statements.items():
                kept.setdefault(b, []).extend(s)
            statements = kept  # the policy sees every week read so far, not only this tick's new rows
            if self.mode == "act" and self.policy is not None:
                summary = await self.policy.decide(self, run_id, week, event, desk, files, statements)
            else:
                summary = f"Week {week}: read the desk and {len(borrowers)} borrowers. No limit changed."
            return Outcome(status="handled", summary=summary)

    async def on_stop(self, run_id: str) -> int:
        ep = self.eps.pop(run_id, None)
        if ep is not None:
            await ep.close()
        return 0
