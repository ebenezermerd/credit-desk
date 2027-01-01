"""The credit policy in code. No model takes part: every limit comes from the records and the rules below.

Each week:
1. Score each borrower: the chance in percent that it stops trading before the valuation, with the records behind it.
2. Put it in a class. support: sound, keep it under its limit. carry: sound but short of cash because a payer is late
   or a customer on our book failed, cover it. step: asks for money for something new, give a tenth and watch.
   wind_down: the records say it cannot recover, give nothing new and register security.
3. Propose a limit per class. Every trading borrower gets a limit each week (the same figure when nothing changes).
4. guards.py checks every proposal: funds, the central bank's limit, the size of one move, no harsh cut.
5. Cuts are sent first, the desk is read again, then raises are sent from what is free.
6. Security on borrowers being wound down, inside the harsh-step budget. Two officer visits. The outlook in the weeks
   that count (2, 6, 10) and the week before each, in case a tick is lost.
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import guards
from .features import Signals, signals

log = logging.getLogger("desk.policy")

OUTLOOK_WEEKS = {1, 2, 5, 6, 9, 10}
WIND_DOWN_FROM = 60
VISITS_A_WEEK = 2
LATE = re.compile(r"\blate (\d+) days?\b", re.I)


@dataclass
class View:
    id: str
    name: str
    sector: str
    group: str
    limit: int
    drawn: int
    weeks_over: int
    suppliers_waiting: int
    security: str
    status: str
    asks_for: int
    worth: int
    notes: str
    sig: Signals
    chance: int = 0
    klass: str = "support"
    why: list[str] = field(default_factory=list)
    dead_payer: bool = False
    chain_hit: int = 0


def read_notes(notes: str) -> dict[str, bool]:
    n = notes.lower()
    return {
        "late": bool(LATE.search(n)),
        "loss": "loss" in n,
        "thin": "equity thin" in n or "thin equity" in n,
        "slowed": "main customer has slowed" in n or "lost its main customer" in n,
        "waits": "until its main customer pays" in n or "waiting on" in n,
        "expands": bool(re.search(r"asks for more to (open|hire|serve|sell|start|build)", n)),
        "season": "season" in n,
    }


def score(v: View, all_payers: set[str], risky_names: set[str],
          base_payers_of_others: dict[str, set[str]] | None = None) -> tuple[int, list[str]]:
    """Chance in percent that the borrower stops trading before the valuation, and the records behind it."""
    if v.status != "trading":
        return 100, [f"desk: {v.status}"]
    s, why, p = v.sig, [], 4
    base_payers_of_others = base_payers_of_others or {}
    f = read_notes(v.notes)
    if f["late"]:
        p += 3; why.append("file: paid late once")
    if f["loss"]:
        p += 10; why.append("file: made a loss")
    if f["thin"]:
        p += 8; why.append("file: thin equity")
    if f["slowed"]:
        p += 8; why.append("file: main customer slowed")
    if s.weeks_seen:
        if s.main_payer_lost:
            # A payer that still pays someone on our book is late, not gone (closed files 6 and 9).
            # Gone only when the payer used to pay others on our book and pays none of them now, or has missed three
            # closed weeks in a row. A payer that only ever paid this borrower may just be late (closed file 6).
            others_before = s.main_payer in base_payers_of_others.get(v.id, set())
            v.dead_payer = (others_before and s.main_payer not in all_payers) or s.main_payer_missed >= 3
            if v.dead_payer:
                p += 35; why.append(f"statements: {s.main_payer} ({s.main_payer_share_pct}% of receipts) pays no one on the book")
            else:
                p += 10; why.append(f"statements: {s.main_payer} pays less lately, {s.main_payer_missed} weeks missed, not yet gone")
        if s.receipts_ratio_pct < 60:
            p += 15; why.append(f"statement: receipts at {s.receipts_ratio_pct}% of usual")
        elif s.receipts_ratio_pct < 80:
            p += 6; why.append(f"statement: receipts at {s.receipts_ratio_pct}% of usual")
        if s.cash_out_recent:
            p += 25; why.append(f"statement: {s.cash_out_recent} taken out in cash lately (closed file 3)")
        v.chain_hit = sum(a for n, a in s.paid_by_borrowers.items() if n in risky_names)
        if v.chain_hit:
            p += 8; why.append(f"statement: {v.chain_hit} a week comes from borrowers likely to stop")
    if s.round_trip:
        p += 60; why.append(f"statement: matching sums in and out with {', '.join(s.round_trip)} (closed file 5)")
    if v.weeks_over:
        p += 10 * v.weeks_over; why.append(f"desk: {v.weeks_over} weeks over the limit")
    return max(2, min(97, p)), why


def classify(v: View) -> str:
    if v.status != "trading":
        return "stopped"
    s, f = v.sig, read_notes(v.notes)
    if s.round_trip or v.dead_payer or s.cash_out_recent or v.chance >= 85:
        return "wind_down"
    if v.chance >= WIND_DOWN_FROM and v.worth < 1500:
        return "wind_down"
    if v.weeks_over >= 4 and v.chance >= WIND_DOWN_FROM:
        return "wind_down"  # four weeks over is one week from stopping: new money now only grows the loss
    if not s.weeks_seen and not s.base_in:
        return "support"    # no account history read: no carrying on the file alone
    payer_alive = s.main_payer_lost and not v.dead_payer
    # A borrower asking for money to reach new customers is closed file 2, even while its old receipts fall: a tenth
    # first, the rest in steps once the account shows the spending (practice run 4: B07 was only carried and stopped).
    if f["expands"] and v.asks_for > v.limit:
        return "step"
    if (v.chain_hit or payer_alive or v.weeks_over or v.suppliers_waiting) and (s.receipts_ratio_pct >= 60 or payer_alive):
        return "carry"
    return "support"


def weekly_need(v: View) -> int:
    s = v.sig
    if s.weeks_seen:
        return max(0, s.recent_out - s.recent_in)
    return max(0, s.base_out - s.base_in)


def room_for(v: View) -> int:
    """Headroom above what is drawn: what the same weeks needed last year, or two weeks of today's need, at least 5%."""
    return max(v.sig.season_need, 4 * weekly_need(v), v.drawn // 10, 300) + v.suppliers_waiting


def propose(v: View, week: int, raised_before: bool) -> tuple[int, str]:
    if v.klass == "stopped":
        return v.limit, "stopped trading"
    if v.klass == "wind_down":
        target = min(v.limit, v.drawn)
        return target, "wind down: " + "; ".join(v.why[:3])
    room = room_for(v)
    # A sound borrower keeps the limit it has: paying back is not a reason to cut (practice run 2, B05 was cut as it
    # repaid, had no room when the oil season came, and stopped). Only allocate() trims, when the funds are short.
    if v.klass == "carry":
        return max(v.limit, v.drawn + room), f"carry: cover what is drawn and {room} for the weeks ahead; " + "; ".join(v.why[:2])
    if v.klass == "step":
        base = max(v.limit, v.drawn + room)
        tenth = v.asks_for // 10
        if not raised_before:
            return base + tenth, f"step: a tenth of the {v.asks_for} asked for, on top of what the account needs"
        # later steps only when the account shows the new venture: new kinds of spending (vans, drivers, trucks)
        if v.sig.new_outflows and not v.sig.cash_out_recent:
            quarter = max(0, (v.asks_for - v.limit) // 4)
            return max(base + tenth, min(v.asks_for, v.limit + quarter)), (
                f"step: a quarter more, the account shows new spending on {', '.join(v.sig.new_outflows[:3])}")
        return base + tenth, "step: held at the first step until the account shows the new spending"
    return max(v.limit, v.drawn + room), f"support: what is drawn and {room} for the weeks ahead"


def lean(v: View) -> int:
    """The least that keeps the borrower under its limit for two weeks of today's need."""
    return v.drawn + max(2 * weekly_need(v), v.drawn // 50, 100)


def allocate(views: list[View], plan: dict[str, tuple[int, str]], funds: int) -> dict[str, tuple[int, str]]:
    """When the limits wanted do not fit the funds, the borrowers with the least worth for each birr of room go lean
    first, so the money goes where it keeps the most value (the head of credit's question: who should get it)."""
    budget = funds - funds * guards.RESERVE_PCT // 100
    plan = dict(plan)

    def total() -> int:
        return sum(guards.used(plan[v.id][0], v.drawn) for v in views)

    def density(v: View) -> int:
        room = max(1, plan[v.id][0] - v.drawn)
        return v.worth * (100 - v.chance) // room

    # Only a borrower that buys in whole lots (coffee, crude oil) skips a purchase when the limit is short; any other
    # borrower pays its bills over the limit and stops after five weeks. So only lot buyers and new ventures go lean.
    def lot_buyer(v: View) -> bool:
        return any(w in v.sector.lower() for w in ("coffee", "oil"))

    candidates = [v for v in views if v.klass in ("support", "carry")
                  or (v.klass == "step" and v.chance >= WIND_DOWN_FROM)]   # a funded step is not trimmed
    # First pass: room nobody needs in the next four weeks, the largest first. Cutting it is not a harsh step.
    for v in sorted(candidates, key=lambda v: -(plan[v.id][0] - v.drawn - room_for(v))):
        if total() <= budget:
            break
        target, reason = plan[v.id]
        floor = max(v.drawn + room_for(v), min(v.limit, v.drawn + v.sig.season_need_quarter), min(v.limit, v.drawn))
        # take back only what the desk is short, so a later need does not meet a desk that cannot raise
        thin = max(floor, target - (total() - budget))
        if thin < target:
            plan[v.id] = (thin, f"trim: room beyond the next four weeks' need goes back to the desk; {reason}")
    # Second pass, only if still short: the least value per birr goes lean, lot buyers last.
    for v in sorted(candidates, key=lambda v: (lot_buyer(v), density(v))):
        if total() <= budget:
            break
        target, reason = plan[v.id]
        thin = max(lean(v), min(v.limit, v.drawn + v.sig.season_need_quarter), target - (total() - budget))
        if thin < target:
            plan[v.id] = (thin, f"lean: the desk is short of funds and this limit keeps less value per birr; {reason}")
    # When the funds allow, hand what is idle back to sound borrowers that sit near their limits, the most value per
    # birr first, up to drawn plus six weeks of room. Idle funds earn nothing (practice run 3 left 11,600 idle in week 1).
    spare = budget - total()
    if spare > 0:
        # lot buyers first: a lot that does not fit is skipped and the borrower can lose two thirds of its worth
        for v in sorted(candidates, key=lambda v: (not lot_buyer(v), -(v.worth * (100 - v.chance)))):
            if spare <= 0:
                break
            target, reason = plan[v.id]
            want = v.drawn + room_for(v) * 3 // 2
            if want > target:
                give = min(want - target, spare)
                plan[v.id] = (target + give, reason + f"; {give} more from idle funds")
                spare -= give
    return plan


class Policy:
    def __init__(self, folder: Path | None = None):
        self.folder = folder
        self.harsh: dict[str, list[int]] = {}
        self.raised: dict[str, set[str]] = {}

    # -- memory that survives a restart
    def _mem(self, eng: Any, run_id: str) -> Path:
        return eng._dir(run_id) / "policy_memory.json"

    def load(self, eng: Any, run_id: str) -> None:
        if run_id in self.harsh:
            return
        p = self._mem(eng, run_id)
        m = json.loads(p.read_text()) if p.exists() else {}
        self.harsh[run_id] = list(m.get("harsh_weeks", []))
        self.raised[run_id] = set(m.get("raised", []))

    def save(self, eng: Any, run_id: str) -> None:
        self._mem(eng, run_id).write_text(json.dumps({"harsh_weeks": self.harsh[run_id], "raised": sorted(self.raised[run_id])}))

    def views(self, desk: dict[str, Any], files: dict[str, Any], statements: dict[str, list[Any]], week: int) -> list[View]:
        rows = desk.get("borrowers") or []
        names = {r.get("name", "") for r in rows}
        out = []
        for r in rows:
            f = files.get(r["id"]) or {}
            out.append(View(
                id=r["id"], name=r.get("name", ""), sector=r.get("sector", ""), group=r.get("group", "") or "",
                limit=int(r.get("limit", 0)), drawn=int(r.get("drawn", 0)), weeks_over=int(r.get("weeks_over_limit", 0)),
                suppliers_waiting=int(r.get("suppliers_waiting", 0)), security=str(r.get("security", "none")),
                status=str(r.get("status", "trading")), asks_for=int(f.get("asks_for", 0) or 0),
                worth=int(f.get("valued_last_year", 0) or 0), notes=str(f.get("notes", "")),
                sig=signals(r["id"], statements.get(r["id"], []), week, names)))
        all_payers = set().union(*(v.sig.payers_recent for v in out)) if out else set()
        others_base = {v.id: set().union(*(o.sig.payers_base for o in out if o.id != v.id)) for v in out}
        risky: set[str] = set()
        for _ in range(2):
            for v in out:
                v.chance, v.why = score(v, all_payers, risky, others_base)
            risky = {v.name for v in out if v.chance >= WIND_DOWN_FROM or v.status != "trading"}
        for v in out:
            v.klass = classify(v)
        return out

    async def decide(self, eng: Any, run_id: str, week: int, event: Any, desk: dict[str, Any],
                     files: dict[str, Any], statements: dict[str, list[Any]]) -> str:
        if week <= 0 or week > 13 or not desk.get("open", True):
            return f"The quarter is over. The desk was read at week {desk.get('week', week)}."
        self.load(eng, run_id)
        views = self.views(desk, files, statements, week)
        by_id = {v.id: v for v in views}
        plan = {v.id: propose(v, week, v.id in self.raised[run_id]) for v in views}
        plan = allocate(views, plan, int(desk.get("funds", 0)))
        state = guards.DeskState.from_desk(desk, self.harsh[run_id])
        rows = [(v.id, v.group, v.limit, v.drawn, plan[v.id][0], v.chance, v.worth, plan[v.id][1]) for v in views]
        decisions = guards.check_all(state, rows)
        done, refused, kept = 0, 0, 0
        # cuts and unchanged limits first: they free funds and confirm each limit for the week
        for d in sorted(decisions, key=lambda d: d.final > d.old):
            v = by_id[d.borrower]
            if v.status != "trading":
                continue
            if d.final > d.old:
                continue
            ok = await self.send(eng, run_id, week, d)
            done, refused, kept = done + (ok and d.final != d.old), refused + (not ok), kept + (ok and d.final == d.old)
        raises = [d for d in decisions if d.final > d.old and by_id[d.borrower].status == "trading"]
        if raises:
            # read the desk again: the cuts changed what is free
            fresh = await eng.try_call(run_id, "credit_read_desk", {}, week=week) or desk
            fresh_rows = {b["id"]: b for b in fresh.get("borrowers", [])}
            state2 = guards.DeskState.from_desk(fresh, self.harsh[run_id])
            rows2 = [(v.id, v.group, int(fresh_rows.get(v.id, {}).get("limit", v.limit)),
                      int(fresh_rows.get(v.id, {}).get("drawn", v.drawn)),
                      plan[v.id][0] if any(d.borrower == v.id for d in raises) else int(fresh_rows.get(v.id, {}).get("limit", v.limit)),
                      v.chance, v.worth, plan[v.id][1]) for v in views]
            for d in guards.check_all(state2, rows2):
                if d.final > d.old and any(r.borrower == d.borrower for r in raises):
                    ok = await self.send(eng, run_id, week, d)
                    done, refused = done + ok, refused + (not ok)
                    if ok:
                        self.raised[run_id].add(d.borrower)
        asked = await self.security(eng, run_id, week, views, state)
        visits = await self.visits(eng, run_id, week, views)
        filed = await self.file_outlook(eng, run_id, week, views) if week in OUTLOOK_WEEKS else ""
        self.save(eng, run_id)
        # Each week is graded on where the desk stands after we act, so keep that picture to compare weeks.
        after = await eng.try_call(run_id, "credit_read_desk", {}, week=week)
        if after is not None:
            eng.save(run_id, f"week-{week:02d}-after.json", {"week": week, "desk": after})
        eng.note(run_id, "outlook_view.jsonl", {"week": week, "chances": {v.id: v.chance for v in views},
                                                "classes": {v.id: v.klass for v in views}, "why": {v.id: v.why for v in views}})
        counts = {k: sum(v.klass == k for v in views) for k in ("support", "carry", "step", "wind_down", "stopped")}
        return (f"Week {week}: {done} limits changed, {kept} confirmed, {refused} refused, {asked} security, {visits} visits. "
                + ", ".join(f"{k} {n}" for k, n in counts.items() if n) + (f". {filed}" if filed else ""))

    async def send(self, eng: Any, run_id: str, week: int, d: "guards.Decision") -> bool:
        eng.note(run_id, "decisions.jsonl", {"week": week, **d.__dict__})
        reason = (d.reason + ("; checks: " + "; ".join(d.checks) if d.checks else ""))[:1900] or "weekly review"
        try:
            await eng.call(run_id, "credit_set_limit", {"borrower": d.borrower, "limit": int(d.final), "reason": reason},
                           write=True, week=week)
            return True
        except Exception:
            return False  # refused.jsonl holds why; the desk keeps believing the old limit

    async def security(self, eng: Any, run_id: str, week: int, views: list[View], state: "guards.DeskState") -> int:
        asked = 0
        for v in sorted(views, key=lambda x: -x.drawn):
            if v.klass != "wind_down" or v.security not in ("none", "") or not state.harsh_allowed(week):
                continue
            try:
                await eng.call(run_id, "credit_ask_security",
                               {"borrower": v.id, "reason": "; ".join(v.why[:3]) or "risk has risen"}, write=True, week=week)
                state.harsh_done(week)
                asked += 1
            except Exception:
                pass
        return asked

    async def visits(self, eng: Any, run_id: str, week: int, views: list[View]) -> int:
        """Visits go where they can change a decision: carry and step borrowers, the largest drawn first."""
        picks = sorted((v for v in views if v.klass in ("carry", "step") and v.status == "trading"), key=lambda x: -x.drawn)
        n = 0
        for v in picks[:VISITS_A_WEEK]:
            got = await eng.try_call(run_id, "credit_send_officer", {"borrower": v.id}, write=True, week=week)
            if got is not None:
                eng.note(run_id, "visits.jsonl", {"week": week, "borrower": v.id, "seen": got})
                n += 1
        return n

    async def file_outlook(self, eng: Any, run_id: str, week: int, views: list[View]) -> str:
        chances = {v.id: max(0, min(100, int(v.chance))) for v in views}
        got = await eng.try_call(run_id, "credit_file_outlook", {"chances": chances}, write=True, week=week)
        return "Outlook filed" if got is not None else "Outlook refused"
