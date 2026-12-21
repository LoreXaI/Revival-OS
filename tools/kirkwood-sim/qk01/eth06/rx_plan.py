# SPDX-License-Identifier: GPL-3.0-or-later
"""Deterministic prospective ETH-06 R2, from QK01 and without network access."""
from pathlib import Path
import hashlib
import json
from eth06 import geometry

SESSION = 'eth06-f5-rx-r2'
MIB = 1 << 20
MSS = 1448
TOTAL = 32 * MIB
PERIOD = 15_625_000
ORDER = 'ABBAAB'
PIN = 'd3427fa9bba217c711280f900ae254b88cb36d65a36c9785ec048dcac47531b6'
MODELS = ('last', 'first', 'release')


def forecast():
    geometry.require(hashlib.sha256(Path(geometry.__file__).read_bytes()).hexdigest() == PIN,
                     'geometry changed')
    base = geometry.predict('64', 4, 32, MSS)
    geometry.require(base['period_ns'] == PERIOD and base['releases'] == 512, 'cadence')
    arms = {}
    for key, writes in [('A',[49152,16384]), ('B',[16384,49152])]:
        first, last = (geometry.hypothesis(sz, MSS) for sz in writes)
        release = base['per_release']
        geometry.require(sum(writes) == base['release_B'] and
                         first['segments'] + last['segments'] == release['segments'], 'shape')
        arms[key] = dict(writes_B=writes, segments=[first['segments'], last['segments']],
                         predicted_mean_B={k:x['last_B'] for k,x in zip(MODELS,(last,first,release))})
    ranks = {k:arms['B']['predicted_mean_B'][k] - arms['A']['predicted_mean_B'][k] for k in MODELS}
    return dict(schema='eth06-rx-forecast-v1', session_id=SESSION, geometry_sha256=PIN, seed=None,
        fit_allowed=False, live_allowed=False, promotion=False,
        profile='H3 r5 native RAM IPv4 Ryzen to GE0, one fresh socket per row, unchanged guards, MTU 1500',
        payload_B=TOTAL, rate_Bps=4*MIB, mss_B=MSS, releases=512, period_ns=PERIOD, send_calls=1024,
        expected_data_segs_out_minus_total_retrans=512*base['per_release']['segments'],
        arms=arms, mean_B_delta_B_minus_A=ranks,
        rows=[dict(id=f'{SESSION}-{i:02d}',arm=arm) for i,arm in enumerate(ORDER,1)],
        primary='TCP_INFO bytes_retrans / total_retrans per socket conditional on positive total_retrans. Exact integer cross-products, no rounding.',
        decision='Require six valid geometry exposures. At least two of the three adjacent pairs must have positive count in both arms. Every positive row, even unpaired, must match the same model exactly. Require exact B minus A in all informative pairs. Else mixed or insufficient. No replacement.',
        exposure='F1 digest, guards, cleanup, verified TCP direction and socket continuity, full byte counters, endpoint MSS, 512 releases, 1024 send calls, matching write order, both rates within 5%, sender lag <=100 ms, endpoint process fractions <85%. Missing primary masks session. Segment-count residual is a separate prediction, never an exclusion.',
        timing='pair_gap_max_ns = max(second[i] - began[i]) on sender monotonic clock. Includes the first send. Descriptive only.',
        diagnostics='Separate exact predictions: dsack_dups = total_retrans per sender socket, host_loss_probes = total_retrans sender-wide, total_rto = 0. No causal inference or primary filtering.',
        ambiguity='Report integral mixtures over 376/456/1368/1448 B, never unique without restricting the alphabet. No event-level reconstruction.',
        reserve='Retire the whole session at first opening, including stops and zeros. Same boot as development limits independence. Never reuse R1, ETH06-F4-R, K5/K6.',
        unknown=['retrans_frequency','cause','irq','cpu_cost','capacity','GE1','p95'])


if __name__ == '__main__':
    print(json.dumps(forecast(), sort_keys=True, indent=2))
