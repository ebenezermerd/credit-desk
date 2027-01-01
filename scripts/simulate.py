"""Offline desk simulator built from a recorded practice run. Sends nothing.

Each borrower's weekly money in and out comes from the run's statements. The handbook's rules move it:
- drawn grows by what goes out less what comes in, plus 0.35% interest, up to the limit;
- above the limit the borrower first keeps suppliers waiting, up to an eighth of its opening limit, then goes over;
- after five weeks running over the limit it stops trading, and its money stays used for twelve weeks.

A borrower that stopped in the recording has no rows after that. If it keeps trading in the simulation, its last
two recorded weeks are repeated. What a borrower would have bought with a limit it never had is not known, so the
simulator cannot reward room given for a purchase the recording does not show.

Usage: uv run python scripts/simulate.py records/<run> [policy ...]   policies: recorded passive current
"""

from __future__ import annotations

import collections
import glob
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path

from credit_desk import guards
from credit_desk.policy import Policy, allocate, propose

INTEREST_BP = 35          # 0.35% a week, in basis points of drawn
OVER_WEEKS_TO_STOP = 5
RECOVERY_PCT = 40         # closed files recover 30 to 50
SECURITY_BONUS_PCT = 10


@dataclass
class B:
    id: str
    name: str
    sector: str
    group: str
    opening: int
    limit: int
    drawn: int
    worth: int
    file: dict
    waiting: int = 0
    over: int = 0
    status: str = "trading"
    stopped_week: int = 0
    security: str = "none"
    interest: int = 0
    lots_planned: int = 0
    lots_bought: int = 0
    sales_due: dict = field(default_factory=dict)   # week -> amount from lots bought


@dataclass
class World:
    run: Path
    funds: int
    cap: int
    borrowers: list[B]
    rows: dict[str, dict[int, list[str]]]   # borrower -> week -> rows
    history: dict[str, list[str]]           # borrower -> rows of weeks <= 0
    recorded_limits: dict[int, dict[str, int]] = field(default_factory=dict)
    recorded_stops: dict[str, int] = field(default_factory=dict)
    lots: dict = field(default_factory=dict)


def load(run: Path) -> World:
    first = json.load(open(run / "week-01-desk.json"))["desk"]
    files = json.load(open(run / "week-01-borrowers.json"))["files"]
    rows: dict[str, dict[int, list[str]]] = collections.defaultdict(lambda: collections.defaultdict(list))
    hist: dict[str, list[str]] = collections.defaultdict(list)
    seen = set()
    for f in sorted(glob.glob(str(run / "week-*-borrowers.json"))):
        for bid, parts in json.load(open(f))["statements"].items():
            for part in parts:
                for r in part.get("statement", part).get("rows", []):
                    if (bid, r) in seen:
                        continue
                    seen.add((bid, r))
                    w = int(r.split("|")[0])
                    (hist[bid].append(r) if w <= 0 else rows[bid][w].append(r))
    bs = [B(id=b["id"], name=b["name"], sector=b["sector"], group=b.get("group") or "", opening=b["limit"],
            limit=b["limit"], drawn=b["drawn"], worth=int(files[b["id"]].get("valued_last_year", 0)),
            file=files[b["id"]]) for b in first["borrowers"]]
    wd = World(run, first["funds"], first["one_borrower_or_group_limit"], bs, rows, hist)
    for f in sorted(glob.glob(str(run / "week-*-desk.json"))):
        d = json.load(open(f))["desk"]
        if 2 <= d["week"] <= 14:
            wd.recorded_limits[d["week"] - 1] = {b["id"]: b["limit"] for b in d["borrowers"]}
        if d["week"] == 27 or d["week"] <= 14:
            for b in d["borrowers"]:
                if b["status"] != "trading" and b["id"] not in wd.recorded_stops:
                    wd.recorded_stops[b["id"]] = d["week"]
    for b in bs:
        if is_lot_buyer(b):
            wd.lots[b.id] = lot_plan(wd, b)
            _, lag, margin = wd.lots[b.id]
            # lots bought before week 1 are still being sold
            for r in wd.history[b.id]:
                x = int(r.split("|")[0])
                if is_lot(r) and x + lag >= 1:
                    b.sales_due[x + lag] = b.sales_due.get(x + lag, 0) + int(r.split("|")[3]) * margin // 100
    return wd


def net_of(rows: list[str]) -> int:
    n = 0
    for r in rows:
        _, d, _, a = r.split("|")
        n += int(a) if d == "out" else -int(a)
    return n


LOT_OUT = ("cooperative unions", "crude oil imports")
LOT_IN = ("coffee", "consumer associations")


def is_lot_buyer(b: B) -> bool:
    return any(k in b.sector.lower() for k in ("coffee", "edible oil"))


