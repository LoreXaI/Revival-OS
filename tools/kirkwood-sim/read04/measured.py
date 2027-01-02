# SPDX-License-Identifier: GPL-3.0-or-later
"""Preserve READ-03 as ordered end-to-end reader clocks, not device service times."""
import json
from itertools import accumulate
from pathlib import Path
from .first import LOCAL, PINS, profile, require, sha, timing

ROOT = Path(__file__).resolve().parents[3] / 'wiki/docs/testing/evidence/raid1-read-04/v1'


def extract(evidence, lab):
    raw = (evidence / LOCAL).read_bytes()
    require(sha(raw) == PINS[LOCAL], 'unexpected physical-v1')
    out = []
    for case in json.loads(raw):
        for i, row in enumerate(case['rows'], 1):
            name = f'reader-{i}-cold.json'
            data = (lab / 'raid1-read-03/b-phy' / case['lot'] / name).read_bytes()
            require(sha(data) == case['raw_sha256'][name], 'reader identity')
            trace = json.loads(data)
            require(timing(trace)['total_ms'] == row['elapsed_ns']/1e6, 'reader duration')
            out.append(dict(lot=case['lot'], position=i, profile=profile(row),
                            sha256=sha(data), step_ns=trace['step_ns'], counters=row))
    return out


class Clock:
    """1 MiB knots. Linear interpolation is a counterfactual within each MiB."""
    def __init__(self, trace):
        self.steps = trace['step_ns']
        self.edges = list(accumulate(self.steps, initial=0))

    def at(self, kib):
        i, frac = divmod(kib, 1024)
        if i >= len(self.steps):  # final unused tail only
            return self.edges[-1] + (kib-1024*len(self.steps))*self.steps[-1]//1024
        return self.edges[i] + frac*self.steps[i]//1024


def load(root=ROOT):
    refs = json.loads((root / 'first.json').read_bytes())
    traces = json.loads((root / 'traces.json').read_bytes())
    pairs = [(lot['lot'], i, row) for lot in refs['current']
             for i, row in enumerate(lot['rows'], 1)]
    require(len(traces) == len(pairs) == 14, 'missing dose')
    for trace, (lot, i, row) in zip(traces, pairs):
        name = f'raid1-read-03/b-phy/{lot}/reader-{i}-cold.json'
        require((lot, i, row['profile'], refs['private_sha256'][name]) ==
                tuple(trace[k] for k in ('lot','position','profile','sha256')), 'trace binding')
        counters = trace['counters']
        require(profile(counters) == row['profile'] and
                counters['members']['rd0'][0] == row['rd0_reads'] and
                counters['members']['rd0'][2] == row['rd0_sectors'] and
                counters['members']['rd1'][0] == row['rd1_reads'] and
                abs(264*counters['read_cpu_ms_MiB']-row['reader_cpu_ms']) < 1e-5,
                'device counters')
        steps = trace['step_ns']
        require(len(steps) == 264 and min(steps) > 0 and sum(steps)/1e6 == row['total_ms']
                and steps[0]/1e6 == row['first_ms'] and max(steps[1:])/1e6 == row['rest_max_ms']
                and sorted(steps[1:])[260]/1e6 == row['rest_p99_ms'], 'timeline')
    return traces


def budgets(traces):
    # Observed time available to a hypothetical preparation started 1, 2 or 4 MiB
    # before each logical boundary. No interpolation, no pooling across lots.
    result = []
    for t in traces:
        c = Clock(t)
        x = dict(lot=t['lot'], position=t['position'], profile=t['profile'])
        for lead in (1, 2, 4):
            spans = sorted(c.edges[b]-c.edges[b-lead] for b in range(24,264,4))
            x[str(lead)] = dict(n=len(spans), minimum_ms=spans[0]/1e6,
                                median_ms=(spans[29]+spans[30])/2e6,
                                cover_10ms=sum(v>=10**7 for v in spans))
        result.append(x)
    return result


if __name__ == '__main__':
    import sys
    print(json.dumps(extract(*map(Path,sys.argv[1:])), separators=(',',':')))
