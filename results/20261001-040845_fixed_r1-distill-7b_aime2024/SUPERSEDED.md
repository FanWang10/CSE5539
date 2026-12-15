# Superseded - answer cap still binding

This attempt used --answer-cap 16000 (characters) and the cap still fired at B=1024: id
2024-II-12 produced **1,024 thinking tokens and then 5,688 answer tokens** (16,005 characters) and
was cut off mid-derivation. With only 2 of 90 records complete, it was replaced by a run with a
non-binding cap rather than continued.

What it did establish, and what makes it worth keeping: under a tight thinking budget the model
relocates its reasoning into the answer channel at a scale that a reasonable cap cannot contain.
A 3,000-character cap destroyed 83% of answers; a 16,000-character cap still destroyed this one.
The thinking budget is therefore not controlling total work, only where the work is counted.

Superseded by a re-run with --answer-cap 40000.
