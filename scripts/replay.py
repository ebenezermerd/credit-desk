"""Replay the policy on a recorded run, week by week, using only what the desk could see at each tick. Sends nothing."""
import json, sys, glob
from pathlib import Path
from credit_desk.policy import Policy, propose, allocate
from credit_desk import guards

run = Path(sys.argv[1])
pol = Policy()
kept: dict[str, list] = {}
for f in sorted(glob.glob(str(run / "week-*-borrowers.json"))):
    week = int(Path(f).name.split("-")[1])
    b = json.load(open(f))
    desk = json.load(open(str(f).replace("borrowers", "desk")))["desk"]
    for k, v in b["statements"].items():
        kept.setdefault(k, []).extend(v)
    files = b["files"]
    if week > 13:
        continue
    views = pol.views(desk, files, kept, week)
    pl = allocate(views, {v.id: propose(v, week, False) for v in views}, int(desk["funds"]))
    plan = [(v, *pl[v.id]) for v in views]
    st = guards.DeskState.from_desk(desk, [])
    ds = guards.check_all(st, [(v.id, v.group, v.limit, v.drawn, t, v.chance, v.worth, r) for v, t, r in plan])
    print(f"--- week {week} funds {desk['funds']} unallocated {desk['unallocated']}")
    for v, d in zip(views, ds):
        print(f"{v.id} {v.klass:9} p={v.chance:3} lim {v.limit:6} drawn {v.drawn:6} -> {d.final:6} | {'; '.join(v.why)[:150]} {('['+'; '.join(d.checks)+']') if d.checks else ''}")