def is_lot(r: str) -> bool:
    return r.split("|")[1] == "out" and r.split("|")[2].lower() in LOT_OUT


def is_sale(r: str) -> bool:
    return r.split("|")[1] == "in" and any(k in r.split("|")[2].lower() for k in LOT_IN)


def lot_plan(wd: World, b: B) -> tuple[dict[int, int], int, int]:
    """Lots the borrower means to buy each week, the lag from lot to sale and the sale per hundred of lot, from this
    year's recorded lots and, for weeks the recording skipped, last year's same week (the size scaled)."""
    ly = {int(r.split("|")[0]) + 52: int(r.split("|")[3]) for r in wd.history[b.id] if is_lot(r)}
    ly_sales = sorted((int(r.split("|")[0]) + 52, int(r.split("|")[3])) for r in wd.history[b.id] if is_sale(r))
    now = {w: sum(int(r.split("|")[3]) for r in rows if is_lot(r)) for w, rows in wd.rows[b.id].items()}
    now = {w: a for w, a in now.items() if a}
    ly_q = {w: a for w, a in ly.items() if 1 <= w <= 13}
    scale = 100
    both = [w for w in now if w in ly]
    if both:
        scale = 100 * sum(now[w] for w in both) // max(1, sum(ly[w] for w in both))
    plan = dict(now)
    for w, a in ly_q.items():
        plan.setdefault(w, a * scale // 100)
    first_lot = min(ly) if ly else 0
    first_sale = min((w for w, _ in ly_sales if w >= first_lot), default=first_lot)
    lag = max(0, first_sale - first_lot)
    # a lot buyer that buys and sells every week: the lag shows where this year's buying stops and selling goes on
    if now and max(now) < 13:
        sales_now = sorted(w for w, rows in wd.rows[b.id].items() if any(is_sale(r) for r in rows))
        if sales_now and max(sales_now) > max(now):
            lag = max(sales_now) - max(now)
    lots_ly = sum(a for w, a in ly.items())
    sales_ly = sum(a for w, a in ly_sales if w >= first_lot)
    margin = 100 * sales_ly // lots_ly if lots_ly and sales_ly else 110
    return plan, lag, margin


def week_rows(wd: World, b: B, w: int) -> list[str]:
    got = wd.rows[b.id].get(w)
    if got:
        return got
    # the recording has nothing for this week (the borrower stopped there): repeat its last two recorded weeks
    known = sorted(x for x in wd.rows[b.id] if x < w)
    if not known:
        return []
    src = known[-1] if (w - known[-1]) % 2 else (known[-2] if len(known) > 1 else known[-1])
    return [f"{w}|" + r.split("|", 1)[1] for r in wd.rows[b.id][src]]


def step(wd: World, b: B, w: int) -> None:
    if b.status != "trading":
        return
    interest = b.drawn * INTEREST_BP // 10000 if b.drawn > 0 else 0
    b.interest += interest
    rows = week_rows(wd, b, w)
    flow = net_of(rows)
    if is_lot_buyer(b):
        plan, lag, margin = wd.lots[b.id]
        flow = net_of([r for r in rows if not is_lot(r) and not is_sale(r)]) - b.sales_due.pop(w, 0)
        lot = plan.get(w, 0)
        if lot:
            b.lots_planned += 1
            sale_now = lot * margin // 100 if lag == 0 else 0   # oil is sold in the week it is bought
            if b.drawn + b.waiting + flow + interest + lot - sale_now <= b.limit:
                flow += lot - sale_now
                b.lots_bought += 1
                if lag:
                    b.sales_due[w + lag] = b.sales_due.get(w + lag, 0) + lot * margin // 100
    need = b.drawn + b.waiting + flow + interest
    if need <= b.limit:
        b.drawn, b.waiting = need, 0
    else:
        excess = need - b.limit
        b.waiting = min(excess, b.opening // 8)
        b.drawn = b.limit + (excess - b.waiting)
    b.over = b.over + 1 if b.drawn > b.limit else 0
    if b.over >= OVER_WEEKS_TO_STOP:
        b.status, b.stopped_week = "stopped trading", w


def desk_of(wd: World, w: int) -> dict:
    bs = [{"id": b.id, "name": b.name, "sector": b.sector, "group": b.group, "limit": b.limit, "drawn": b.drawn,
           "weeks_over_limit": b.over, "suppliers_waiting": b.waiting, "security": b.security, "status": b.status}
          for b in wd.borrowers]
    used = sum(max(b.limit, b.drawn) for b in wd.borrowers)
    return {"borrowers": bs, "funds": wd.funds, "one_borrower_or_group_limit": wd.cap, "unallocated": wd.funds - used,
            "week": w, "open": True, "events": []}


def statements_upto(wd: World, w: int) -> dict[str, list]:
    """What the desk could read at week w: history and closed weeks, shaped as the recorder saves them."""
    out = {}
    for b in wd.borrowers:
        rs = list(wd.history[b.id])
        for x in range(1, w):
            if b.status == "trading" or x < b.stopped_week:
                rs += week_rows(wd, b, x)
        out[b.id] = [{"statement": {"rows": rs}}]
    return out


def decide(wd: World, w: int, policy: str, pol: Policy, harsh: list[int]) -> None:
    if policy == "passive":
        return
    if policy == "recorded":
        for b in wd.borrowers:
            if b.status == "trading" and b.id in wd.recorded_limits.get(w, {}):
                b.limit = wd.recorded_limits[w][b.id]
        return
    if policy == "hindsight":
        # an upper bound, not a policy: borrowers that failed in the recording are held at what they draw from week 1
        for b in wd.borrowers:
            if b.status != "trading":
                continue
            if b.id in wd.recorded_stops and wd.recorded_stops[b.id] <= 14:
                b.limit = min(b.limit, max(b.drawn, 0)) if w > 1 or b.drawn <= b.limit else b.limit
                if b.security == "none" and len(harsh) < 2:
                    b.security = f"registered w{w}"; harsh.append(w)
        spare = wd.funds - sum(max(x.limit, x.drawn) for x in wd.borrowers)
        for b in sorted((x for x in wd.borrowers if x.id not in wd.recorded_stops or wd.recorded_stops[x.id] > 14),
                        key=lambda x: x.limit - x.drawn):
            if spare <= 0 or b.status != "trading":
                continue
            want = b.drawn + max(b.opening // 4, 500)
            if want > b.limit:
                give = min(want - b.limit, spare); b.limit += give; spare -= give
        return
    desk = desk_of(wd, w)
    files = {b.id: b.file for b in wd.borrowers}
    views = pol.views(desk, files, statements_upto(wd, w), w)
    plan = allocate(views, {v.id: propose(v, w, False) for v in views}, wd.funds)
    st = guards.DeskState.from_desk(desk, harsh)
    ds = guards.check_all(st, [(v.id, v.group, v.limit, v.drawn, plan[v.id][0], v.chance, v.worth, plan[v.id][1])
                               for v in views])
    by = {b.id: b for b in wd.borrowers}
    for d in ds:
        if by[d.borrower].status == "trading":
            by[d.borrower].limit = d.final
    for v in views:
        if v.klass == "wind_down" and by[v.id].security == "none" and st.harsh_allowed(w):
            by[v.id].security = f"registered w{w}"
            st.harsh_done(w)
            harsh.append(w)


def value(wd: World) -> dict:
    """The handbook's book value, over the quarter: interest, less losses on borrowers that stopped, plus the worth
    of borrowers still trading. A borrower over its limit at the end counts half of the excess against us, and one
    still running over is treated as not able to repay."""
    interest = sum(b.interest for b in wd.borrowers)
    loss, worth, over_half = 0, 0, 0
    for b in wd.borrowers:
        if b.status != "trading" or b.over >= 3:
            rec = RECOVERY_PCT + (SECURITY_BONUS_PCT if b.security != "none" else 0)
            loss += max(0, b.drawn) * (100 - rec) // 100
        else:
            skipped = b.lots_planned - b.lots_bought
            worth += b.worth - (b.worth * 2 * skipped // (3 * b.lots_planned) if b.lots_planned else 0)
            over_half += max(0, b.drawn - b.limit) // 2
    return {"value": interest - loss + worth - over_half, "interest": interest, "loss": loss, "worth": worth,
            "stopped": sorted(f"{b.id}@{b.stopped_week}" for b in wd.borrowers if b.status != "trading")}


def simulate(run: Path, policy: str, weeks: int = 13) -> dict:
    wd = load(run)
    pol, harsh = Policy(), []
    for w in range(1, weeks + 1):
        decide(wd, w, policy, pol, harsh)
        for b in wd.borrowers:
            step(wd, b, w)
    out = value(wd)
    out["lots"] = {b.id: f"{b.lots_bought}/{b.lots_planned}" for b in wd.borrowers if b.lots_planned}
    out["recorded_stops"] = sorted(f"{k}@{v}" for k, v in wd.recorded_stops.items())
    return out


if __name__ == "__main__":
    run = Path(sys.argv[1])
    for p in sys.argv[2:] or ["recorded", "passive", "current"]:
        r = simulate(run, p)
        lots = " ".join(f"{b}:{v}" for b, v in r.get("lots", {}).items())
        print(f"{p:9} lots {lots}")
        print(f"{p:9} value {r['value']:7} interest {r['interest']:5} loss {r['loss']:6} worth {r['worth']:6} "
              f"stopped {r['stopped']}  (recorded {r['recorded_stops']})")
