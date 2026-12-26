# SPDX-License-Identifier: GPL-3.0-or-later
"""Fixed pre-data comparisons. One case is one complete guarded bracket."""
from hashlib import sha256
import json

from eth06.gro import require
from .validation import validate_plan, score

PROFILE = dict(
    platform="TS-419P+ 88F6282 UP Linux 6.12.119 H3 + T0 v4 F2.5 v2 DTB 01B",
    storage="P4 derived, RAID1 standby, EDMA counters off, no block IO",
    transport="GE0 only, trusted Linux peer, IPv4 RAM 1500/1448, native TSO GRO",
    budget=[64,64,64], write_B=65536, total_MiB=32, total_MiB_s=4,
    primary="T0 alone, one fresh bank per case, fixed allocated memory, GE1 detached",
    classic_bank=dict(stride=97, first=1, capacity=256),
    order=["tx-single","rx-single","rx-pair","tx-pair"],
    duration_nominal_s=8, paired_overlap_min=0.95,
    controls=["allocated-off-before", "T0", "T0+F2.5 RX single only",
              "allocated-off-after", "released-off"],
    exclusion=["wrong profile, identity or clock", "guard or return failure",
               "missing bytes, integrity or overlap", "truncated bank or untracked traffic"],
    priority_if_one_boot='validation only, unobserved calibration and reserve remain pending',
    scoring='Compare paired absolute errors in each session and metric. Ties are inconclusive. No overall winner.',
    missing='Record null and reason for unavailable measurements. Do not rank incomplete comparisons.',
    sampling='Compare poll totals, not sample counts. Record phase, gaps, unselected polls and losses.',
    starts="One synchronized release per connection. Preserve actual jitter and skew.",
    scope="No physical authorization. Each split requires a distinct parent and boot.",
)
UNITS = dict(
    net_segments="TCP data segments", busy_ms_mib="busy ms/MiB",
    irq_mib="GE0 interrupts/MiB", tcp_per_processed="TCP data segments/softnet pass",
    ipv4_ratio="ECN weighted IPv4 segments/IPv4 SKB", polls="polls", repoll="repolls",
    tx_desc="TX descriptors", rx_desc="RX descriptors", tx_skb="accepted TX SKB",
    tso_segments="TSO data segments",
)
SPLITS = [('cal','calibration'),('val','validation'),('res','reserve')]


def pack(value):
    return (json.dumps(value,ensure_ascii=False,allow_nan=False,
                       sort_keys=True,indent=2)+'\n').encode()


def digest(data):
    return sha256(data).hexdigest()


def predict(model, controls, rig):
    """No campaign outcomes enter the forward model. F1 supplies persistence baselines."""
    require(model['interface']=='GE0' and model['mss_B']==1448 and
            model['mtu_B']==1500 and model['write_B']==65536, 'wrong transport')
    by_id = {}
    for case in model['cases']:
        direction = case['direction']
        key = direction+'-'+case['layout']
        require(key not in by_id and case['sockets']*case['per_socket_MiB']==32 and
                case['sockets']*case['per_socket_MiB_s']==4 and case['writes']==512,
                'different dose or rate')
        prior = controls[key]
        options = case['predictions']
        primary = options['driver32' if direction=='tx' else 'poll16']
        alternate = options['driver8'] if direction=='tx' else None
        def pair(point, base):
            return dict(point=point, baseline=base)
        metrics = dict(net_segments=pair(case['burst_segments'],case['continuous_segments']))
        for name in ('busy_ms_mib','irq_mib'):
            # Descriptive carry-over, not a change to the driver coefficients.
            row=prior[name]
            metrics[name]=dict(pair(row['median'],row['pooled']),
                               low=row['historical_span'][0], high=row['historical_span'][1])
        # A naive one-poll-per-IRQ control. No equivalence between IRQ and poll.
        metrics['polls']=pair(primary['polls'], prior['irq_mib']['median']*32)
        metrics['repoll']=pair(primary['repoll'],0)
        if alternate is not None:
            metrics['tx_skb']=pair(primary['tx_skb'],alternate['tx_skb'])
            metrics['tx_desc']=pair(primary['tx_desc'],options['stack']['tx_desc'])
            metrics['tso_segments']=pair(primary['tso_segments'],options['stack']['tso_segments'])
        else:
            p=prior['tcp_per_processed']
            metrics['tcp_per_processed']=pair(p['median'],p['pooled'])
            # Compare two hypotheses on the *future IP ratio*. The historical
            # softnet proxy is a deliberately different competing estimator.
            metrics['ipv4_ratio']=pair(primary['segments_per_group'],p['median'])
            metrics['rx_desc']=pair(primary['rx_desc'],case['continuous_segments'])
        by_id[key]=dict(id=key,metrics=metrics)
    require(set(by_id)==set(PROFILE['order']), 'missing geometry')
    profile = dict(PROFILE, rig=rig)
    cases = [by_id[k] for k in profile['order']]
    plan = dict(schema='eth06-t0-plan-v1',profile_sha256=digest(pack(profile)),
                units=UNITS, sessions=[dict(parent='eth06-t0-85-'+suffix,split=split,cases=cases)
                                      for suffix,split in SPLITS])
    return dict(schema='eth06-f5-84-forecast-v1', fit_allowed=False, promotion=False,
                profile=profile, validation=validate_plan(plan), model=model,
                references=controls,
                comparison=[
                    'net_segments: discrete writes versus continuous per socket, minus retransmits.',
                    'CPU, IRQ and softnet: F1 arm median versus pooled direction. Range is historical.',
                    'TX driver32 versus driver8 for SKB and stack for descriptor and TSO counts.',
                    'Poll counts versus one per historical IRQ, repoll versus none.',
                    'RX synchronized poll16 versus proxy carry-over for IPv4 and continuous RX descriptors.',
                    'No phase choice after measurement. Other simulated variants stay descriptive.'])


def review(raw, pin, commit, receipt, seen):
    """The custodian supplies trusted commit, digest and ledger out of band."""
    require(digest(raw)==pin, 'frozen byte digest')
    frozen=json.loads(raw)
    require(pack(frozen)==raw and frozen['schema']=='eth06-f5-84-forecast-v1',
            'unrecognised forecast')
    plan=frozen['validation']
    require(plan['profile_sha256']==digest(pack(frozen['profile'])), 'changed profile')
    return score(plan,receipt,forecast_sha256=pin,freeze_commit=commit,seen=seen)
