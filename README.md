# Credit Desk

An operator agent that runs a business credit desk in Sim Hours for thirteen weeks. Each week it reads the desk, every borrower's file and bank statement, sets a limit for every trading borrower, asks for security where a borrower is being wound down, sends the officer on two visits and files the outlook. It answers each weekly tick only after that work is done.

No language model makes a credit decision. The policy is code, and every limit it proposes passes checks in code before it is sent.

## Where to read

| Page | What it holds |
|---|---|
| [CREDIT_POLICY.md](CREDIT_POLICY.md) | How a borrower is scored, classed and given a limit, and which closed file each rule comes from |
| [DESIGN.md](DESIGN.md) | How a tick travels from the relay to the desk and back, and the checks that sit outside the policy |
| [RESULTS.md](RESULTS.md) | Every practice run with its score, what went wrong and what changed next |
| [runs/](runs/) | One page per run with the desk after each week, the outlook, the officer's reports and refused calls |
| [runs/simulator/comparison.txt](runs/simulator/comparison.txt) | The offline simulator comparing doing nothing, the recorded run and the current policy |

## Run it

```bash
uv sync
```

```bash
uv run pytest -q
```

```bash
uv run credit-desk act
```

`credit-desk listen` reads the desk every week and changes nothing, which is useful as a baseline. The process needs a `.env` with the relay settings. It is never committed.

To replay a recorded quarter offline.

```bash
uv run python scripts/simulate.py records/<run_id> recorded passive current
```

## Layout

| Path | Part |
|---|---|
| `src/credit_desk/relay.py` | Polls the Sim Hours relay and replies on a separate connection |
| `src/credit_desk/front_door.py` | The operator contract, waiting for a session, working a tick once |
| `src/credit_desk/desk.py` | Opens the desk, reads what the week allows and records every call |
| `src/credit_desk/features.py` | Signals from the statements, such as a lost payer, a round trip or a season |
| `src/credit_desk/policy.py` | The credit policy |
| `src/credit_desk/guards.py` | Checks on every limit before it is sent |
| `scripts/simulate.py` | The offline desk simulator |
| `scripts/summarize_run.py` | Writes a run's page from its records |
| `tests/` | Tests for the door, the policy, the guards and one full week against a recorded desk |

## Use of AI

The code and these pages were written with Claude Code, working with the author, who made the decisions and checked the runs.
