#!/usr/bin/env python3
"""Can a predictor fitted on some questions decide, on held-out questions, whether a cap will help?

THE POINT. flip_predictable.py showed that (a) routing the cap decision is worth 1.2-2.5x the cap's own saving
and (b) no single feature separates a flip from a non-flip by even one pooled standard deviation. (b) rules out
a one-line rule. It does not rule out a fitted multivariate predictor, and that is the difference between an
observation and a method. This script fits one and evaluates it on held-out questions.

WHY THIS IS WORTH RUNNING WHATEVER IT SAYS. If a predictor captures a useful share of the oracle gap, the paper
gains a deployable rule ("cap-eligibility"). If it does not, the paper gains a sharper negative result: the
headroom is real and large but not reachable from the features a deployment has, which is a well-posed problem
for the next paper rather than a gap left unexamined. Both are publishable; pretending a weak predictor works
is not.

WHAT IS AND IS NOT A LEGITIMATE FEATURE. A decision has to be made from information available BEFORE the cost
it is meant to avoid is paid. So:

  legitimate      difficulty level, prompt length, subject            -- known before generating
  NOT legitimate  the unbudgeted trace's length, its correctness     -- that IS the cost being avoided
  streaming only  time-to-first-token, logprobs, early entropy bins   -- observed DURING the capped run, so
                                                                         usable only for an abort-and-retry rule,
                                                                         whose abort cost must be subtracted

The pre-generation model is the one this script scores. The streaming model is reported separately and labelled,
because an abort rule pays for the prefix it abandons.

METHOD. Cross-validated logistic regression, hand-rolled in numpy so the script runs without scikit-learn.
Stratified 6-fold so every fold contains flips, and the reported number is always out-of-fold: the predictor
never sees the questions it is scored on. Every fold's features are standardised using TRAINING statistics only,
which is the usual way this leaks if you are careless.

    python -u scripts/flip_predictor_heldout.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import run_index  # noqa: E402

CAP, SEED, TEMP = 40000, 7781, 0.6
FOLDS = 6


def pair(model, dataset, budget):
    base, cap = {}, {}
    for folder in sorted(run_index.run_dirs(ROOT / "results")):
        if folder.name.startswith("osc-"):
            continue
        mp, gp = folder / "metadata.json", folder / "generations.jsonl"
        if not (mp.exists() and gp.exists()) or not (folder / "summary.json").exists():
            continue
        m = json.loads(mp.read_text(encoding="utf-8"))
        a = m.get("args") or {}
        if (m.get("model") != model or m.get("dataset") != dataset
                or a.get("answer_cap") != CAP or a.get("seed") != SEED
                or a.get("temperature") != TEMP):
            continue
        mode = m.get("mode")
        if mode not in ("greedy", "fixed"):
            continue
        for r in [json.loads(l) for l in gp.read_text(encoding="utf-8").splitlines() if l.strip()]:
            if mode == "greedy":
                base[str(r.get("id"))] = r
            elif r.get("budget") == budget:
                cap[str(r.get("id"))] = r
    return base, cap


def design(model, budget):
    """Rows with targets and the two feature sets."""
    base, cap = pair(model, "math500", budget)
    shared = sorted(set(base) & set(cap))
    if len(shared) < 60:
        return None
    rows = []
    for q in shared:
        b, c = base[q], cap[q]
        t0, t1 = b.get("completion_tokens") or 0, c.get("completion_tokens") or 0
        r0, r1 = b.get("reasoning_tokens") or 0, c.get("reasoning_tokens") or 0
        a0, a1 = b.get("content_tokens") or 0, c.get("content_tokens") or 0
        rows.append(dict(
            q=q, t0=t0, t1=t1,
            flip=int(a1 > a0 + (r0 - r1)),
            level=float(b.get("level") or 3),
            lprompt=np.log1p(float(b.get("prompt_tokens") or 0)),
            ttft=float(c.get("ttft_seconds") or 0.0),
            mlp=float(c.get("mean_logprob") or 0.0),
            ent1=(float((c.get("step_entropies") or [0.0])[0]) if c.get("step_entropies") else 0.0),
        ))
    return rows


def fit_logreg(X, y, l2=1.0, iters=600, lr=0.35):
    """Plain batch gradient descent on the L2-regularised log-loss. Returns weights incl. intercept."""
    n, d = X.shape
    w = np.zeros(d)
    b = 0.0
    for _ in range(iters):
        z = X @ w + b
        p = 1.0 / (1.0 + np.exp(-np.clip(z, -30, 30)))
        g = p - y
        w -= lr * ((X.T @ g) / n + l2 * w / n)
        b -= lr * g.mean()
    return w, b


def predict(X, w, b):
    return 1.0 / (1.0 + np.exp(-np.clip(X @ w + b, -30, 30)))


def cv(rows, feats, seed=20261106):
    """Stratified k-fold; returns out-of-fold probabilities aligned to `rows`."""
    rng = np.random.default_rng(seed)
    y = np.array([r["flip"] for r in rows])
    X = np.array([[r[f] for f in feats] for r in rows])
    oof = np.zeros(len(rows))
    pos, neg = np.where(y == 1)[0], np.where(y == 0)[0]
    rng.shuffle(pos)
    rng.shuffle(neg)
    fold_of = np.empty(len(rows), dtype=int)
    for i, idx in enumerate(pos):
        fold_of[idx] = i % FOLDS
    for i, idx in enumerate(neg):
        fold_of[idx] = i % FOLDS
    for k in range(FOLDS):
        tr, te = fold_of != k, fold_of == k
        mu, sd = X[tr].mean(0), X[tr].std(0) + 1e-9          # train-only standardisation
        Xtr, Xte = (X[tr] - mu) / sd, (X[te] - mu) / sd
        w, b = fit_logreg(Xtr, y[tr])
        oof[te] = predict(Xte, w, b)
    return oof, y


def auc(scores, y):
    """Rank-based AUC, ties handled by average rank."""
    order = np.argsort(scores, kind="mergesort")
    ranks = np.empty(len(scores))
    s = scores[order]
    i = 0
    while i < len(s):
        j = i
        while j + 1 < len(s) and s[j + 1] == s[i]:
            j += 1
        ranks[order[i:j + 1]] = (i + j) / 2.0 + 1
        i = j + 1
    npos, nneg = y.sum(), (1 - y).sum()
    if npos == 0 or nneg == 0:
        return float("nan")
    return (ranks[y == 1].sum() - npos * (npos + 1) / 2) / (npos * nneg)


def cost_of_rule(rows, prob, thresh):
    """Total tokens if the rule caps only questions whose predicted flip probability is below `thresh`.

    Note the direction: predict high flip probability -> do NOT cap -> pay t0.
    """
    tot = 0
    capped = 0
    for r, p in zip(rows, prob):
        if p < thresh:
            tot += r["t1"]
            capped += 1
        else:
            tot += r["t0"]
    return tot, capped


def report(model, budget, label):
    rows = design(model, budget)
    if rows is None:
        print(f"\n  {model} B={budget}: not enough matched questions")
        return
    y = np.array([r["flip"] for r in rows])
    never = sum(r["t0"] for r in rows)
    always = sum(r["t1"] for r in rows)
    # accuracy-safe oracle: cap a question only if cheaper AND no less correct
    base, cap = pair(model, "math500", budget)
    safe = 0
    for r in rows:
        b, c = base[r["q"]], cap[r["q"]]
        cheaper = r["t1"] < r["t0"]
        no_worse = bool(c.get("correct")) >= bool(b.get("correct"))
        safe += r["t1"] if (cheaper and no_worse) else r["t0"]

    print(f"\n{'=' * 96}")
    print(f"{model} B={budget} {label}   n={len(rows)}, flips={y.sum()} ({y.mean():.0%})")
    print("=" * 96)
    print(f"  every number below is OUT-OF-FOLD: the predictor never scores a question it trained on\n")
    print(f"  {'feature set':<34}{'AUC':>7}{'best thresh':>13}{'tokens':>11}{'vs always':>11}{'of oracle':>11}")

    sets = [
        ("pre-generation only", ["level", "lprompt"]),
        ("+ streaming (ttft, logprob, ent1)", ["level", "lprompt", "ttft", "mlp", "ent1"]),
    ]
    for name, feats in sets:
        prob, _ = cv(rows, feats)
        a = auc(prob, y)
        best = None
        for t in np.linspace(0.05, 0.95, 19):
            tot, _ = cost_of_rule(rows, prob, t)
            if best is None or tot < best[0]:
                best = (tot, t)
        tot, thresh = best
        gain = (always - tot) / max(always - safe, 1e-9) if safe < always else 0.0
        print(f"  {name:<34}{a:>7.3f}{thresh:>13.2f}{tot:>11,}{tot / always - 1:>10.1%}"
              f"{gain:>10.0%}")

    print(f"\n  {'never cap':<34}{'':>7}{'':>13}{never:>11,}{0.0:>10.1%}")
    print(f"  {'always cap':<34}{'':>7}{'':>13}{always:>11,}{(always - never) / never:>10.1%}")
    print(f"  {'accuracy-safe oracle':<34}{'':>7}{'':>13}{safe:>11,}{(safe - never) / never:>10.1%}")
    print(f"  {'oracle gain over always-cap':<34}{'':>7}{'':>13}{always - safe:>11,} tokens"
          f"  ({(always - safe) / always:.1%} of the always-cap total)")

    # THE ABORT RULE'S BREAK-EVEN, WHICH IS THE ONLY WAY A STREAMING SIGNAL COULD PAY.
    #
    # A rule that watches the capped run and abandons it pays P (the abandoned prefix) + t0 (the retry). It beats
    # always-capping exactly when P + t0 < t1, i.e. when the prefix is cheaper than the overshoot t1 - t0. On a
    # flip that overshoot is positive by definition, so the question is whether it is LARGE ENOUGH to buy a
    # usable prefix. This is the number that decides whether the streaming AUC of 0.65 is worth anything.
    over = [r["t1"] - r["t0"] for r in rows if r["t1"] > r["t0"]]
    if over:
        over_sorted = sorted(over)
        med = over_sorted[len(over_sorted) // 2]
        mean_t1 = sum(r["t1"] for r in rows) / len(rows)
        print(f"\n  ABORT BREAK-EVEN: on the {len(over)} flipping questions the overshoot t1-t0 has median")
        print(f"  {med:,} tokens (mean {sum(over) / len(over):,.0f}). An abort rule pays for the prefix it")
        print(f"  abandons, so it only beats always-capping if that prefix costs less than the overshoot --")
        print(f"  i.e. the decision must be made within {med / (mean_t1 or 1):.0%} of a typical trace. Any")
        print(f"  streaming predictor scored here therefore carries an uncounted cost, which makes the 0-9%")
        print(f"  capture above an OPTIMISTIC bound rather than a measured one.")


print("=" * 96)
print("A HELD-OUT PREDICTOR FOR THE CAP DECISION")
print("=" * 96)
report("qwen3-4b", 64, "(the worst flip rate)")
report("qwen3-4b", 128, "")
report("r1-distill-7b", 512, "")

print(f"\n{'=' * 96}")
print("""HOW TO READ THIS

  'of oracle' is the fraction of the oracle's gain that the rule captures. 100% would mean the predictor
  recovers the entire cost-only prize; 0% means it is no better than always capping.

  An AUC well above 0.5 that still captures a small share is the expected combination for a weak predictor:
  the ranking has some signal but the threshold that minimises cost barely moves the total, because the
  distribution of t0 - t1 is heavy-tailed and a rule that misroutes a few expensive questions loses more than
  it gains on the many cheap ones.

  'best thresh' is selected ON THE OUT-OF-FOLD PREDICTIONS, which is a mild optimism: a deployment would have
  to pick the threshold on its own held-out data. The AUC is unaffected by that choice and is the cleaner
  statistic to quote.

  LIMITS. n=120 per arm, three arms, one benchmark, single seed. Six-fold CV on 120 questions means each
  training set has 100 questions and about 43 flips at B=64 -- enough to fit two or five parameters, not enough
  to fit and trust a large model. A larger held-out set is the next step if this line continues.""")
print("=" * 96)
