# SPDX-License-Identifier: GPL-3.0-or-later
"""Isolated SATA command / EDMA interference sensitivity, never calibrated."""
from collections import Counter
import json
from .edma import Controller, check


def quantile(hist, percent):
    need = (percent * sum(hist.values()) + 99) // 100
    for value, count in sorted(hist.items()):
        need -= count
        if need <= 0:
            return value
    raise ValueError("empty distribution")


def episode(ctrl, count, depth, service_us, wait_us, cmd_us, restart_us):
    """Use the real simulator ring, including drain, for each administrative burst."""
    for tag in range(depth):
        ctrl.issue(0, tag)
    drain = 0
    for tag in range(depth):
        ctrl.now += service_us
        drain += service_us
        ctrl.post(0, tag)
        check(ctrl.irq(), "IRQ not delivered")
    ctrl.verify()
    before = ctrl.stops
    for _ in range(count):
        ctrl.admin(0, "smart")
        ctrl.now += cmd_us
        ctrl.finish_admin(0)
    check(ctrl.stops == before+1, "expected one stop per burst")
    # Account stop and reconfiguration only once. No user I/O during the gap.
    ctrl.now += wait_us + restart_us
    return drain, count*cmd_us + wait_us + restart_us


def simulate(kind, depth, refresh, interleave, idle_us, disable_us, *,
             service_us=1000, cmd_us=1000, restart_us=20, sw_us=10):
    """Equal work, QD fixed. Credit drain to ordinary work, never to IRQ masking."""
    check(1 <= depth <= 31 and 1 <= refresh <= 9, "geometry")
    check(min(idle_us, disable_us, restart_us, sw_us) >= 0 and
          service_us > 0 and cmd_us > 0, "invalid timing")
    c = Controller(kind)
    # Six CPM-only triggers. The seventh may include a guarded SMART refresh.
    bursts = [1]*6 + ([1]*refresh if interleave else [refresh])
    spin = idle_us + disable_us
    base = depth*service_us
    operations = 210_000_000 // service_us
    check(operations > 2*depth*len(bursts), "overlapping episodes")
    local = Counter()
    # Closed loop. At a burst, the QD issuers that completed during the
    # drain wait for admission. Their replacement I/Os see the same added gap.
    for count in bursts:
        drain, gap = episode(c, count, depth, service_us, spin, cmd_us, restart_us)
        local[base] += depth
        local[base + gap] += depth
    c.issue(0, 0)
    c.post(0, 0)
    check(c.irq(), "final IRQ")
    c.verify()
    check(c.stops == c.restarts == len(bursts), "unpaired warm start")
    all_io = local.copy()
    all_io[base] += operations - sum(local.values())
    commands = sum(bursts)
    delay = commands*cmd_us + c.stops*(spin+restart_us)
    masked = spin*c.stops
    def tails(hist):
        return [quantile(hist, p) for p in (95, 99, 100)]
    return dict(controller=kind, qd=depth, at_refresh=refresh, interleave=interleave,
                idle_us=idle_us, disable_us=disable_us, commands=commands, stops=c.stops,
                noop=commands-c.stops, starts=c.restarts, drain_us_each=drain,
                added_us=delay, wait_irq_off_us=masked,
                cpu_proxy_us=masked+commands*sw_us+c.restarts*restart_us,
                wire_bytes_per_pause_1gbe=125*spin, throughput_mib_s=round(
                    operations*0.0625e6/(operations*service_us+delay), 6),
                global_us=tails(all_io), adjacent_us=tails(local))


def grid():
    return dict(schema="sata-admin-v1", physical=False, fit_allowed=False,
                closed_loop=dict(mib_per_request=0.0625, operations=210000, service_us=1000,
                                 admin_us=1000, restart_us=20, submission_cpu_us=10,
                                 reference_mib_s=62.5, first_six_triggers="one CPM each",
                                 tails=["p95","p99","max"]),
                profiles=[simulate(kind, depth, n, inter, a, b)
                          for kind in ("soc", "pcie") for depth in (1, 8, 31)
                          for n in (1, 5, 6, 7, 8, 9) for inter in (False, True)
                          for a, b in ((0, 0), (100, 10), (300, 10), (1000, 100), (14995, 100))])


if __name__ == "__main__":
    print(json.dumps(grid(), sort_keys=True, separators=(",", ":")))
