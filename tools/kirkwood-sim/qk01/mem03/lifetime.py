# SPDX-License-Identifier: GPL-3.0-or-later
"""Executable ordering contract for a single proposed deferred P check.

Enumerate interleavings, not instructions. An event stands for a synchronized
publication *after* the corresponding release. No Linux memory ordering claim.
"""
from itertools import permutations
from ram.study import check


def exercise(order, *, inline=False, mismatch=False):
    """Submitter already owns one extra stripe ref. No descriptor on inline CPU."""
    refs = set() if inline else {"submitter", "descriptor"}
    seen = set()
    queued = published = skew = 0
    holds_stripe = True
    failed = False
    result = None
    for event in order:
        check(event in {"return", "callback", "stop", "worker"}, "unknown event")
        if event == "stop":
            failed = True
        elif event == "worker":
            if queued and not published and not failed:
                check(not refs and holds_stripe, "premature CPU read")
                result = int(mismatch)
                published += 1
                holds_stripe = False
        else:
            check(event not in seen, "second completion or stale generation")
            if inline and event == "return":
                check("callback" in seen, "inline callback missing")
            seen.add(event)
            if not inline:
                refs.remove("descriptor" if event == "callback" else "submitter")
            if event == "callback" and refs:
                skew += 1  # A naive callback-only reader could see stale data.
            if len(seen) == 2 and not failed:
                queued += 1
    check(queued <= 1 and published <= queued and (holds_stripe or not refs),
          "double publish or mapping still live")
    return result, holds_stripe, skew


def audit():
    # A worker may already be runnable for another reason. Retry it after wakeup.
    clean = stopped = early = 0
    for inline in (False, True):
        for order in permutations(("return", "callback", "worker")):
            if inline and order.index("return") < order.index("callback"):
                continue
            for mismatch in (False, True):
                result, held, skew = exercise(order+("worker",), inline=inline, mismatch=mismatch)
                check(result == int(mismatch) and not held, "lost completion")
                clean += 1
                early += skew
            for cut in range(4):
                sequence = order[:cut]+("stop",)+order[cut:]+("worker",)
                result, held, _ = exercise(sequence, inline=inline)
                # A stop after successful publication has no retroactive effect.
                done = set(order[:cut]) == set(order) and order[-1] == "worker"
                check(held == (not done) and (result is not None) == done, "stop race")
                stopped += 1
    return dict(clean=clean, stop_orders=stopped, callback_before_last_put=early)


if __name__ == "__main__":
    print(audit())
