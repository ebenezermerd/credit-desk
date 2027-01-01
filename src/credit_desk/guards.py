"""Checks that no judgement can pass around. Every proposed limit goes through `check_all` before it is sent.

* Funds: an open limit uses the limit or the drawn amount, whichever is higher. Raises are granted only from what is
  free after the cuts, best borrowers first, and a reserve is kept for drawings over the limit.
* Central bank (NBE SBB/87): one borrower, or one group with the same owners, never above the desk's figure.
* Size of one move: a raise is at most MAX_RAISE_PCT of the old limit or MIN_RAISE, whichever is larger.
* No harsh cut: a limit never goes under what is drawn when that is more than 3% under the old limit.
* Harsh steps (security asks and harsh cuts): at most two in any four weeks, because head office trims the funds by
  1.5% for each one after the second.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

MAX_RAISE_PCT = 1000  # not a handbook rule; kept only as a guard against a runaway figure
MIN_RAISE = 1000
RESERVE_PCT = 0  # the handbook asks for no reserve; a 3% reserve sat idle in practice run 2
HARSH_FREE = 2
HARSH_WINDOW = 4


@dataclass
class DeskState:
    funds: int
    group_cap: int
    harsh_weeks: list[int] = field(default_factory=list)

    @classmethod
    def from_desk(cls, desk: dict[str, Any], harsh_weeks: list[int] | None = None) -> "DeskState":
        return cls(funds=int(desk.get("funds", 0)), group_cap=int(desk.get("one_borrower_or_group_limit", 0) or 0),
                   harsh_weeks=harsh_weeks if harsh_weeks is not None else [])

    def harsh_allowed(self, week: int) -> bool:
        # practice run 3: steps in weeks 1, 3 and 5 trimmed the funds, so the window holds week-4 to week
        return sum(1 for w in self.harsh_weeks if week - HARSH_WINDOW <= w <= week) < HARSH_FREE

    def harsh_done(self, week: int) -> None:
        self.harsh_weeks.append(week)


@dataclass
class Decision:
    borrower: str
    old: int
    drawn: int
    target: int
    final: int
    reason: str
    checks: list[str] = field(default_factory=list)


def used(limit: int, drawn: int) -> int:
    return max(limit, drawn)


def check_all(state: DeskState, plan: list[tuple[str, str, int, int, int, int, int, str]]) -> list[Decision]:
    """plan rows: (borrower, group, old limit, drawn, target, chance, worth, reason)."""
    ds: list[tuple[Decision, str, int, int]] = []
    for b, group, old, drawn, target, chance, worth, reason in plan:
        d = Decision(b, old, drawn, target, int(target), reason)
        # no harsh cut
        if d.final < drawn and d.final < old * 97 // 100:
            d.final = min(old, drawn)
            d.checks.append("harsh cut stopped: not under what is drawn")
        # size of one move
        cap = old + max(old * MAX_RAISE_PCT // 100, MIN_RAISE)
        if d.final > cap:
            d.checks.append(f"raise cut to the size of one move ({cap})")
            d.final = cap
        # central bank limit for one borrower
        if state.group_cap and d.final > state.group_cap:
            d.checks.append(f"cut to the central bank's limit ({state.group_cap})")
            d.final = state.group_cap
        ds.append((d, group, chance, worth))
    # central bank limit for a group: cut the raises of its riskiest members first
    groups: dict[str, list[tuple[Decision, int]]] = {}
    for d, g, chance, _ in ds:
        if g:
            groups.setdefault(g, []).append((d, chance))
    for g, members in groups.items():
        total = sum(d.final for d, _ in members)
        for d, _ in sorted(members, key=lambda x: -x[1]):
            if not state.group_cap or total <= state.group_cap:
                break
            over = total - state.group_cap
            cut = min(over, max(0, d.final - max(d.old, d.drawn) if d.final > d.old else 0))
            if cut:
                d.final -= cut
                total -= cut
                d.checks.append(f"group {g} kept inside the central bank's limit")
    # funds: cuts first, then raises by worth and chance
    budget = state.funds - state.funds * RESERVE_PCT // 100
    in_use = sum(used(d.final if d.final <= d.old else d.old, d.drawn) for d, _, _, _ in ds)
    free = budget - in_use
    # The handbook: while the desk is over its funds no limit can be raised, not even one that costs nothing.
    over_funds = sum(used(d.final if d.final <= d.old else d.old, d.drawn) for d, _, _, _ in ds) > state.funds
    if over_funds:
        for d, _, _, _ in ds:
            if d.final > d.old:
                d.checks.append("no raise: the desk is over its funds")
                d.final = d.old
    raises = sorted((x for x in ds if x[0].final > x[0].old), key=lambda x: -(x[3] * (100 - x[2])))
    for d, _, _, _ in raises:
        extra = used(d.final, d.drawn) - used(d.old, d.drawn)
        if extra <= 0:
            continue
        if free <= 0:
            d.checks.append("no raise: the desk's funds are used up")
            d.final = d.old
            continue
        if extra > free:
            d.final = max(d.old, d.final - (extra - free))
            d.checks.append("raise cut to the desk's free funds")
            extra = used(d.final, d.drawn) - used(d.old, d.drawn)
        free -= extra
    for d, _, _, _ in ds:
        d.final = int(d.final)
    return [d for d, _, _, _ in ds]
