# REJECTED — do not cite this run

Archived and excluded from every analysis. Kept only as a record of how it misled.

## What it reports

`qwq-32b`, `--mode greedy`, 30 stratified MATH500 questions, unbudgeted. The run continued to
completion and would have been summarised as **n=30 at roughly 43% accuracy** — a catastrophic
result for a 32B model, and a believable one, because a large model failing on hard questions is
exactly what a reader expects to see.

## Why it is invalid

`llama-server` **exited with code 1** on the remote host while generating question 16. Its own log
shows nine seconds of normal generation at 60 tok/s immediately before, with no error, no assert
and no OOM message; nothing appears in the Windows Application log at that timestamp.

The runner did not notice. For the remaining fourteen questions it wrote a record per question
with `completion_tokens: 0`, `prediction: null` and `correct: false` — **indistinguishable, in the
summary, from fourteen genuine model failures**. The arm measured the runner's retry behaviour,
not the model.

The fifteen records before the crash are real, but a run cannot be half-cited, and the question
set is no longer the stratified sample.

## What replaced it

Nothing yet. The remote host rebooted during the follow-up attempt and has not returned; see
`taco.local/RTX5090_RUNBOOK.md` §10. `scripts/remote/run_remote_arm.ps1` now exists for when it
does.

## Guard added

`ServerDied` in `scripts/reasoning_client.py` is raised when a generation fails *and* the server is
no longer alive. `run_experiment.py` lets it reach `__main__`, which exits **3 without writing
`summary.json`** — an absent summary is the signal that the arm has no valid aggregate.

Two follow-up attempts found that this guard was itself defeated twice, in the other two
quarantined directories beside this one. Both are written up there.
