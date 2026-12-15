#!/usr/bin/env python3
"""Answer extraction and grading for all benchmark tasks.

Deliberately conservative: this does *not* attempt general symbolic equivalence with a
CAS. Known limitation, to be stated in the paper: an answer that is mathematically
equivalent but written differently can be marked wrong, which understates accuracy on
exactly the harder problems.

Supports the formats our datasets actually use:
  * ``\\boxed{...}`` with nested braces
  * ``#### <answer>`` (GSM8K family)
  * bare integers (AMC/AIME answer fields)
  * boolean answers for StrategyQA
"""

from __future__ import annotations

import re
from fractions import Fraction

BOXED = re.compile(r"\\boxed\s*\{")
HASH = re.compile(r"####\s*([^\n]+)")
NUMBER = re.compile(r"-?\d+(?:\.\d+)?")
BOOL = re.compile(r"\b(true|false|yes|no)\b", re.IGNORECASE)


def extract_boxed(text: str):
    """Read the last complete ``\\boxed{...}``, matching nested braces."""
    answers = []
    for match in BOXED.finditer(text):
        depth = 1
        for i in range(match.end(), len(text)):
            if text[i] == "{":
                depth += 1
            elif text[i] == "}":
                depth -= 1
            if depth == 0:
                answers.append((match.start(), text[match.end():i]))
                break
    return max(answers, key=lambda item: item[0])[1].strip() if answers else None


def extract_answer(text: str, dataset: str = "math"):
    """Best available final answer from a completion.

    Order matters: an explicit boxed or ``####`` answer is a deliberate statement of
    the final answer and beats a trailing number. Boolean tasks are handled before the
    numeric fallback, because yes/no answers carry no digits and would otherwise
    extract as ``None`` and be scored wrong.
    """
    if not text:
        return None
    boxed = extract_boxed(text)
    if boxed:
        return boxed
    hashed = HASH.search(text)
    if hashed:
        return hashed.group(1).strip()
    if dataset == "strategyqa":
        matches = BOOL.findall(text)
        return matches[-1] if matches else None
    tail = text.strip()
    numbers = NUMBER.findall(tail[-200:])
    if numbers:
        return numbers[-1]
    return None


def normalize(text: str) -> str:
    if text is None:
        return ""
    text = str(text).strip().strip("$")
    # Drop text-mode wrappers entirely, keeping their contents: \text{east} -> {east} -> east.
    # Without this, a correct word answer wrapped in \text{} is graded wrong.
    text = re.sub(r"\\(?:text|mathrm|mbox|operatorname)\s*\{([^{}]*)\}", r"\1", text)
    for token in (r"\left", r"\right", r"\,", r"\!", r"\;", r"\ ", r"\quad", r"\qquad"):
        text = text.replace(token, " ")
    text = text.replace(r"\dfrac", r"\frac").replace(r"\tfrac", r"\frac")
    text = re.sub(r"\s+", "", text)
    # Degree marks are units, not part of the value: MATH500 keys write 90^\circ while the model
    # often boxes 90, and those were graded wrong until 2026-11-24. Same rule as the reference
    # MATH grader (Hendrycks et al. strip ^\circ and ^{\circ}), plus the unicode sign, \degree and
    # a trailing "degrees" (from \text{ degrees}, already unwrapped above).
    text = re.sub(r"\^\{?\\circ\}?", "", text)
    text = text.replace("°", "").replace(r"\degree", "")
    text = re.sub(r"(?<=[0-9}])degrees?$", "", text)
    # A set denoted by a leading "x \in" (or similar) is the same answer as the set alone.
    # The model commonly writes [-2,7] where the key writes x \in [-2,7]; those are the same
    # set and should match. This is representation, not a different answer.
    text = re.sub(r"^[a-z]\\in", "", text)
    text = re.sub(r"^[a-z]=", "", text)
    text = re.sub(r"\\frac([0-9])([0-9])", r"\\frac{\1}{\2}", text)
    # Braces left over from removed wrappers, or wrapping a bare word, carry no meaning.
    # Decimal digits are preserved because 204_5 denotes a base and is not equivalent to 2045.
    if re.fullmatch(r"\{[A-Za-z]+\}", text):
        text = text[1:-1]
    return text


def rational(text: str):
    match = re.fullmatch(r"\\frac\{([+-]?\d+)\}\{([+-]?\d+)\}", text)
    if match and int(match[2]) != 0:
        return Fraction(int(match[1]), int(match[2]))
    if re.fullmatch(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:/[+-]?\d+)?", text):
        try:
            return Fraction(text)
        except (ValueError, ZeroDivisionError):
            return None
    return None


def _numeric_equal(left: str, right: str, tolerance=1e-6) -> bool:
    try:
        a, b = float(left.replace(",", "")), float(right.replace(",", ""))
    except ValueError:
        return False
    if a == b:
        return True
    return abs(a - b) <= tolerance * max(1.0, abs(a), abs(b))


