# SPDX-License-Identifier: GPL-3.0-or-later
"""Conditional limits for a future SIM-08 recalibration. No implicit fit."""
from .. import DATA, check, dump, read


def capacity(cost, saved, rate):
    """Cost is global ms/logical MiB. saved is net and dimensionless."""
    check(cost > 0 and 0 <= saved < 1 and 0 <= rate <= 1000 / cost)
    new = cost * (1 - saved)
    return dict(net_fraction=saved, cost_ms_MiB=new, cpu_ceiling_MiB_s=1000/new,
                held_MiB_s=rate, released_core_pp=rate*(cost-new)/10)


def scenarios():
    base = read(DATA/"profile.json")["measured"]["full"]
    cost = base["global_ms_per_logical_MiB"]
    return [capacity(cost, pct/100, rate) for rate in (8, 16, 24, 32, 35.976342)
            for pct in range(0, 26, 5)]


if __name__ == "__main__":
    print(dump(scenarios()), end="")
