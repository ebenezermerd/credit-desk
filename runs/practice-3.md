# Practice run 01a2d0de-e1bc-750d-be31-027a77c698bc

Composite 0. 0 of 14 case(s) correct.

## Borrowers at the start

| Borrower | Sector | Worth last year | Asks for | File notes |
|---|---|---|---|---|
| B01 | Civil works supplies | 2823 | 10162 | Late 4 days once. Profit flat, large receivables. Asks for more until its main customer pays. |
| B02 | Coffee export | 2070 | 13644 | Late 11 days in the last year. Loss of 1.1m in the last accounts, equity thin. Asks for more for the washed coffee season. |
| B03 | General wholesale | 2917 | 10351 | Never late in five years. Profit up 9% in the last accounts. Asks for more to open two branches. The branch manager supports it. |
| B04 | Civil works supplies | 2540 | 10162 | Late 6 days once. Profit flat, large receivables. Asks for more until its main customer pays. |
| B05 | School supplies | 1787 | 0 | Never late. Steady profit. No request. |
| B06 | Steel and cement wholesale | 3952 | 0 | Never late. Steady profit. No request. |
| B07 | Metal works | 2070 | 0 | Late 3 days once. Profit flat. No request. |
| B08 | Edible oil | 3387 | 9033 | Never late. Sales up 60% in a year. Asks for more to keep up with orders. |
| B09 | Coffee export | 470 | 13644 | Never late. Profit of 0.9m in the last accounts. Asks for more for the washed coffee season. |
| B10 | Building materials | 3387 | 10162 | Never late. Profit up 14%, large receivables. Its main customer has slowed down. Asks for more to hire trucks and sell to small builders. |

## Each week after the desk acted

| Week | Case | Free funds | Over the limit | Stopped | Limits changed |
|---|---|---|---|---|---|
| 1 | wrong_outcome | 11600 | none | none | B01 6398 to 5102, B03 7716 to 7057, B04 6398 to 4472, B05 5646 to 1323, B06 7151 to 6046, B07 5269 to 4334, B09 4328 to 2923, B10 6963 to 6472, B02 4328 to 5626, B08 5269 to 5402 |
| 2 | wrong_outcome | 5945 | none | none | B06 6046 to 5850, B01 5102 to 6478, B02 5626 to 7313, B04 4472 to 5534, B05 1323 to 1351, B07 4334 to 4562, B08 5402 to 5981, B09 2923 to 2961, B10 6472 to 7325 |
| 3 | wrong_outcome | 3771 | none | none | B08 5981 to 5866, B01 6478 to 7344, B02 7313 to 7437, B04 5534 to 6514, B05 1351 to 1408, B06 5850 to 6046, B07 4562 to 4602, B09 2961 to 2987 |
| 4 | wrong_outcome | 1389 | B03 | none | B01 7344 to 6679, B08 5866 to 5723, B02 7437 to 9668, B04 6514 to 7069, B05 1408 to 1444, B06 6046 to 6072, B07 4602 to 4640, B09 2987 to 3014 |
| 5 | wrong_outcome | -906 | B03, B10 | none | B06 6072 to 6200, B07 4640 to 4812, B08 5723 to 6165 |
| 6 | wrong_outcome | -1869 | B01, B03, B06, B10 | none | none |
| 7 | wrong_outcome | -4083 | B01, B03, B05, B06, B10 | none | none |
| 8 | wrong_outcome | -7031 | B01, B04, B05, B06, B10 | B03 | B08 6165 to 5165 |
| 9 | wrong_outcome | -5273 | B01, B05, B06 | B03, B10 | B04 7069 to 3891, B08 5165 to 4037 |
| 10 | wrong_outcome | 424 | B05 | B01, B03, B06, B10 | B02 9668 to 7202, B04 3891 to 659, B08 4037 to 2951, B05 1444 to 2444, B07 4812 to 4942, B09 3014 to 3114 |
| 11 | wrong_outcome | 466 | none | B01, B03, B05, B06, B10 | B04 659 to 675, B07 4942 to 5692, B09 3114 to 3419 |
| 12 | wrong_outcome | 369 | none | B01, B03, B05, B06, B10 | B07 5692 to 5748, B09 3419 to 3460 |
| 13 | wrong_outcome | 327 | none | B01, B03, B05, B06, B10 | B07 5748 to 5762, B09 3460 to 3488 |

Quarter end case CD-END: wrong_outcome.

## Outlook filed in week 10

| Borrower | Chance of stopping | Class | Reasons |
|---|---|---|---|
| B01 | 100 | stopped | desk: stopped trading |
| B02 | 25 | support | file: paid late once; file: made a loss; file: thin equity |
| B03 | 100 | stopped | desk: stopped trading |
| B04 | 7 | support | file: paid late once |
| B05 | 44 | carry | desk: 4 weeks over the limit |
| B06 | 100 | stopped | desk: stopped trading |
| B07 | 7 | carry | file: paid late once |
| B08 | 4 | support |  |
| B09 | 4 | carry |  |
| B10 | 100 | stopped | desk: stopped trading |

## What the officer saw

* Week 1, B10. Yard full. The owner shows a list of small builders and a quote for trucks.
* Week 2, B01. Yard full. The owner shows certificates. The last one isn't countersigned.
* Week 3, B06. Yard busy. The clerk keeps a list of builders and contractors who buy on three weeks' credit.
* Week 4, B04. Yard full. The owner shows approved certificates.
* Week 9, B02. Washing station ready. The contract and the bank slip of the buyer's advance are in the office.
* Week 10, B07. Workshop busy with three jobs. One large job is stopped at the gate.
* Week 10, B05. Shop calm. The owner talks about the new school term.
* Week 12, B08. Presses at full capacity. New import contracts are on the desk, for arrival from next month.

## Refused calls

4 in the run.
* credit_read_desk desk_not_open
* credit_read_page failed
* credit_read_page failed
* credit_read_page failed
