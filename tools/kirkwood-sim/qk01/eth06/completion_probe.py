# SPDX-License-Identifier: GPL-3.0-or-later
"""Read one decoded H3 T0 v4 bank, never a live device.

Input must have passed t0/decode_h3.py with identity and clock checks by
the acquisition owner. Totals cover the bank. Poll work is sampled. A
descriptor from before entry can be reclaimed within this interval.
"""
from collections import Counter
import json
from pathlib import Path
import argparse

from .analysis import checked, require
from .completion import work_key
from .txcost import t0_window


def classes(hist):
    """Exclusive partitions. A TX_END is not a TX completion."""
    require(len(hist) == 17 and all(checked(n) is not None for n in hist)
            and sum(hist) < 2**32, 'histogram')
    return dict(none=hist[0], ext_summary_only=hist[16], tx_end_only=hist[1],
                tx_only=hist[2], rx_only=hist[4], link_only=hist[8],
                mixed=sum(n for i,n in enumerate(hist) if i.bit_count() > 1),
                tx_including_mixed=sum(n for i,n in enumerate(hist) if i & 2),
                observations=sum(hist))


def review(capture, *, continuous, fresh_peak):
    require(capture['schema'] == 't0-h3-v4' and capture['fit_allowed'] is False
            and capture['source'] in ('physical', 'ring_source'), 'v4 decoder required')
    idx = capture['bank']
    require(checked(idx) in (0, 1), 'bank')
    s, o = capture['totals'], capture['occupancy']
    require(all(checked(n) is not None for n in s.values()), 'counter type')
    bank = dict(s, continuous=continuous, fresh_peak=fresh_peak,
                fill=o['post_submit'], drain=o['post_reclaim'])
    for name in ('map_tso', 'map_head', 'map_frag'):
        bank[name] = s[name + '_fail']
    irq, napi = [classes(capture['causes'][k]['exclusive_hist']) for k in ('irq', 'napi')]
    require(irq['observations'] == capture['irq_entries'] and napi['none'] == s['complete'],
            'interrupt balance')
    require(tuple(o['edges']) == (0, 1, 16, 64, 148, 256, 295, 384), 'ring bins')
    tx = t0_window(bank)
    submitted = sum(s[k] for k in ('ie_head','ie_frag','ie_tso'))
    require(submitted == tx['tx_skb'] and s['ie_tso'] == tx['tso_skb']
            and tx['reclaimed'] == s['tx_desc'] + s['forced']
            and s['ie_normal'] <= s['tx_desc'] and s['ie_forced'] <= s['forced'],
            'descriptor balance')
    require(s['polls'] == capture['seen'] == s['zero'] + s['repoll'] + s['complete']
            and s['denied'] <= s['complete'], 'poll balance')
    stride, lost, saved = (checked(capture[k]) for k in ('stride','lost','saved'))
    polls = capture['polls']
    require(stride and lost is not None and saved == len(polls) <= 256 and (not lost or saved == 256)
            and (s['polls'] + stride - 1) // stride == saved + lost, 'sample coverage')
    joint, endings = Counter(), Counter()
    seen = []
    for pos, entry in enumerate(polls):
        require(entry['poll_id'] == 1 + stride * pos and entry['bank'] == idx,
                'wrong sample position')
        require(entry['clock'] == ('ktime_get_ns' if capture['source'] == 'physical'
                                  else 'mock_ticks'), 'clock')
        joint[work_key(entry['tx_desc'], entry['rx_desc'], entry['refill_attempts'])] += 1
        endings[entry['no_rearm'] or ('accepted' if entry['complete_done'] else 'denied')] += 1
        seen.append(entry['body_elapsed_ns'])
    complete = saved == s['polls'] and not lost
    for field in ('tx_desc', 'rx_desc'):
        total = sum(row[field] for row in polls)
        require(total <= s[field] and (not complete or total == s[field]), 'work totals')
    require(sum(row['irq_entries'][idx] for row in polls) <= capture['irq_entries'],
            'overlapping samples')
    flags = {k:s[k] for k in ('forced','ie_missing_skb','drop','map_head_fail',
                              'map_frag_fail','map_tso_fail','rx_map_fail','rx_alloc_fail')
             if s[k]}
    if any(sum(capture['causes'][k]['exclusive_hist'][8:16]) for k in ('irq','napi')):
        flags['link_or_phy'] = True
    ratios = {}
    if not flags:
        for name, num, den in (
                ('ie_normal_per_irq',s['ie_normal'],capture['irq_entries']),
                ('ie_normal_per_irq_with_tx',s['ie_normal'],irq['tx_including_mixed']),
                ('tx_desc_per_poll',s['tx_desc'],s['polls'])):
            ratios[name] = num/den if den else None
    return dict(schema='eth06-v4-review-v1', source=capture['source'], bank=idx,
                fit_allowed=False, stop_flags=flags, irq=irq, napi_reads=napi, tx=tx,
                requests=submitted, normal_reclaimed_ie=s['ie_normal'],
                request_balance=submitted-s['ie_normal']-s['ie_forced'],
                polls=s['polls'], denominator_ratios=ratios,
                sample=dict(saved=saved, lost=lost, stride=stride, complete=complete,
                            unsampled=s['polls']-saved-lost, work=joint,
                            outcomes=endings,
                            body_elapsed_p95_ns=(sorted(seen)[(95*saved-1)//100]
                              if saved and capture['source']=='physical' else None)),
                irq_overlap_ns=None, map_cpu_ns=None, dma_elapsed_ns=None)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('bank', type=Path)
    cli.add_argument('--continuous', action='store_true', required=True)
    cli.add_argument('--fresh-peak', action='store_true', required=True)
    args = cli.parse_args()
    print(json.dumps(review(json.loads(args.bank.read_bytes()), continuous=args.continuous,
                            fresh_peak=args.fresh_peak), sort_keys=True))
