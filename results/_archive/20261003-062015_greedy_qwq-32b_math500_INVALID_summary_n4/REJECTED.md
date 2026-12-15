# REJECTED — do not cite this run

Archived and excluded from every analysis. Kept only as a record of how it misled.

## What it reports

`qwq-32b`, `--mode greedy`, MATH500. A **complete-looking `summary.json` reading n=4 at 100%
accuracy**, with `errors: 0` and `answered=100%`.

Every part of that is technically true of the four records present, and the run is worthless: 26
of the 30 questions were never asked.

## Why it is invalid

This is the run that proved the first fix for the run above did not work.

`ServerDied` was raised on question 336 — correctly. But `ServerDied` subclasses `RuntimeError`,
so the `except Exception` clause that already wrapped every generation **swallowed it**. The inner
handler printed `ERROR ... llama-server is gone after a failed generation` and `continue`d, which
is exactly the behaviour the guard was written to prevent. The arm then finished its loop, wrote a
summary, and reported `ARM COMPLETE` with exit code 0.

So the guard converted a loud failure into a quiet one, and the quiet one was worse: the previous
run at least had 15 real records, whereas this one claimed 100% accuracy on four.

## What replaced it

`run_experiment.py` now re-raises `ServerDied` ahead of the broad handler, at all three call sites
where generations are drawn. Recorded in the commit "Abort an arm when llama-server dies, and make
greedy/fixed resumable".

`--resume` was added at the same time, so an aborted arm can be continued in place: it skips
`(budget, question)` pairs that already produced a real generation, and deliberately does **not**
skip pairs whose record carries an error or zero tokens.

## Guard added

The `except ServerDied: raise` clause, with a comment at each site explaining that `ServerDied` is
a `RuntimeError` and will otherwise be swallowed. This is the second time in this project that a
broad `except Exception` has converted a detectable fault into a plausible number.