def grade_boolean(prediction, gold) -> bool:
    """StrategyQA: the model may answer with yes/no or true/false."""
    if not prediction:
        return False
    match = BOOL.search(str(prediction))
    if not match:
        return False
    pred = match.group(1).lower() in ("true", "yes")
    truth = str(gold).strip().lower() in ("true", "yes")
    return pred == truth


def grade(prediction, gold, dataset: str = "math") -> bool:
    """Grade one prediction. ``dataset`` selects the answer convention."""
    if prediction is None or gold is None:
        return False

    if dataset == "strategyqa":
        return grade_boolean(prediction, gold)

    left, right = normalize(prediction), normalize(gold)
    if dataset in ("gsm8k", "gsm8k_platinum"):
        left, right = left.replace(",", ""), right.replace(",", "")

    if left == right:
        return True

    # Numeric comparison covers AMC/AIME integer answers and decimal forms.
    if _numeric_equal(left, right):
        return True

    try:
        a, b = rational(left), rational(right)
        if a is not None and b is not None and a == b:
            return True
    except (ValueError, ZeroDivisionError):
        pass
    return False


def majority_answer(predictions: list):
    """Most common normalized answer, with its vote share."""
    counts = {}
    for prediction in predictions:
        if prediction is None:
            continue
        key = normalize(prediction)
        counts[key] = counts.get(key, 0) + 1
    if not counts:
        return None, 0.0
    best = max(counts, key=lambda k: counts[k])
    return best, counts[best] / len(predictions)


# A self-estimated thinking budget, as asked for by the `selfbudget` mode. The model is told to
# emit the number inside <budget></budget> before solving, following SelfBudgeter
# (arXiv:2505.11274, Findings of ACL 2026), whose prompt template this mirrors so that the
# comparison against their trained model is as close as an untrained run can be.
_BUDGET_TAG = re.compile(r"<\s*budget\s*>\s*([0-9][0-9,\.]*)\s*k?\s*<\s*/\s*budget\s*>",
                         re.IGNORECASE)
# Fallback phrasings, tried only if the tag is absent. Kept narrow on purpose: a loose pattern
# would match the arithmetic in the solution ("we need 3 tokens...") and turn a parsing artefact
# into a finding. Every match is recorded with the pattern that produced it so the rate of each
# can be reported.
_BUDGET_PHRASES = [
    re.compile(r"(?:need|require|estimate|use|about|approximately|roughly)\s*"
               r"(?:about\s*|roughly\s*|approximately\s*)?([0-9][0-9,]{2,})\s*tokens?", re.I),
    re.compile(r"([0-9][0-9,]{2,})\s*tokens?\s*(?:should|would|will|is|are)\s*(?:be\s*)?"
               r"(?:enough|sufficient|needed|required)", re.I),
]


def parse_budget_prediction(text: str, low: int = 64, high: int = 32768):
    """Extract a self-estimated token budget, or None.

    Returns (value, how) where `how` names the pattern that matched, or (None, reason) when
    nothing plausible was found. The bounds are not cosmetic: without them a model that answers
    "we need 1000000 tokens" or emits a stray year would produce an unbudgetable allocation, and
    a clamp applied silently would hide that the prediction was unusable.
    """
    if not text:
        return None, "empty"
    match = _BUDGET_TAG.search(text)
    how = "tag"
    if not match:
        for index, pattern in enumerate(_BUDGET_PHRASES):
            match = pattern.search(text)
            if match:
                how = f"phrase{index}"
                break
    if not match:
        return None, "no-pattern"
    raw = match.group(1).replace(",", "")
    try:
        value = int(float(raw))
    except ValueError:
        return None, "unparseable"
    # "2k" style: the tag pattern captures the digits and an optional k.
    if re.search(r"k\s*<\s*/\s*budget", match.group(0), re.IGNORECASE):
        value *= 1000
    if value < low:
        return None, f"below-{low}"
    if value > high:
        return None, f"above-{high}"
    return value, how


if __name__ == "__main__":
    cases = [
        (r"so the answer is \boxed{\frac{1}{2}}", r"\frac{1}{2}", "math", True),
        ("#### 36", "36", "gsm8k", True),
        ("The total is 42.", "42", "math", True),
        ("\\boxed{27}", "27.0", "amc23", True),
        (r"\boxed{\frac{2}{4}}", r"\frac{1}{2}", "math", True),  # rational equivalence
        ("Yes, it did.", "True", "strategyqa", True),
        ("No.", "True", "strategyqa", False),
    ]
    for prediction, gold, dataset, expected in cases:
        got = grade(extract_answer(prediction, dataset), gold, dataset)
        flag = "ok  " if got == expected else "FAIL"
        print(f"{flag} {prediction!r:45} gold={gold!r:12} -> {got} (expected {expected})")
