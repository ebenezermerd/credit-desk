# Design

## A tick from start to answer

1. The relay poller takes the item from `endpoint_inbox_next`. Two pollers run, and each poll gives up after 15 seconds so a stalled connection cannot hold a week.
2. The front door reads the call. A `deliver` that arrives before `start_session` waits up to 20 seconds for the session. With no session it answers deferred and saves nothing.
3. The tick is saved before any work. A tick that comes twice is answered from the saved answer and worked once.
4. The desk engine opens the desk once per run, reads the desk, the files and the statements of closed weeks, four calls at a time, and saves what it read.
5. The policy proposes a limit for every trading borrower. The guards check each one. Cuts go first, the desk is read again, then raises.
6. Security, visits and the outlook follow. The desk is read once more and saved as the picture the week is judged on.
7. The answer goes back on its own connection, so it never waits behind a poll. It holds the event, the status, an acknowledgement and a short summary in whole numbers.

## Checks outside the policy

| Check | Where | Test |
|---|---|---|
| A tick twice is worked once | `front_door.py` | `test_a_tick_that_arrives_twice_is_worked_once` |
| A tick before the session waits | `front_door.py` | `test_tick_before_start_session_waits_for_it` |
| No decimal in an answer | `front_door.py` | `test_no_decimal_anywhere_in_an_answer` |
| A refusal is never counted as done | `desk.py` | `test_refusal_is_raised_not_returned` |
| Statement reads of at most eight weeks, never the open week | `desk.py` | `test_statements_never_ask_more_than_8_weeks_and_read_each_week_once` |
| No harsh cut, central bank limit, funds | `guards.py` | `test_guards_stop_a_harsh_cut_a_big_move_and_overspending`, `test_group_limit_counts_borrowers_together` |
| Harsh step window | `guards.py` | `test_harsh_window_counts_five_weeks` |
| No idle funds while a sound borrower is lean | `policy.py` | `test_no_sound_borrower_is_lean_while_funds_are_idle` |
| One full week against a recorded desk | all | `test_one_week_end_to_end` |

Every call to the world is written to `calls.jsonl` and every refusal to `refused.jsonl` with a warning in the log. A `credit_set_limit` that comes back refused, for example `over_the_desk_funds`, is logged and the desk keeps believing the old limit.

## What survives a restart

The run, its secrets and every answered tick live in SQLite. The harsh step weeks and the borrowers already given a first step live in `policy_memory.json` in the run's folder. The desk is opened once per run, marked by a flag file.

## The simulator

`scripts/simulate.py` replays a recorded quarter without the network. Drawn follows the statement flows plus interest, up to the limit. Above it the borrower keeps suppliers waiting up to an eighth of its opening limit, then goes over, and after five weeks over it stops. Coffee and oil lots are bought only if they fit, with the sales coming back after last year's delay. It reproduces every stop in the recorded runs to the week, and the coffee lots one exporter really bought. It cannot show the new customers a funded venture would have won, because the recording has none.

## Context for the model of the world

Nothing here is a language model. The Week 3 relay, front door and state store were carried over unchanged in shape. The credit engine, policy, guards and simulator are new for this week.
