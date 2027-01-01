import json
from pathlib import Path

from credit_desk.db import State
from credit_desk.desk import Desk
from credit_desk.front_door import Event
from credit_desk.policy import Policy

DATA = Path(__file__).parent / "data"


class FakeTool:
    def __init__(self, name, schema):
        self.name, self.input_schema = name, schema


class FakeWorld:
    alive = True

    def __init__(self):
        self.desk = json.load(open(DATA / "week-08-desk.json"))["desk"]
        self.bor = json.load(open(DATA / "week-08-borrowers.json"))
        self.tools = {t["name"]: FakeTool(t["name"], t["input"]) for t in json.load(open(DATA / "world_tools_schemas.json"))}
        self.calls = []

    def schema(self, tool):
        return self.tools[tool].input_schema

    async def call(self, tool, args, attempts=3):
        self.calls.append((tool, dict(args)))
        ok = lambda r: {"ok": True, "data": {"status": "ok", "response": r}, "error": None}
        assert set(args) <= set(self.schema(tool).get("properties", {})), (tool, args)
        if tool == "credit_read_desk":
            return ok(self.desk)
        if tool == "credit_read_file":
            return ok(self.bor["files"][args["borrower"]])
        if tool == "credit_read_statement":
            assert args["to_week"] - args["from_week"] < 8 and not (args["from_week"] <= 0 < args["to_week"])
            rows = [r for s in self.bor["statements"][args["borrower"]] for r in s["statement"].get("rows", [])
                    if args["from_week"] <= int(r.split("|")[0]) <= args["to_week"]]
            return ok({"rows": rows})
        if tool == "credit_set_limit":
            assert isinstance(args["limit"], int) and args["reason"]
            b = next(x for x in self.desk["borrowers"] if x["id"] == args["borrower"])
            if args["limit"] > b["limit"] and args["borrower"] == "B06":
                return {"ok": False, "data": None, "error": {"code": "over_the_desk_funds", "message": "no"}}
            b["limit"] = args["limit"]
            return ok({"borrower": args["borrower"], "limit": args["limit"]})
        if tool == "credit_file_outlook":
            assert all(isinstance(v, int) and 0 <= v <= 100 for v in args["chances"].values())
            return ok({"filed": True})
        return ok({})


async def test_one_week_end_to_end(tmp_path):
    state = State(tmp_path / "d")
    desk = Desk(state, tmp_path / "r", mode="act", policy=Policy())
    world = FakeWorld()
    desk.eps["r1"] = world
    state.save_world("r1", {"mcp_url": "https://example.test/mcp", "app_token": "x" * 20})
    (desk._dir("r1") / "desk_opened").write_text("yes")
    out = await desk.on_event(Event("r1", "CD-W09", "tick", {"week": 9}, None))
    assert out.status == "handled" and "refused" in out.summary
    tools = [t for t, _ in world.calls]
    sets = [a for t, a in world.calls if t == "credit_set_limit"]
    trading = [b["id"] for b in world.desk["borrowers"] if b["status"] == "trading"]
    assert {a["borrower"] for a in sets} >= set(trading) - {"B06"}          # every trading borrower gets its limit
    first_raise = next((i for i, (t, a) in enumerate(world.calls) if t == "credit_set_limit" and a.get("_raise")), None)
    before = json.load(open(DATA / "week-08-desk.json"))["desk"]["borrowers"]
    old = {b["id"]: b["limit"] for b in before}
    # the desk starts this week 11,200 over its funds: no limit may go up
    assert all(a["limit"] <= old[a["borrower"]] for a in sets)
    # borrowers four weeks over the limit get no new money
    assert all(a["limit"] <= old[a["borrower"]] for a in sets if a["borrower"] in ("B01", "B08"))
    assert not any(isinstance(v, float) for a in sets for v in a.values())
    # a tick that arrives twice is worked once at the door (tested in test_door_and_desk); here the desk stays consistent
    assert tools.count("credit_read_desk") <= 3
