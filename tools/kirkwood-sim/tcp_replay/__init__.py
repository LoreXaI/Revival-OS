# SPDX-License-Identifier: GPL-3.0-or-later
"""First nonblocking write on the MEM-04B guest. No fitting or acquisition."""

from mem04 import admission
from mem04b import gate


def predict(mss, window, budget, size, delay_us=0):
    """Effective SO_SNDBUF, initial max_window, bytes requested, ACK hold in µs."""
    if any(type(x) is not int for x in (mss, window, budget, size, delay_us)):
        raise ValueError("integer inputs only")
    if min(mss, budget, size) <= 0 or budget % 2 or delay_us < 0 or window < 22 * mss:
        raise ValueError("invalid guest geometry or effective budget")
    case = {
        "mss": mss,
        "window": window,
        "arm": str(budget),
        "size": size,
        "delay_us": delay_us,
    }
    return {
        "static_B": admission.predict(mss, window, size, budget),
        "dynamic_B": gate.predict(case, corrected=True),
    }
