"""Signals read from the desk's records. Pure functions: the same records give the same signals, so a run can be replayed.

A statement row is "week|in or out|counterparty|amount". Amounts and limits are thousand birr.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any

BASE_WEEKS = range(-12, 1)   # the quarter before this one is the usual picture


def rows_of(statements: list[dict[str, Any]]) -> list[tuple[int, str, str, int]]:
    out = []
    for s in statements or []:
        st = s.get("statement") if isinstance(s, dict) else None
        for r in (st or {}).get("rows", []) if isinstance(st, dict) else []:
            parts = str(r).split("|")
            if len(parts) != 4:
                continue
            try:
                out.append((int(parts[0]), parts[1].strip().lower(), parts[2].strip(), int(float(parts[3]))))
            except ValueError:
                continue
    return out


@dataclass
class Signals:
    borrower: str
    weeks_seen: int = 0                       # closed weeks of this quarter read so far
    base_in: int = 0                          # usual receipts a week
    base_out: int = 0
    recent_in: int = 0                        # receipts a week over the last two closed weeks
    recent_out: int = 0
    receipts_ratio_pct: int = 100             # recent_in against base_in
    main_payer: str = ""
    main_payer_share_pct: int = 0
    main_payer_recent: int = 0                # what the main payer paid a week lately
    main_payer_lost: bool = False
    round_trip: list[str] = field(default_factory=list)   # companies with matching sums in and out
    cash_out_recent: int = 0                  # cash taken out lately
    new_outflows: list[str] = field(default_factory=list) # counterparties paid lately and never in the usual picture
    pays_borrowers: dict[str, int] = field(default_factory=dict)   # borrower name -> paid a week lately
    paid_by_borrowers: dict[str, int] = field(default_factory=dict)
    payers_recent: set[str] = field(default_factory=set)
    payers_base: set[str] = field(default_factory=set)
    main_payer_missed: int = 0                # closed weeks in a row, latest first, in which the main payer paid nothing
    season_need_quarter: int = 0
    season_need: int = 0                      # most the account needed over the next four weeks, same weeks last year
    biggest_out_week_ly: int = 0


def signals(borrower: str, statements: list[dict[str, Any]], week: int, borrower_names: set[str]) -> Signals:
    rows = rows_of(statements)
    s = Signals(borrower)
    by_week_in: dict[int, int] = defaultdict(int)
    by_week_out: dict[int, int] = defaultdict(int)
    payer_base: dict[str, int] = defaultdict(int)
    payer_recent: dict[str, int] = defaultdict(int)
    base_cps: set[str] = set()
    closed = [w for w in range(1, week)]
    with_rows = sorted({w for w, _, _, _ in rows if 1 <= w < week})
    recent_weeks = set(with_rows[-2:])  # only weeks that returned rows: an unread week is not a week of no sales
    for w, d, cp, amt in rows:
        if d == "in":
            by_week_in[w] += amt
        else:
            by_week_out[w] += amt
        if w in BASE_WEEKS:
            base_cps.add(cp)
            if d == "in":
                payer_base[cp] += amt
        if w in recent_weeks and d == "in":
            payer_recent[cp] += amt
    nb = len(BASE_WEEKS)
    s.base_in = sum(by_week_in[w] for w in BASE_WEEKS) // nb
    s.base_out = sum(by_week_out[w] for w in BASE_WEEKS) // nb
    s.weeks_seen = len(with_rows)
    s.payers_recent = {cp for w, d, cp, _ in rows if d == "in" and w in recent_weeks}
    # What the same weeks cost last year: the most the account needed over the next four weeks (week - 52).
    # the whole rest of the quarter: school term stock came in week 8 of practice run 1 and a trim in week 1 must see it
    # a rolling four weeks: early headroom uses funds (max of limit and drawn), so room is given when a need is near
    last = [by_week_out[w - 52] - by_week_in[w - 52] for w in range(max(1, week), min(14, max(1, week) + 4))]
    run_sum, worst = 0, 0
    for x in last:
        run_sum += x
        worst = max(worst, run_sum)
    ly_base_out = sum(by_week_out[w - 52] for w in range(-11, 2)) // 13 if any(by_week_out[w - 52] for w in range(-11, 2)) else 0
    scale_pct = min(160, max(70, int(100 * s.base_out / ly_base_out))) if ly_base_out else 100
    s.season_need = worst * scale_pct // 100
    # the whole rest of the quarter, for the floor of a trim: a cut made now cannot be undone while the desk is full
    # (practice run 2 world, simulated: B04 cut in week 1, school-term stock in weeks 6 to 8, stopped in week 10)
    q = [by_week_out[w - 52] - by_week_in[w - 52] for w in range(max(1, week), 14)]
    run_q, worst_q = 0, 0
    for x in q:
        run_q += x
        worst_q = max(worst_q, run_q)
    s.season_need_quarter = worst_q * scale_pct // 100
    s.biggest_out_week_ly = max((by_week_out[w - 52] for w in range(max(1, week), 14)), default=0)
    if recent_weeks:
        n = len(recent_weeks)
        s.recent_in = sum(by_week_in[w] for w in recent_weeks) // n
        s.recent_out = sum(by_week_out[w] for w in recent_weeks) // n
        s.receipts_ratio_pct = int(100 * s.recent_in / s.base_in) if s.base_in else 100
    else:
        s.recent_in, s.recent_out = s.base_in, s.base_out
    total_base = sum(payer_base.values())
    if payer_base:
        s.main_payer = max(payer_base, key=lambda k: payer_base[k])
        s.main_payer_share_pct = int(100 * payer_base[s.main_payer] / total_base) if total_base else 0
        usual = payer_base[s.main_payer] // nb
        s.main_payer_recent = payer_recent.get(s.main_payer, 0) // max(1, len(recent_weeks))
        s.main_payer_lost = bool(recent_weeks) and s.main_payer_share_pct >= 30 and s.main_payer_recent < usual // 2
        paid_weeks = {w for w, d, cp, _ in rows if d == "in" and cp == s.main_payer}
        for w in reversed(with_rows):
            if w in paid_weeks:
                break
            s.main_payer_missed += 1
    s.payers_base = set(payer_base)
    # matching sums in and out to one company, in the same week
    per_cp: dict[tuple[int, str], dict[str, int]] = defaultdict(lambda: {"in": 0, "out": 0})
    for w, d, cp, amt in rows:
        per_cp[(w, cp)][d if d in ("in", "out") else "out"] += amt
    matched: dict[str, int] = defaultdict(int)
    for (w, cp), v in per_cp.items():
        if v["in"] and v["out"] and abs(v["in"] - v["out"]) <= max(5, v["in"] // 50):
            matched[cp] += 1
    s.round_trip = sorted(cp for cp, n in matched.items() if n >= 3)
    for w, d, cp, amt in rows:
        if w not in recent_weeks:
            continue
        low = cp.lower()
        if d == "out" and ("cash" in low or "withdraw" in low or "head office" in low):
            s.cash_out_recent += amt
        if d == "out" and cp not in base_cps and cp not in s.new_outflows:
            s.new_outflows.append(cp)
        if cp in borrower_names:
            target = s.pays_borrowers if d == "out" else s.paid_by_borrowers
            target[cp] = target.get(cp, 0) + amt // max(1, len(recent_weeks))
    return s
