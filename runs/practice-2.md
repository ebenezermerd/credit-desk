# Practice run 01a2d0a0-d9f4-738d-866b-431d316a1cb7

Composite 0. 0 of 14 case(s) correct.

## Borrowers at the start

| Borrower | Sector | Worth last year | Asks for | File notes |
|---|---|---|---|---|
| B01 | Steel and cement wholesale | 4330 | 0 | Never late. Steady profit. No request. |
| B02 | Coffee export | 515 | 14949 | Never late. Profit of 0.9m in the last accounts. Asks for more for the washed coffee season. |
| B03 | Coffee export | 2268 | 14949 | Late 11 days in the last year. Loss of 1.1m in the last accounts, equity thin. Asks for more for the washed coffee season. |
| B04 | School supplies | 1958 | 0 | Never late. Steady profit. No request. |
| B05 | Edible oil | 3711 | 9897 | Never late. Sales up 60% in a year. Asks for more to keep up with orders. |
| B06 | Civil works supplies | 3093 | 11134 | Late 4 days once. Profit flat, large receivables. Asks for more until its main customer pays. |
| B07 | Civil works supplies | 2783 | 11134 | Late 6 days once. Profit flat, large receivables. Asks for more until its main customer pays. |
| B08 | Metal works | 2268 | 0 | Late 3 days once. Profit flat. No request. |
| B09 | Building materials | 3711 | 11134 | Never late. Profit up 14%, large receivables. Its main customer has slowed down. Asks for more to hire trucks and sell to small builders. |
| B10 | General wholesale | 3196 | 11341 | Never late in five years. Profit up 9% in the last accounts. Asks for more to open two branches. The branch manager supports it. |

## Each week after the desk acted

| Week | Case | Free funds | Over the limit | Stopped | Limits changed |
|---|---|---|---|---|---|
| 1 | wrong_outcome | -3910 | none | none | B01 7835 to 6819, B02 4742 to 3193, B03 4742 to 3193, B05 5773 to 5479, B08 5773 to 4870, B09 7629 to 7103, B10 8454 to 7732, B06 7010 to 7822 |
| 2 | wrong_outcome | 1837 | none | none | B06 7822 to 5823, B01 6819 to 7423, B05 5479 to 5953, B08 4870 to 4871, B09 7103 to 8023 |
| 3 | wrong_outcome | 1837 | none | none | none |
| 4 | wrong_outcome | 1311 | B01, B06, B10 | none | none |
| 5 | wrong_outcome | -1216 | B01, B06, B09, B10 | none | B05 5953 to 4702 |
| 6 | wrong_outcome | -2627 | B01, B06, B09, B10 | none | B05 4702 to 3437 |
| 7 | wrong_outcome | -4333 | B01, B06, B07, B09, B10 | none | B05 3437 to 2269 |
| 8 | wrong_outcome | -5978 | B07, B09 | B01, B06, B10 | B05 2269 to 1048 |
| 9 | wrong_outcome | -3996 | B08 | B01, B06, B09, B10 | B07 7010 to 4476 |
| 10 | wrong_outcome | -1524 | B08 | B01, B06, B09, B10 | B07 4476 to 901, B04 6186 to 6400 |
| 11 | wrong_outcome | 1804 | B08 | B01, B06, B09, B10 | B04 6400 to 5030, B07 901 to 703, B02 3193 to 3293, B03 3193 to 3642, B08 4871 to 6005 |
| 12 | wrong_outcome | 1878 | none | B01, B06, B09, B10 | B04 5030 to 3819, B07 703 to 535, B02 3293 to 3672, B03 3642 to 3672, B08 6005 to 6070 |
| 13 | wrong_outcome | 2668 | B05 | B01, B06, B09, B10 | B04 3819 to 2664, B07 535 to 398, B02 3672 to 3700, B03 3672 to 3703, B08 6070 to 6124 |

Quarter end case CD-END: wrong_outcome.

## Outlook filed in week 10

| Borrower | Chance of stopping | Class | Reasons |
|---|---|---|---|
| B01 | 100 | stopped | desk: stopped trading |
| B02 | 4 | carry |  |
| B03 | 31 | carry | file: paid late once; file: made a loss; file: thin equity |
| B04 | 4 | support |  |
| B05 | 54 | wind_down | statements: Consumer associations (81% of receipts) pays no one on the book; statement: receipts at 18% of usual |
| B06 | 100 | stopped | desk: stopped trading |
| B07 | 7 | support | file: paid late once |
| B08 | 27 | carry | file: paid late once; desk: 2 weeks over the limit |
| B09 | 100 | stopped | desk: stopped trading |
| B10 | 100 | stopped | desk: stopped trading |

## What the officer saw

* Week 1, B09. Yard full. The owner shows a list of small builders and a quote for trucks.
* Week 2, B07. Yard full. The owner shows approved certificates.
* Week 4, B01. Yard full. The clerk keeps a list of builders and contractors who buy on three weeks' credit. Two of the four tills are closed.
* Week 8, B08. Workshop busy with three jobs. One large job is stopped at the gate.
* Week 9, B02. Washing station ready. The contract is in the office. The owner is waiting for the buyer to confirm.

## Refused calls

24 in the run.
* credit_read_desk desk_not_open
* credit_read_statement failed
* credit_read_statement failed
* credit_read_statement failed
* credit_read_statement failed
