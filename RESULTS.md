# Results

Five practice runs on 1 January 2027, all on the `credit-desk-practice` scenario. Each run is a new book of ten borrowers with new names and sectors. A run is fourteen cases, one for each week and one for the quarter end, and a case is judged on where the desk stands after the agent acts that week.

| Run | Score | Cases right | What the desk did | Borrowers stopped |
|---|---|---|---|---|
| [1](runs/practice-1.md) | 0 | 0 of 14 | Listened only, and a network outage lost five ticks | none read |
| [2](runs/practice-2.md) | 0 | 0 of 14 | Acted every week with every call accepted | 5 |
| [3](runs/practice-3.md) | 0 | 0 of 14 | Idle funds and the move cap fixed | 5 |
| [4](runs/practice-4.md) | 42 | 6 of 14, weeks 1 to 6 | Seasonal room kept, no idle funds, payers judged across the book | 3, in week 7 |
| [5](runs/practice-5.md) | 56 | 8 of 14, weeks 1 to 8 | New ventures step funded | 3, in week 7 |

## What each run taught

**Run 1.** The relay poll could hang for minutes when the network dropped. Each poll now gives up after 15 seconds and the machine is kept awake.

**Run 2.** Every tick was answered on time and it still scored 0, so timing and the reply were never the problem. The tutor confirmed the reply text is not graded. Three faults in the policy showed. A sound oil borrower had its limit cut as it paid back and later stopped. A borrower was wound down on one week of thin data. A 3% reserve sat idle.

**Run 3.** Week 1 ended with 11,600 of funds free, nobody over a limit and nothing stopped, and it was still wrong. Staying inside funds is not enough, the desk has to use them well. The harsh step window was off by a week and cost a 1.5% trim of funds.

**Simulator.** Before run 4 the recorded quarters were replayed offline. The simulator reproduces every recorded stop to the week. It showed that the coffee exporters bought no lots in runs 2 and 3, which cuts their worth to about a third, and that a week 1 trim had taken the room one borrower needed for term opening stock in weeks 6 to 8. Trims now keep the season still to come.

| Recorded world | Doing nothing | Recorded run | Current policy |
|---|---|---|---|
| Run 2 | −12,069 | −12,513 | −10,437 |
| Run 3 | −10,189 | −13,341 | −8,706 |
| Run 4 | −3,261 | −2,116 | −701 |
| Run 5 | −2,958 | −2,597 | not yet replayed |

Value is interest earned, less the loss on borrowers that stop, plus the worth of those that survive. Higher is better. The full output is in [runs/simulator/comparison.txt](runs/simulator/comparison.txt).

**Run 4.** The first score above 0. Weeks 1 to 6 were right. Three borrowers stopped in week 7 and every later case was wrong, including weeks 10 to 13 when the desk was inside its funds. One of the three was closed file 2, a borrower asking for money to reach new customers while its old customer slowed. We only carried it.

**Run 5.** New ventures now get a tenth of their ask first. The right stretch grew to week 8. The borrower that got the step took 600 to its head office in cash the same week, which is closed file 3, and was wound down the next week as the policy says. Three borrowers again stopped in week 7.

## What is still wrong

* Once borrowers start failing, their drawn money holds the desk over its funds for weeks, and no limit can be raised. The coffee exporters then miss their lots.
* The officer's reports are read but not yet used as a signal.
* The market page is not read.
* Every case after the first stop has been wrong in both scored runs. The grader's reference desk probably keeps those borrowers alive or loses less on them, and we have not yet found how.

## Final runs

Not started. They need the owner's yes and the final scenario was not yet listed for the endpoint when this page was written.
