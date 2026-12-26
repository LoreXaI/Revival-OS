# SPDX-License-Identifier: GPL-3.0-or-later
"""One physical reserve, unit predictions for 64 KiB writes, plus a two-port sensitivity sweep."""
from itertools import product
import json
from eth06 import ports, geometry

HORIZON = 125_000_000
SEED = 83
WRITE = 65536
MSS = 1448
DIRECTIONS = ('tx','rx')


def scenario(pair, rate, jitter):
    flows = tuple((d, rate) if d != '-' else ('idle', 0) for d in pair)
    profile = ports.Profile(burst_B=WRITE, jitter_ns=jitter, mss_B=MSS)
    result = ports.simulate(flows, SEED, profile, HORIZON)
    output = {}
    for key, record in result['ports'].items():
        if record['direction'] == 'idle':
            continue
        data = record['drained']
        ports.require(data['lost_B'] == 0 and data['delivered_B'] == record['offered_B'], 'loss')
        ports.require(data['segments'] == record['offered_B']//WRITE*geometry.hypothesis(WRITE,MSS)['segments'], 'geometry')
        output[key] = {k:data[k] for k in ('irq','segments','delivered_B','tx_skb','data_p95_ns','poll_p95_ns','stops')}
    return dict(flow=pair, rate_per_active_MiB_s=rate, jitter_ns=jitter,
                cpu_busy_ns=result['drained']['cpu_busy_ns'], irq=result['irq_entries'],
                dma_wait_ns=result['bus_wait_ns'], drain_ns=result['drain_ns'], ports=output)


def forecast():
    singles = [(d,'-') for d in DIRECTIONS]+[('-',d) for d in DIRECTIONS]
    scenarios = singles + list(product(DIRECTIONS,repeat=2))
    reserve = {}
    for mib in (16,32):
        amount = mib*ports.MIB
        reserve[mib] = dict(continuous=geometry.hypothesis(amount,MSS)['segments'],
                            burst=amount//WRITE*geometry.hypothesis(WRITE,MSS)['segments'])
    return dict(version='eth06-f4-r-83', reserve='ETH06-F4-R', origin='simulated',
                clock='simulation ns', horizon_ns=HORIZON, seed=SEED, MSS_B=MSS, write_B=WRITE,
                fit_allowed=False, promotion=False,
                eligibility='First designated ETH06-F4-R session only, H3 native TCP, both interfaces. Sender MSS 1448 at both edges, exact TCP byte deltas, complete fixed-size verified payload per flow, matching guard and release. No selection from previous sessions or imputation.',
                metric='Original data segments per sender = delta data_segs_out minus delta total_retrans. Report signed, absolute and relative errors for each model, ties allowed. No rank from unequal loads. CPU, IRQ, bus and p95 are sensitivity only.',
                expected_original_segments_by_flow_MiB=reserve,
                unknown=['unpaced capacity','retransmissions','ACK timing','physical queue delay','cost of background services'],
                simulations=[scenario(pair, rate, jitter) for pair in scenarios for rate in (2,4,8) for jitter in (0,1_000_000)])


if __name__ == '__main__':
    print(json.dumps(forecast(),sort_keys=True,separators=(',',':')))
