# SPDX-License-Identifier: GPL-3.0-or-later
"""ALIGN-01. Independent archive controls and synthetic transport sensitivities."""
from hashlib import sha256
from itertools import product
import json
from math import ceil
from pathlib import Path
from statistics import median

from pipeline01.chain import simulate
from sim07.network import cost, MIB, MSS, VARIANTS
from sim07b.ramp import SCHEDULES
from sim09.ethernet import _paired, POLICIES, RX

EVIDENCE = Path(__file__).resolve().parents[3] / 'wiki/docs/testing/evidence'
PINS = {
    'tcp-credit-01/v1/history.json': 'ea4dcf062d5334982b6867a1504a5c6bddf7b0bf13e0de9f35ee7822beccf07e',
    'pipeline-01/v1/replay.json': 'b091c440d29de25a9adad3f73b0cde033ecc964d8942715103a63c5ddeb2695e',
}


def archive():
    records = []
    for name, pin in PINS.items():
        raw = (EVIDENCE / name).read_bytes()
        if sha256(raw).hexdigest() != pin:
            raise ValueError(name)
        records.append(json.loads(raw))
    history, pipeline = records
    if history['fit_allowed'] is not False:
        raise ValueError('historical observations only')
    bdi = []
    for key, row in pipeline['physical']['rows'].items():
        if key.startswith('bdi-'):
            bdi.append([key, row['ops'], sum(row['member_sectors']), row['MiB_s'],
                        row['global_cpu_ms_MiB'], row['p99_ms'], row['proxy_KiB']])
    diag = [[k, r['md_kib'], r['READ_rpc'], r['irq7042'], r['NET_RX'],
             round(r['throughput_Bps']/MIB, 3), r['step_p99_ns']/1e6]
            for k, r in history['NFS_READ_opposite_direction'].items()]
    hr = [[r['profile'], round(r['delivered_MiB_s'], 4), r['frame_ms_MiB'],
           r['p99_ns'], r['excess_ns']]
          for r in history['pacing']['physical']['GE0_RX_COPY_off_256_MiB']]
    dual = {v['port']:round(v['receiver_body_MiB_s'], 4)
            for k, v in history['physical']['ETH06_84a_by_port'].items() if 'tx-dual' in k}
    controls = history['controls']['physical_NAS_TX']
    physical = dict(bdi_cols='case ops member_sectors MiB_s global_ms_MiB p99_ms proxy_KiB',
                    bdi=bdi, diag_cols='case MD_KiB READ IRQ7042 NET_RX MiB_s p99_ms',
                    diag=diag, hr_cols='profile MiB_s frame_ms_MiB p99_ns excess_ns', hr=hr,
                    eth06_dual_individual_MiB_s=dual, sim07c_B2=controls['B2'],
                    sim07c_read47_margin_B=controls['C_READ47']['min_margin'],
                    idle_pct=history['workload']['RC2_idle_pct'])
    return dict(pins=PINS, fit_allowed=False, physical=physical,
                guest_MEM04=history['pacing']['guest_ARM926_MEM04_TX_4MiB']['paused'])


CREDITS = (128, 256, 512, 1024)
GEOMETRIES = ((128, 0), (256, 0), (256, -64))
RAMP = SCHEDULES['rx']


def transport():
    rows = []
    for (rpc, phase), ack, cap in product(GEOMETRIES, (200, 2000, 5000), CREDITS):
        r = simulate(rpc=rpc, phase=phase, ack_us=ack, socket=cap)
        stages = r['mean_stage_KiB']
        rows.append([rpc, phase, ack, cap, r['MiB_s'], r['rest_p99_ms'], r['max_ms'],
                     stages['reply_waiting_socket'], stages['delivered_pending_ack']])
    return dict(cols='rpc_KiB phase_KiB ack_us cap_KiB MiB_s rest_p99_ms max_ms '
                     'mean_waiting_socket_KiB mean_pending_ack_KiB', rows=rows)


def granularity():
    """Shorter transport cells, same grant boundaries and READ calls."""
    rows = []
    for cell, ack in product((16, 32), (200, 2000, 5000)):
        rate = [simulate(rpc=256, phase=-64, socket=cap, cell=cell, ack_us=ack)['MiB_s']
                for cap in CREDITS]
        rows.append([cell, ack, *rate])
    return dict(cols='cell_KiB ack_us MiB_s_at_128 at_256 at_512 at_1024', rows=rows)


def cpu_limits(transport_rows):
    """Necessary service demand. If the inequality fails, both offers cannot hold."""
    rows = []
    for tier, stride in product(VARIANTS, (2, 11)):
        rx = cost('rx', 65536, 'GE1', variant=tier)
        rival = (rx.network_us + rx.worker_us)*16
        for rpc, phase, ack, cap, offer, *_ in transport_rows:
            if (ack, cap) != (200, 1024):
                continue
            c = cost('nfs', rpc*1024, 'GE0', variant=tier, ack_every=stride)
            demand = (c.network_us + c.worker_us)*1024/rpc
            spare = 1e6 - offer*demand
            upper = min(offer, max(0, 1e6-max(RAMP)*rival)/demand)
            rows.append([tier, stride, rpc, phase, offer, round(demand, 3),
                         round(rival, 3), round(spare/rival, 3),
                         sum(rate*rival > spare for rate in RAMP), round(upper, 3)])
    return dict(cols='price ACK_stride rpc_KiB phase_KiB offer_MiB_s tx_us_MiB rx_us_MiB '
                     'max_concurrent_RX_MiB_s overbooked_steps max_TX_at_peak_RX_MiB_s',
                GE1_RX_MiB_s_per_step=list(RAMP), rows=rows)


def spread(values):
    seq = sorted(values)
    return [seq[0], seq[ceil(.1*len(seq))-1], median(seq), seq[-1]]


def reclaim(transport_rows):
    """Same payload, periodic offers at synthetic rate, never a captured packet trace."""
    cases = []
    for rpc, phase, ack, cap, rate, *_ in transport_rows:
        if (rpc, phase) == (256, 0) or (ack, cap) != (200, 1024):
            continue
        for seg, offset, stall, wait in product((8, 16, 32), (0, 128000),
                                                (0, 750000), (800, 5000)):
            batch = _paired(n=640//seg, seg=seg, period=ceil(1e9*seg*MSS/(rate*MIB)),
                            rx=RX, phase=offset, stall=stall, irq_wait=wait, end_lead=1000)
            cases.append(batch)
    delta = {}
    for idx, policy in enumerate(POLICIES[1:], 1):
        delta[policy] = {key:spread(row[idx][key]-row[0][key] for row in cases)
                         for key in ('irq', 'polls', 'max_lag_ns', 'command_reads')}
    max_skip = -delta['guard']['command_reads'][0]
    return dict(cases=len(cases), bytes_per_case=640*MSS, order='min p10 median max',
                delta_vs_ref=delta, guard_max_hypothetical_us_MiB={
                    str(ns):round(max_skip*ns*MIB/(1000*640*MSS), 4) for ns in (50, 500)})


def report():
    evidence = archive()
    pipe = transport()
    return dict(archive=evidence,
                synthetic=dict(transport=pipe, cells=granularity(), cpu=cpu_limits(pipe['rows']),
                               tx_reclaim=reclaim(pipe['rows'])))


if __name__ == '__main__':
    print(json.dumps(report(), sort_keys=True, separators=(',', ':')))
