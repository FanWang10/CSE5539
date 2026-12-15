# SUPERSEDED - answer cap bound at the smallest budgets

This run measured the budget floor under the script's default `--answer-cap 3000`, which fires on
exactly the runs being tested: a tight thinking budget relocates work into the answer channel, so
the smaller the budget the more the cap truncates.

Measured firing rates:

| budget | answer-cap fired |
| --- | --- |
| 128 | **43%** |
| 256 | 20% |
| 384 | 17% |
| 512 | 17% |
| 768 | 23% |

The 128 and 256 rows are therefore not measurements of accuracy under a thinking budget; they are
measurements of answer truncation. This is the same failure mode that invalidated the first AIME
grid (see `docs/BUDGET_CLIFF.md`), reproduced because `budget_floor.py` carried a 3000-character
default while the AIME re-run had been given 40000 by hand.

The default is now 40000. Superseded by a re-run with that value.
