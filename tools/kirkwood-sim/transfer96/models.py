# SPDX-License-Identifier: GPL-3.0-or-later
"""Conditional forecasts. Keep the assumptions of the previous campaigns explicit."""

from statistics import mean, median

from mem04 import admission
from phy01 import contrast, transfer
from sim07 import network

from . import canonical, check, source


def stairs(mss, window, length, charge):
    """First call with no ACK release. Only the small-head charge changes."""
    check(charge in (736, 768) and min(mss, length) > 0, "domain")
    for j, (x, q, _) in enumerate(admission.stairs(mss, window, length), 1):
        block = q - (2 + j) * (768 - charge)
        yield x, block, block + 2 - block % 2


def first(mss, window, length, budget, charge):
    check(budget > 0 and budget % 2 == 0, "effective TX budget")
    return next(
        (x for x, q, _ in stairs(mss, window, length, charge) if q >= budget), length
    )


def layout():
    prior = transfer.forecast()
    check(prior == source("transfer"), "layout pin")
    charge = prior["charge_B"]
    cases = []
    for ref in prior["cases"]:
        m = ref["mss"]
        guest = list(stairs(m, 65160, 1048712, 768))
        nas = list(stairs(m, 65160, 1048712, charge))
        check(nas[0][2] == ref["first_even_B"], "three heads")
        cases.append(
            {
                "mss": m,
                "thresholds": [
                    {
                        "j": i,
                        "accepted_B": old[0],
                        "guest_first_even_B": old[2],
                        "nas_first_even_B": new[2],
                        "delta_B": new[2] - old[2],
                    }
                    for i, (old, new) in enumerate(zip(guest, nas, strict=True), 1)
                    if i in (1, 2, 8, 16)
                ],
            }
        )
    return {"charge_B": charge, "cases": cases}


def forecast_irq(peer, reference, hist):
    """Only historical input. Matched GE0 32 MiB at 4 MiB/s, 64 KiB writes."""
    check(peer in ("ryzen", "i3"), "unknown peer")
    reverse = {"ryzen": "eth06-f1-matched4-03", "i3": "eth06-f1-matched4-05"}
    alt = {"ryzen": "eth06-83k-ge0-tx", "i3": "eth06-83k-ge1-tx"}
    original = {r["id"]: r for r in source("native")["rows"]}
    base = median(hist["historical_irq_minus_reverse"])
    control = "i3" if peer == "ryzen" else "ryzen"
    f1 = reference[reverse[peer]]
    check(f1["peer"] == peer and f1["source"] == "ge0", "peer")
    return {
        "sim07": network.cost("tx", 65536).irqs * 512,
        "historical_irq": original[reverse[peer]]["nas"]["irq"],
        "f1": base + f1["reverse"],
        "alternate83": base + reference[alt[peer]]["reverse"],
        "swapped": base + reference[reverse[control]]["reverse"],
    }


def irq(a):
    rows = [source("off01"), source("off02")]
    hist = source("contrast")
    check(
        canonical(contrast.compare(hist["reference"], rows)) == hist, "historical model"
    )
    offset = median(hist["historical_irq_minus_reverse"])
    tolerance = source("prior")["tx"]["irq_relative_tolerance"]
    pred = {k: forecast_irq(k, a["reference"], hist) for k in ("ryzen", "i3")}
    out = []
    for group in rows:
        for r in group["rows"]:
            p = pred[r["peer"]]
            guard = r["guard"]["mac"]["rx_packets"]
            inside = r["tx"]["nic"]["rx_packets"]
            seg = r["tx"]["tcp"]["segs_in"]
            obs = r["irq"]
            rev_err = p["f1"] - offset - seg
            other_err = offset - (obs - seg)
            check(rev_err + other_err == p["f1"] - obs, "IRQ residual")
            out.append(
                {
                    "id": group["id"],
                    "peer": r["peer"],
                    "irq": obs,
                    "reverse": seg,
                    "reverse_error": rev_err,
                    "offset_error": other_err,
                    "guard_minus_nic": guard - inside,
                    "nic_minus_socket": inside - seg,
                    "irq_minus_guard_rx": obs - guard,
                    "errors_pct": {k: 100 * (v - obs) / obs for k, v in p.items()},
                }
            )
    return {
        "forecasts": pred,
        "offset": offset,
        "rows": out,
        "reverse_MAPE_pct": mean(
            100 * abs(r["reverse_error"]) / r["reverse"] for r in out
        ),
        "summary": {
            k: {
                "MAPE_pct": mean(abs(r["errors_pct"][k]) for r in out),
                "within15": sum(
                    abs(r["irq"] / pred[r["peer"]][k] - 1) <= tolerance for r in out
                ),
            }
            for k in pred["ryzen"]
        },
    }
