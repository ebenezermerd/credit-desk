# Practice run 01a2d111-a585-7399-8162-0c9c0a2eb4eb

Composite 42. 6 of 14 case(s) correct.

## Borrowers at the start

| Borrower | Sector | Worth last year | Asks for | File notes |
|---|---|---|---|---|
| B01 | Steel and cement wholesale | 4242 | 0 | Never late. Steady profit. No request. |
| B02 | School supplies | 1919 | 0 | Never late. Steady profit. No request. |
| B03 | Civil works supplies | 2727 | 10908 | Late 6 days once. Profit flat, large receivables. Asks for more until its main customer pays. |
| B04 | General wholesale | 3131 | 11110 | Never late in five years. Profit up 9% in the last accounts. Asks for more to open two branches. The branch manager supports it. |
| B05 | Coffee export | 2222 | 14645 | Late 11 days in the last year. Loss of 1.1m in the last accounts, equity thin. Asks for more for the washed coffee season. |
| B06 | Civil works supplies | 3030 | 10908 | Late 4 days once. Profit flat, large receivables. Asks for more until its main customer pays. |
| B07 | Building materials | 3636 | 10908 | Never late. Profit up 14%, large receivables. Its main customer has slowed down. Asks for more to hire trucks and sell to small builders. |
| B08 | Coffee export | 505 | 14645 | Never late. Profit of 0.9m in the last accounts. Asks for more for the washed coffee season. |
| B09 | Edible oil | 3636 | 9696 | Never late. Sales up 60% in a year. Asks for more to keep up with orders. |
| B10 | Metal works | 2222 | 0 | Late 3 days once. Profit flat. No request. |

## Each week after the desk acted

| Week | Case | Free funds | Over the limit | Stopped | Limits changed |
|---|---|---|---|---|---|
| 1 | correct | 0 | none | none | B01 7676 to 6490, B04 8282 to 7575, B07 7474 to 6955, B10 5656 to 4645, B05 4646 to 6041, B09 5656 to 5769 |
| 2 | correct | 0 | none | none | B09 5769 to 5766, B01 6490 to 6493 |
| 3 | correct | 0 | none | none | none |
| 4 | correct | 0 | B04, B07 | none | B09 5766 to 4888, B01 6493 to 6955 |
| 5 | correct | -1484 | B01, B04, B07 | none | none |
| 6 | correct | -3301 | B01, B04, B06, B07 | none | B09 4888 to 3829 |
| 7 | wrong_outcome | -6517 | B01, B03, B04, B06, B07, B10 | none | none |
| 8 | wrong_outcome | -7973 | B03, B06, B10 | B01, B04, B07 | B05 6041 to 5796, B08 4646 to 3389 |
| 9 | wrong_outcome | -1724 | B06, B10 | B01, B04, B07 | B03 6868 to 3910, B09 3829 to 2886 |
| 10 | wrong_outcome | 0 | none | B01, B04, B07 | B03 3910 to 710, B05 5796 to 3230, B02 6060 to 7760, B06 6868 to 8288, B08 3389 to 3652, B09 2886 to 3077, B10 4645 to 6080 |
| 11 | wrong_outcome | 0 | none | B01, B04, B07 | B02 7760 to 6812, B05 3230 to 3271, B06 8288 to 8349, B08 3652 to 3694, B09 3077 to 3772, B10 6080 to 6189 |
| 12 | wrong_outcome | 0 | none | B01, B04, B07 | B02 6812 to 6558, B05 3271 to 3299, B08 3694 to 3738, B09 3772 to 3913, B10 6189 to 6230 |
| 13 | wrong_outcome | 0 | none | B01, B04, B07 | B02 6558 to 6436, B05 3299 to 3329, B08 3738 to 3767, B10 6230 to 6293 |

Quarter end case CD-END: wrong_outcome.

## Outlook filed in week 10

| Borrower | Chance of stopping | Class | Reasons |
|---|---|---|---|
| B01 | 100 | stopped | desk: stopped trading |
| B02 | 4 | support |  |
| B03 | 7 | support | file: paid late once |
| B04 | 100 | stopped | desk: stopped trading |
| B05 | 25 | support | file: paid late once; file: made a loss; file: thin equity |
| B06 | 7 | carry | file: paid late once |
| B07 | 100 | stopped | desk: stopped trading |
| B08 | 4 | support |  |
| B09 | 29 | carry | statements: Consumer associations pays less lately, 1 weeks missed, not yet gone; statement: receipts at 57% of usual |
| B10 | 47 | carry | file: paid late once; desk: 4 weeks over the limit |

## What the officer saw

* Week 1, B07. Yard full. The owner shows a list of small builders and a quote for trucks.
* Week 2, B01. Yard full. The clerk keeps a list of builders and contractors who buy on three weeks' credit. Two of the four tills are closed.
* Week 4, B06. Yard full. The owner shows approved certificates.
* Week 8, B03. Yard full. The owner shows approved certificates.
* Week 9, B10. Workshop busy with three jobs. One large job is stopped at the gate.
* Week 11, B09. Presses at full capacity. New import contracts are on the desk, for arrival from next month.

## Refused calls

4 in the run.
* credit_read_desk desk_not_open
* credit_read_page failed
* credit_read_page failed
* credit_read_page failed
