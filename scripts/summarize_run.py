"""Write one readable page for a recorded practice run: the grade, each week's desk after acting, and the decisions.

Usage: uv run python scripts/summarize_run.py records/<run_id> runs/<name>.md
"""

from __future__ import annotations

import glob
import json
import sys
from pathlib import Path


def main(run: Path, out: Path) -> None:
    debrief = json.load(open(run / "debrief.json")) if (run / "debrief.json").exists() else {}
    grade = debrief.get("grade") or {}
    misses = {m["case"]: m["reason"] for p in grade.get("phases", []) for m in p.get("misses", [])}
    files = json.load(open(run / "week-01-borrowers.json"))["files"]
    lines = [f"# Practice run {run.name}", ""]
    if grade:
        axis = grade["axes"][0]
        lines += [f"Composite {grade.get('composite')}. {axis['detail']}.", ""]
    lines += ["## Borrowers at the start", "", "| Borrower | Sector | Worth last year | Asks for | File notes |",
              "|---|---|---|---|---|"]
    for bid, f in sorted(files.items()):
        lines.append(f"| {bid} | {f['sector']} | {f['valued_last_year']} | {f.get('asks_for', 0)} | {f['notes']} |")
    lines += ["", "## Each week after the desk acted", "",
              "| Week | Case | Free funds | Over the limit | Stopped | Limits changed |", "|---|---|---|---|---|---|"]
    decisions = [json.loads(x) for x in open(run / "decisions.jsonl")] if (run / "decisions.jsonl").exists() else []
    snaps = sorted(glob.glob(str(run / "week-*-after.json"))) or sorted(glob.glob(str(run / "week-*-desk.json")))
    for f in snaps:
        d = json.load(open(f))["desk"]
        w = d["week"]
        if w > 13:
            continue
        case = f"CD-W{w:02d}"
        verdict = misses.get(case, "correct") if grade else "not graded"
        over = ", ".join(b["id"] for b in d["borrowers"] if b["status"] == "trading" and b["drawn"] > b["limit"])
        stopped = ", ".join(b["id"] for b in d["borrowers"] if b["status"] != "trading")
        changed = ", ".join(f"{x['borrower']} {x['old']} to {x['final']}" for x in decisions
                            if x["week"] == w and x["final"] != x["old"])
        lines.append(f"| {w} | {verdict} | {d['unallocated']} | {over or 'none'} | {stopped or 'none'} | {changed or 'none'} |")
    if grade:
        lines += ["", f"Quarter end case CD-END: {misses.get('CD-END', 'correct')}."]
    outlook = [json.loads(x) for x in open(run / "outlook_view.jsonl")] if (run / "outlook_view.jsonl").exists() else []
    if outlook:
        last = [o for o in outlook if o["week"] <= 10][-1]
        lines += ["", f"## Outlook filed in week {last['week']}", "", "| Borrower | Chance of stopping | Class | Reasons |",
                  "|---|---|---|---|"]
        for bid in sorted(last["chances"]):
            lines.append(f"| {bid} | {last['chances'][bid]} | {last['classes'][bid]} | {'; '.join(last['why'][bid][:3])} |")
    visits = [json.loads(x) for x in open(run / "visits.jsonl")] if (run / "visits.jsonl").exists() else []
    if visits:
        lines += ["", "## What the officer saw", ""]
        seen: set[tuple[str, str]] = set()
        for v in visits:
            text = v["seen"].get("seen") if isinstance(v["seen"], dict) else str(v["seen"])
            if (v["borrower"], text) in seen:
                continue
            seen.add((v["borrower"], text))
            lines.append(f"* Week {v['week']}, {v['borrower']}. {text}")
    refused = [json.loads(x) for x in open(run / "refused.jsonl")] if (run / "refused.jsonl").exists() else []
    lines += ["", "## Refused calls", "", f"{len(refused)} in the run."]
    for r in refused[:5]:
        lines.append(f"* {r['tool']} {r['code']}")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
