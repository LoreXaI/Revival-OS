# SPDX-License-Identifier: GPL-3.0-or-later
"""Reconcile both platforms while keeping timing separate."""
import json
from pathlib import Path
import sys

if not __debug__ or len(sys.argv) != 3:
    raise SystemExit('compare.py HOST_JSON ARM_JSON')


def split(path):
    cases = json.loads(Path(path).read_bytes())
    times = {}
    for name, case in cases.items():
        end = case.pop('elapsed_ns')
        assert end < case['original_deadline_ns'] and case['admitted'] is False
        times[name] = dict(elapsed_ns=end, observations=[])
        last = 0
        for obs in case['observations']:
            veto, ts = obs.pop('veto_ns'), obs.pop('observed_ns')
            if veto is not None:
                assert last <= veto <= ts
            assert last <= ts <= end
            times[name]['observations'].append(dict(veto_ns=veto, observed_ns=ts))
            last = ts
    return cases, times


cases, host = split(sys.argv[1])
other, arm = split(sys.argv[2])
assert cases == other and len(cases) == 22
print(json.dumps(dict(schema='standby-recheck-fixture-v1', cases=cases,
                      times_ns=dict(host=host, qemu_user_arm926=arm),
                      authorizes_load=False, fit_allowed=False,
                      equivalent=False, runner_change=False), indent=2, sort_keys=True))
