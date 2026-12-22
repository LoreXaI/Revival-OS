# SPDX-License-Identifier: GPL-3.0-or-later
"""Read only published aggregates. No calibration or physical per-service attribution."""
import json
from pathlib import Path
import statistics
import sys


def estimate(measurement, simulation, bench):
    shares = simulation['profiles']['standby']['guest_share_pct']
    total = measurement['cpu_pct'] * 10
    proxy = (shares['tls'] + shares['web']) / 100
    baseline = bench['variants']['base']
    scenarios = []
    for fraction in (0.25, proxy, 0.75):
        # Assume this entire fraction follows the autonomous loop and that
        # CPU time equals work duration. r = w / (2 + w) -> w = 2r/(1-r).
        r = (total / 1000) * fraction
        w = 2 * r / (1 - r)
        for case, values in bench['variants'].items():
            ratio = statistics.mean(values['cpu_ticks']) / statistics.mean(baseline['cpu_ticks'])
            work = w * ratio
            for delay in (1, 2, 5, 15):
                period = delay + work
                cost = 1000 * work / period
                scenarios.append(dict(sleep_s=delay, variant=case, assumed_share=round(fraction, 6),
                                      relative_cycle_cost=round(ratio, 6),
                                      preserves_sleep_limit=delay <= 2,
                                      cycle_s=round(period, 6),
                                      tasks_s=round(statistics.mean(values['processes']) / period, 4),
                                      cpu_ms_s=round(cost, 4),
                                      saving_vs_base_2s_ms_s=round(1000 * r - cost, 4)))
    return dict(schema='web-sensitivity-v1', fit_allowed=False, service_measured=False,
                measured_whole_host_ms_s=total, guest_share=round(proxy, 6), scenarios=scenarios)


if __name__ == '__main__':
    root, guest = map(Path, sys.argv[1:])
    data = estimate(*(json.loads(p.read_text()) for p in (root/'idle-h3-v1/measurement.json',
                    root/'idle-census-v1/simulation.json', guest)))
    print(json.dumps(data, sort_keys=True, indent=2))
