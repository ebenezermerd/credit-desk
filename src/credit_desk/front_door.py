"""The five tools Sim Hours calls.

* start_session, deliver and stop return the first answer on a repeat and never act twice.
* A repeat that arrives while the first call is still working waits for that same work.
* status and stop share no lock with deliver, so they answer while it is busy.
* With answer_first, mail is saved and answered with accepted at once, and the work follows in order.
* deliver answers before its deadline. Work that needs longer carries on and the answer is "accepted".
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from dataclasses import dataclass
from typing import Any, Protocol

from . import __version__
from .contract import Delivered, Described, Started, Status, Stopped, Usage
from .db import State
from .redact import redact, remember_secret

log = logging.getLogger("desk.door")


def as_dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}

DELIVER_BUDGET_S = 45.0   # the contract default is 60 s
START_BUDGET_S = 42.0     # start_session has 60 s
EARLY_TICK_WAIT_S = 20.0  # a tick that comes before start_session waits this long for it
SAFETY_S = 10.0           # kept back for the reply to travel
REPLY_TRAVELS_S = 2.0     # with answer_first, the work begins when the answer has arrived
NO_RUN = "no-run"


@dataclass
class Event:
    run_id: str
    event_id: str
    kind: str
    payload: dict[str, Any]
    virtual_now: str | None


@dataclass
class Outcome:
    status: str
    summary: str = ""
    usage: Usage | None = None


class Engine(Protocol):
    models: list[str]
    products: list[str]

    async def on_start(self, run_id: str, request: dict[str, Any], world: dict[str, Any] | None) -> None: ...
    async def on_event(self, event: Event) -> Outcome: ...
    async def on_stop(self, run_id: str) -> int: ...


class FrontDoor:
    def __init__(self, state: State, engine: Engine, name: str, *, budget_s: float = DELIVER_BUDGET_S,
                 start_budget_s: float = START_BUDGET_S, answer_first: bool = False, travels_s: float = REPLY_TRAVELS_S):
        self.state, self.engine, self.name = state, engine, name
        self.budget_s, self.start_budget_s = budget_s, start_budget_s
        self.answer_first, self.travels_s, self.turn = answer_first, travels_s, asyncio.Lock()
        self.early_wait_s = EARLY_TICK_WAIT_S
        self.working: dict[tuple[str, str], asyncio.Task[dict[str, Any]]] = {}
        self.starting: dict[str, asyncio.Task[None]] = {}

    def handlers(self) -> dict[str, Any]:
        return {"describe": self.describe, "start_session": self.start_session, "deliver": self.deliver,
                "status": self.status, "stop": self.stop, "webhook": self.webhook}

    async def describe(self, _: dict[str, Any]) -> dict[str, Any]:
        return Described(name=self.name, version=__version__, models=self.engine.models or None,
                         products=self.engine.products or None).out()

    # ------------------------------------------------------------------ start
    async def start_session(self, a: dict[str, Any]) -> dict[str, Any]:
        run_id = str(a.get("run_id") or "")
        if not run_id:
            return Started(accepted=False, message="run_id is missing").out()
        world = a.get("world") if isinstance(a.get("world"), dict) else None
        if world:
            remember_secret(world.get("operator_token") or world.get("app_token"))
        known = self.state.run(run_id)
        if known:
            # A repeat returns the first answer, and this run is the current one again.
            self.state.activate(run_id)
            return json.loads(known["answer"])
        answer = Started(accepted=True, message="Session opened.").out()
        if world:
            self.state.save_world(run_id, world)
        self.state.open_run(run_id, redact(a), answer, a.get("virtual_now"))
        # Day 0 ends when we answer, so the questions to the owner's people come first. A slow or missing world only
        # uses up the waiting time, and the work then goes on after the answer.
        self._begin(run_id, redact(a), world)
        await asyncio.wait({self.starting[run_id]}, timeout=self.start_budget_s)
        return answer

    def _begin(self, run_id: str, request: dict[str, Any], world: dict[str, Any] | None) -> None:
        async def go() -> None:
            try:
                await self.engine.on_start(run_id, request, world)
            except Exception:
                log.exception("start work failed for run %s", run_id)
        self.starting[run_id] = asyncio.create_task(go(), name=f"start-{run_id}")

    async def recover(self) -> None:
        """After a restart: reconnect the open run and finish the events that were in flight."""
        run = self.state.active_run()
        if run is None or run["stopped"]:
            return
        world = self.state.load_world(run["run_id"])
        if world:
            remember_secret(world.get("operator_token") or world.get("app_token"))
        self._begin(run["run_id"], json.loads(run["request"]), world)
        for row in self.state.unfinished(run["run_id"]):
            log.info("resuming event %s after a restart", row["event_id"])
            self._work(Event(row["run_id"], row["event_id"], row["kind"], json.loads(row["payload"]), row["virtual_now"]))

    # ---------------------------------------------------------------- deliver
    async def deliver(self, a: dict[str, Any]) -> dict[str, Any]:
        event_id = str(a.get("event_id") or "")
        if not event_id:
            raise ValueError("event_id is missing")
        run = await self._run_for(a)
        run_id = run["run_id"] if run else NO_RUN
        seen = self.state.event(run_id, event_id) if run else None
        if seen and seen["answer"]:
            return json.loads(seen["answer"])
        given = a.get("payload")
        payload: dict[str, Any] = given if isinstance(given, dict) else {"value": given}
        event = Event(run_id, event_id, str(a.get("kind") or ""), payload, a.get("virtual_now"))
        self.state.receive(run_id, event_id, event.kind, redact(payload), event.virtual_now)
        if run is None:
            # Never saved under a fake run: the same tick must be worked when it comes again inside the session.
            return Delivered(event_id=event_id, status="deferred", summary="No session is open yet.").out()
        if run["stopped"]:
            answer = self.state.answer_event(run_id, event_id, Delivered(
                event_id=event_id, status="ignored", summary="The owner stopped this run.").out())
            self.state.finish_event(run_id, event_id)
            return answer
        self.state.advance(run_id, event.virtual_now)
        if self.answer_first and event.kind == "mail.received":
            # The event is saved above, so a crash after this answer loses nothing. A restart takes the work up.
            answer = self.state.answer_event(run_id, event_id, Delivered(
                event_id=event_id, status="accepted", summary="Received and saved. The work starts now.").out())
            if (run_id, event_id) not in self.working:
                self._work(event, wait_s=self.travels_s)
            return answer
        task = self.working.get((run_id, event_id)) or self._work(event)
        done, _ = await asyncio.wait({task}, timeout=self._budget(a.get("_deadline_ms")))
        if done and task.cancelled():
            return self.state.answer_event(run_id, event_id, Delivered(
                event_id=event_id, status="ignored", summary="The owner stopped this run.").out())
        if done:
            return task.result()
        return self.state.answer_event(run_id, event_id, Delivered(
            event_id=event_id, status="accepted", summary="Received and saved. The work is still running.").out())

    async def _run_for(self, a: dict[str, Any]):
        """The run a delivery belongs to. A tick can arrive before start_session, so wait for the session to open.

        When the delivery names its run, only that run is accepted. Without a name, an open run is used, and with none
        open the door waits up to EARLY_TICK_WAIT_S for start_session.
        """
        named = str(a.get("run_id") or "")
        waited = 0.0
        while True:
            run = self.state.run(named) if named else self.state.active_run()
            if run is not None and not run["stopped"] and (not named or run["active"]):
                return run
            if waited >= self.early_wait_s:
                return run  # a stopped run answers ignored, no run at all answers deferred and saves nothing
            await asyncio.sleep(0.5)
            waited += 0.5

    async def webhook(self, item: dict[str, Any]) -> dict[str, Any]:
        """News the market pushes on its own, such as an owner's decision or a delivery step. It has ten seconds, so it is
        saved and answered at once, and the work follows. The same news comes again under the same webhook id."""
        body = as_dict(item.get("body"))
        id = str(item.get("webhook_id") or item.get("message_id") or "")
        run = self.state.active_run()
        if not id or run is None or run["stopped"] or str(item.get("run_id") or run["run_id"]) != run["run_id"]:
            return {"received": True}
        payload = as_dict(body.get("data"))
        event = Event(run["run_id"], id, str(body.get("type") or item.get("type") or ""), payload, run["virtual_now"])
        if self.state.receive(event.run_id, id, event.kind, redact(payload), event.virtual_now):
            self._work(event)
        return {"received": True}

    def _budget(self, deadline_ms: Any) -> float:
        try:
            left = float(deadline_ms) / 1000 - time.time() - SAFETY_S
        except (TypeError, ValueError):
            return self.budget_s
        return max(0.5, min(left, 110.0))

    async def _act(self, event: Event, wait_s: float) -> Outcome:
        if not self.answer_first:
            return await self.engine.on_event(event)
        async with self.turn:  # one event at a time and in order, so a price change cannot overtake an earlier order
            await asyncio.sleep(wait_s)
            return await self.engine.on_event(event)

    def _work(self, event: Event, wait_s: float = 0.0) -> asyncio.Task[dict[str, Any]]:
        key = (event.run_id, event.event_id)

        async def go() -> dict[str, Any]:
            try:
                out = await self._act(event, wait_s)
                answer = Delivered(event_id=event.event_id, status=out.status, summary=(out.summary or "")[:2000] or None,  # type: ignore[arg-type]
                                   usage=out.usage).out()
            except Exception as exc:
                # One bad event must not block the others. It stays unfinished, so a restart or heartbeat takes it up.
                log.exception("event %s failed", event.event_id)
                return self.state.answer_event(event.run_id, event.event_id, Delivered(
                    event_id=event.event_id, status="deferred", summary=f"Set aside to try again: {type(exc).__name__}.").out())
            saved = self.state.answer_event(event.run_id, event.event_id, answer)
            if out.status != "deferred":
                self.state.finish_event(event.run_id, event.event_id)
            return saved

        task = asyncio.create_task(go(), name=f"event-{event.event_id}")
        self.working[key] = task
        task.add_done_callback(lambda _: self.working.pop(key, None))
        return task

    # ----------------------------------------------------------- status, stop
    async def status(self, _: dict[str, Any]) -> dict[str, Any]:
        run = self.state.active_run()
        busy = [e for (r, e) in self.working if run and r == run["run_id"]]
        state = "stopped" if run and run["stopped"] else "working" if busy else "idle"
        return Status(state=state, in_flight=busy, memory_version=f"m{run['memory_version'] if run else 0}").out()  # type: ignore[arg-type]

    async def stop(self, a: dict[str, Any]) -> dict[str, Any]:
        run = self.state.active_run()
        run_id = run["run_id"] if run else NO_RUN
        stop_id = str(a.get("stop_id") or "stop")
        open_now = sum(1 for (r, _) in self.working if r == run_id)
        # The flag is saved before anything else. Every write to the world reads it first.
        answer = self.state.stop(run_id, stop_id, Stopped(stopped=True, open_actions=open_now).out())
        for (r, _), task in list(self.working.items()):
            if r == run_id:
                task.cancel()
        if run_id in self.starting:
            self.starting[run_id].cancel()
        try:
            await asyncio.wait_for(self.engine.on_stop(run_id), 5)
        except Exception:
            log.exception("engine stop hook failed; the stop flag is already saved")
        return answer
