"""SIM-07B. Guest-only capacity estimate. No path to validation outcomes."""
import json
from hashlib import sha256
from pathlib import Path
from sim07.score import PUBLIC


def utilization(delta):
    if len(delta)!=8 or any(type(x) is not int or x<0 for x in delta) or not sum(delta):
        raise ValueError('invalid single CPU tick deltas')
    return 1 - (delta[3]+delta[4])/sum(delta)


def forecast(cap, background, solo, read_mib):
    """Use only the first idle pre-period and this pre-GET MD-only period."""
    if cap not in (8,16,32) or len(read_mib)!=2 or min(read_mib)<=0:
        raise ValueError('MD controls missing')
    b = utilization(background)
    if b>=1:
        raise ValueError('no idle capacity')
    delta_busy_s = (utilization(solo)-b)*sum(solo)/100
    logical = sum(read_mib)/2
    cost = max(0,delta_busy_s/logical)
    return dict(background=b, solo_mib=logical, net_busy_s=delta_busy_s,
                cpu_s_per_mib=cost, standalone_ratio=(1-utilization(solo))/(1-b),
                ratio=max(0,1-cost*cap/(1-b)))


def plan():
    raw = (PUBLIC/'predictions.json').read_bytes()
    if sha256(raw).hexdigest() != '3e6deda3e181142c95801e6f3e5f508fef39faf4a724eb993dde8d2d598f0885':
        raise ValueError('wrong SIM-07 prior')
    p = json.loads(raw)['ram']['prediction']
    old = p['1-check'][0]/p['1-idle'][0]
    return dict(session='sim07b-arm926-b05', schema='sim07b-pre-v1',
        function_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        source='P4 ARM926 tmpfs noswap, encrypted GET 49 MiB, 1 MiB QD1 x49, RAID1 separate',
        cap_KiB_s=[None,8192,32768,16384,None], pre_s=5, fit_allowed=False,
        estimate='MD CPU per MiB from pre-GET busy above first idle pre-period, normalized by mean member progress. 100 ticks/s. Ratio to first idle GET. No per-GET counters in predictor.',
        criteria=dict(max_abs_error_ratio=.05, max_idle_rate_drift=.05, pauses_ge500ms=0,
                      strict_order_MiB_s=[8,16,32], min_busy_pct_idle_GET=90),
        old_ratio_32=old, comparison_linear_only={str(k):1-(1-old)*k/32 for k in (8,16,32)},
        decision='Report errors at all three caps. Require smaller MAE than linear comparator and each ratio within 0.05, no idle drift above 5%, correct order. Continuity separate. No refit.',
        secondary='Last idle and mean idle sensitivity only. Clock edges and concurrent MD progress descriptive. Missing MD-only coverage or stalled members invalidate forecast. One cluster, guest costs only.')


if __name__ == '__main__':
    print(json.dumps(plan(),indent=2,sort_keys=True))
