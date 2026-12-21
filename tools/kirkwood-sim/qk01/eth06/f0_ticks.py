"""Offline ETH-06 F0. Input is the public evidence/eth06 directory."""
import hashlib
import json
from pathlib import Path
import sys

PINS = {
    'v1/observer.json': 'fcbd85eeaaa3ca6a133d91a2037d04f8cf6fcf7ec3465f8bd9ffc92645c51283',
    'accounting-v1/census.json': 'a3dfb7a09d40fed41a626351256e9e2db3ac71d8d86256907c8872a0fe58fe0a',
}


def require(condition):
    if not condition:
        raise ValueError('digest, order or accounting mismatch')


def row(r):
    census = 'cpu_ticks' in r
    user, nice, system, idle, wait, irq, soft, steal = r['cpu_ticks' if census else 'ticks']
    worker = r['survivors']['worker'] if census else r['worker_delta']
    # Endpoint worker lies within the wider census on these two verified rows.
    require(worker['user'] + worker['system'] == r['worker_ticks'])
    busy = user + nice + system + irq + soft
    out = dict(user=user, nice=nice, system=system, irq=irq, softirq=soft,
               idle=idle, iowait=wait, steal=steal, busy=busy,
               worker_user=worker['user'], worker_system=worker['system'],
               outside_user_nice=user + nice - worker['user'],
               outside_system=system - worker['system'],
               outside=busy - r['worker_ticks'])
    if census:
        rest = [item for name, item in r['survivors'].items() if name != 'worker']
        u, s = (sum(it[key] for it in rest) for key in ('user', 'system'))
        out.update(other_user=u, other_system=s,
                   residual_user_nice=out['outside_user_nice'] - u,
                   residual_system=out['outside_system'] - s,
                   residual=out['outside'] - u - s)
        require(r['nonworker_includes_observer'] is True and
                (busy, out['outside'], u+s, out['residual']) ==
                tuple(r[k] for k in ('busy_ticks', 'external_estimate_ticks',
                                    'tracked_nonworker_ticks', 'unexplained_estimate_ticks')))
    return out


def reduce(root):
    result = dict(schema='eth06-f0-ticks-v1', hz=100, inputs=PINS,
                  causal=False, fit_allowed=False, timing_eligible=False, sessions={})
    for path, digest in PINS.items():
        data = (Path(root)/path).read_bytes()
        require(hashlib.sha256(data).hexdigest() == digest)
        source = json.loads(data)
        rows = source['rows']
        require(len(rows) == (8 if path.startswith('v1/') else 2))
        pairs = []
        for i in range(0, len(rows), 2):
            a, b = rows[i:i+2]
            dash = 'dashboard' if 'dashboard' in a else 'dashboard_on'
            require({a[dash], b[dash]} == {False, True})
            off, on = map(row, (b, a) if a[dash] else (a, b))
            pairs.append(dict(ids=[a['id'], b['id']], on_first=a[dash],
                              off=off, on=on, on_minus_off={k:on[k]-off[k] for k in off}))
        result['sessions'][path] = pairs
    return result


if __name__ == '__main__':
    print(json.dumps(reduce(sys.argv[1]), indent=2, sort_keys=True))
