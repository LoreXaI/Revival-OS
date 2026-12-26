# SPDX-License-Identifier: GPL-3.0-or-later
"""ETH-06 F3.4. Compare the encrypted relay and the sink by completion rank."""
import json
from pathlib import Path
from statistics import median
import sys

from . import require
from .depth import SHAPE
from .delivery import gaps, margin, pair


def intervals(row):
    # The proxy observes the first byte of a header and records the end
    # after drain(). Neither is a wire timestamp or a decrypted offset.
    frames = row['frames']
    sinks = row['sink']
    require(len(frames) == len(sinks) == 7 and
            sorted(f[0] for f in frames) == sorted(n+80 for n in SHAPE),
            'seven transform sizes')
    require(min(gaps(sinks)) > 0 and sinks[-1] <= row['duration_ns'], 'sink clock')
    previous = 0
    idle, pump, ends, lead = [], [], [], []
    for (_, start, end), sink in zip(frames, sinks):
        require(previous <= start < end <= row['duration_ns'], 'frame clock')
        idle.append(start-previous)
        pump.append(end-start)
        ends.append(end)
        lead.append(sink-end)
        previous=end
    return dict(wait_for_frame_ns=idle, pump_ns=pump, end_gaps_ns=gaps(ends),
                proxy_margin_ns=margin(gaps(ends)), sink_margin_ns=margin(gaps(sinks)),
                sink_minus_end_by_rank_ns=lead, short_tail=frames[-1][0]==SHAPE[-1]+80)


def summarize(rows):
    observed = [intervals(row) for row in rows]
    def positions(k):
        return [median(v[k][i] for v in observed) for i in range(6)]
    return dict(n=len(rows), short_last=sum(v['short_tail'] for v in observed),
                positive_proxy=sum(v['proxy_margin_ns']>0 for v in observed),
                positive_sink=sum(v['sink_margin_ns']>0 for v in observed),
                both_positive=sum(min(v['proxy_margin_ns'],v['sink_margin_ns'])>0
                                  for v in observed),
                median_pump_ns=positions('pump_ns'),
                median_wait_ns=positions('wait_for_frame_ns'))


def replay(folder):
    archive=json.loads((folder/'history.json').read_bytes())
    require(len(archive)==12 and len({a['manifest_sha256'] for a in archive})==12
            and all(len(a['rows'])==5 for a in archive), 'archived cases')
    historical={}
    for arm in ('stock','direct'):
        rows=[r for a in archive if a['arm']==arm for r in a['rows']]
        require(len(rows)==30,'balanced arms')
        historical[arm]=summarize(rows)
    physical=json.loads((folder/'observations.json').read_bytes())
    first,last=physical['runs']
    require(first['manifest_sha256']==last['prior_sha256'] and
            first['no_get_sha256']==last['no_get_sha256'] and
            all(r['id']==receipt['id'] and receipt['verified_release'] and
                receipt['standby_admitted'] and receipt['digest_after_release']
                for r,receipt in zip(physical['rows'],physical['runs'],strict=True)),
            'session chain')
    result=pair(physical['rows'])
    return dict(historical=historical, comparison=result,
                proxy=[intervals(r) for r in physical['rows']], fit_allowed=False)


if __name__=='__main__':
    print(json.dumps(replay(Path(sys.argv[1])),indent=2,sort_keys=True))
