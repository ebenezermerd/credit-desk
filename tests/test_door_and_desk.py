import asyncio
import json

import pytest

from credit_desk.db import State
from credit_desk.desk import Desk, Refused, find_borrowers, unwrap, whole
from credit_desk.front_door import Event, FrontDoor, Outcome


class CountingEngine:
    models: list[str] = []
    products: list[str] = []

    def __init__(self):
        self.worked: list[str] = []

    async def on_start(self, run_id, request, world):
        return None

    async def on_event(self, event: Event) -> Outcome:
        self.worked.append(event.event_id)
        return Outcome(status="handled", summary="Week 3: limits 5400 and 6000.")

    async def on_stop(self, run_id):
        return 0


@pytest.fixture
def door(tmp_path):
    eng = CountingEngine()
    d = FrontDoor(State(tmp_path / "d"), eng, "desk")
    d.early_wait_s = 3.0
    return d, eng


async def test_tick_before_start_session_waits_for_it(door):
    d, eng = door
    tick = asyncio.create_task(d.deliver({"event_id": "w1", "kind": "tick", "payload": {"week": 1}}))
    await asyncio.sleep(1.0)
    await d.start_session({"run_id": "r1"})
    answer = await tick
    assert answer["status"] == "handled"
    assert eng.worked == ["w1"]


async def test_tick_with_no_session_is_not_saved(door):
    d, eng = door
    answer = await d.deliver({"event_id": "w1", "kind": "tick", "payload": {}})
    assert answer["status"] == "deferred"
    await d.start_session({"run_id": "r1"})
    again = await d.deliver({"event_id": "w1", "kind": "tick", "payload": {}})
    assert again["status"] == "handled" and eng.worked == ["w1"]


async def test_tick_after_old_run_stopped_goes_to_the_new_run(door):
    d, eng = door
    await d.start_session({"run_id": "old"})
    await d.stop({"stop_id": "s"})
    tick = asyncio.create_task(d.deliver({"event_id": "w1", "kind": "tick", "payload": {}}))
    await asyncio.sleep(1.0)
    await d.start_session({"run_id": "new"})
    assert (await tick)["status"] == "handled"
    assert d.state.event("new", "w1") is not None and d.state.event("old", "w1") is None


async def test_a_tick_that_arrives_twice_is_worked_once(door):
    d, eng = door
    await d.start_session({"run_id": "r1"})
    a, b = await asyncio.gather(d.deliver({"event_id": "w2", "kind": "tick", "payload": {}}),
                                d.deliver({"event_id": "w2", "kind": "tick", "payload": {}}))
    c = await d.deliver({"event_id": "w2", "kind": "tick", "payload": {}})
    assert a == b == c and eng.worked == ["w2"]


async def test_no_decimal_anywhere_in_an_answer(door):
    d, _ = door
    await d.start_session({"run_id": "r1"})
    answer = await d.deliver({"event_id": "w3", "kind": "tick", "payload": {}})
    assert "." not in json.dumps({k: v for k, v in answer.items() if k != "summary"})
    assert "usage" not in answer
    assert whole({"p": 12.6, "xs": [1.2, 3]}) == {"p": 13, "xs": [1, 3]}


def test_refusal_is_raised_not_returned():
    with pytest.raises(Refused) as r:
        unwrap("credit_set_limit", {"ok": False, "data": None, "error": {"code": "over_the_desk_funds", "message": "no"}})
    assert r.value.code == "over_the_desk_funds"
    with pytest.raises(Refused):
        unwrap("credit_set_limit", {"ok": True, "data": {"status": "over_the_desk_funds", "response": {}}, "error": None})
    assert unwrap("credit_read_desk", {"ok": True, "data": {"status": "ok", "response": {"week": 2}}, "error": None}) == {"week": 2}


def test_borrowers_found_in_lists_and_keys():
    assert find_borrowers({"borrowers": [{"borrower": "B01"}, {"id": "B02"}], "limits": {"B03": 1}}) == ["B01", "B02", "B03"]


class FakeEp:
    alive = True

    def __init__(self):
        self.calls = []
        self.tools = {}

    def schema(self, tool):
        return {"properties": {"borrower": {}, "from_week": {}, "to_week": {}, "idempotency_key": {}}}

    async def call(self, tool, args, attempts=3):
        self.calls.append((tool, args))
        if tool == "credit_read_statement":
            if args["to_week"] - args["from_week"] + 1 > 8:
                return {"ok": False, "error": {"code": "too_many_weeks"}}
        return {"ok": True, "data": {"status": "ok", "response": {"rows": []}}, "error": None}


async def test_statements_never_ask_more_than_8_weeks_and_read_each_week_once(tmp_path):
    desk = Desk(State(tmp_path / "d"), tmp_path / "r")
    ep = FakeEp()
    desk.eps["r1"] = ep
    await desk.read_statements("r1", "B01", 3, first=True)
    await desk.read_statements("r1", "B01", 4, first=False)
    spans = [(a["from_week"], a["to_week"]) for t, a in ep.calls if t == "credit_read_statement"]
    assert all(hi - lo + 1 <= 8 for lo, hi in spans)
    assert spans[0] == (-59, -52) and (1, 2) in spans and spans[-1] == (3, 3)  # the open week is never read
    assert not any(lo <= 0 < hi for lo, hi in spans)  # history and the quarter are never in one call
    assert len({(lo, hi) for lo, hi in spans}) == len(spans)
