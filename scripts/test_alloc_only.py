"""Test the alloc-only accounting without a GPU.

The load-bearing property: when the probe already ran at the allocated budget it is reused as
the single trace, and its tokens must be counted exactly ONCE. The bug worth guarding against
is double-counting a record that already totals a question's cost.
"""


def gen(tokens, reasoning=None, prediction="x", correct=True):
    """A generation record shaped like the real ones."""
    r = reasoning if reasoning is not None else tokens - 50
    return {
        "completion_tokens": tokens,
        "reasoning_tokens": r,
        "content_tokens": tokens - r,
        "seconds": 1.0,
        "prediction": prediction,
        "correct": correct,
        "gold": prediction,
        "error": None,
    }


def run_case(name, probe, budget, alloc_only, new_trace_tokens, expected):
    traces = []
    if alloc_only and not traces and probe.get("budget") == budget:
        record = dict(probe)
    else:
        record = gen(new_trace_tokens) | {"phase": "adaptive", "budget": budget}
    traces.append(record)
    # Mirror run_experiment's charge rule: the probe is only charged separately when it is
    # not already one of the traces.
    charged = [] if (alloc_only and probe in traces) else [probe]
    total = sum(t["completion_tokens"] for t in traces + charged)
    status = "ok  " if total == expected else "FAIL"
    print(f"{status} {name}: traces={len(traces)} extra_charged={len(charged)} total={total} (expected {expected})")
    return total == expected


ok = True
# alloc-only, probe already at the allocated budget -> count the probe once
ok &= run_case("alloc-only, probe==budget", gen(1000) | {"phase": "probe", "budget": 1024},
               1024, True, 1000, 1000)
# alloc-only, probe at a different budget -> new trace, probe charged as overhead
ok &= run_case("alloc-only, probe!=budget", gen(1000) | {"phase": "probe", "budget": 4096},
               1024, True, 800, 1800)
# full arm -> one trace plus the probe
ok &= run_case("full arm", gen(1000) | {"phase": "probe", "budget": 4096},
               1024, False, 800, 1800)

print("\nALL PASS" if ok else "\nSOME FAILED")
