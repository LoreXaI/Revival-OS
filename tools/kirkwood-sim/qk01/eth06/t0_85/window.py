# SPDX-License-Identifier: GPL-3.0-or-later
"""Consistency checks on an externally attested window. No scoring or device I/O."""
import json
from pathlib import Path

from ..f25.clock.decode import require
from .controls import ALLOC, PHASES
from .evidence import endpoint, banks, read

LABELS = dict(zip(('off-initial','t0','t0-f25','off-final','off-released'), PHASES, strict=True))


def timing(arm, drain, intervals, ctl):
    """Bound the observer work on each host independently."""
    require(arm['phase'] == 'connected' and drain['phase'] == 'drained'
            and 'error' not in arm and 'error' not in drain, 'control hooks')
    a, b = arm['hook_begin_pc_ns'], arm['hook_end_pc_ns']
    c, d = drain['hook_begin_pc_ns'], drain['hook_end_pc_ns']
    require(0 < a <= b < c <= d, 'hook clock')
    out = dict(connected_hook_ns=b-a, drained_hook_ns=d-c, between_hooks_pc_ns=c-b)
    if ctl is not None:
        anchors = ctl['anchors']
        before, after, end = [anchors[k] for k in ('before_arm','after_arm','after_freeze')]
        require(a <= before['pc_before_ns'] <= before['pc_after_ns'] <= after['pc_before_ns']
                <= after['pc_after_ns'] <= b < c <= ctl['stop_pc_before_ns']
                <= ctl['stop_pc_after_ns'] <= end['pc_before_ns'] <= end['pc_after_ns'] <= d,
                'PC control order')
        left = min(x for x,y in intervals)
        right = max(y for x,y in intervals)
        require(0 <= before['h3_ns'] <= after['h3_ns'] <= left < right <= end['h3_ns'],
                'target control order')
        out.update(anchor_span_h3_ns=end['h3_ns']-before['h3_ns'],
                   ready_to_body_h3_ns=left-after['h3_ns'],
                   body_to_final_anchor_h3_ns=end['h3_ns']-right)
    return out


def window(root, manifest, item, boot, ifindex, profile, *, externally_attested, alias="eth06-t0-85-val"):
    """Caller verifies session seal, gate, boot, split, profile and actual feature state."""
    require(externally_attested is True, 'external verification missing')
    name, case, label = item['id'], item['case'], item['phase']
    phase = LABELS[label]
    require(item['status'] == 'complete' and name == f'{alias}-{label}-{case}'
            and case in ('tx-single','rx-single','tx-pair','rx-pair')
            and (phase != 'mixed' or case == 'rx-single'), 'window identity')
    folder = Path(root)/name
    require(not folder.is_symlink() and not (folder/'veto.json').exists(), 'veto or alias')

    def pin(file):
        return manifest[name+'/'+file]

    def doc(file):
        return json.loads(read(folder/file, pin(file)))

    guard = doc('guard.json')
    require(all(guard[k] is True for k in ('cleanup_verified','integrity',
            'postflight_verified','zero_io_wake','two_post')) and guard['fit_allowed'] is False,
            'external guard')
    for role, limit in [('health', 9_000_000_000), ('irq', 3_000_000_000)]:
        proof = guard['coverage'][role]
        require(proof['post_sample'] is True and proof['samples'] >= 2
                and 0 <= proof['max_reply_gap_ns'] <= proof['silence_limit_ns'] == limit,
                'guard cadence')
    require(read(folder/'control-owner-return.txt', pin('control-owner-return.txt')) ==
            b'verified\n', 'custodian release')
    require(item['hooks']['group_sha256'] == pin('group.json'), 'group hook binding')
    row, rx = endpoint(folder, pin('group.json'), name, case, guard['delta'])
    require(item['samples'] == {k:v for k,v in row.items() if k != 'h3_ns'}, 'F1 projection')
    mode = phase if phase in ('mixed','t0') else 'off'
    ctl = None
    if phase == 'released':
        require(not (folder/'control.json').exists() and not (folder/'capture').exists(),
                'unexpected allocation')
    else:
        ctl = doc('control.json')
        require(ctl['ifindex'] == ifindex and ctl['step'] == 97 and ctl['mode'] == mode
                and ctl['completion_checked'] is True and ctl['allocation'] == '0 0 262144 0 0'
                and ctl['release'] == dict(state='verified',sizes_zero=True,
                    t0_unreadable=True,f25_unreadable=True)
                and ctl['export'] == doc('capture/capture.json'), 'bank lifecycle')
        row.update(banks(folder/'capture', pin('capture/capture.json'), mode))
    times = timing(doc('hook-connected.json'), doc('hook-drained.json'), row['h3_ns'], ctl)
    times['outer_cpu_ticks'] = row['all_ticks']
    times['interval_h3_ns'] = max(y for _,y in row['h3_ns']) - min(x for x,_ in row['h3_ns'])
    times['start_skew_h3_ns'] = max(x for x,_ in row['h3_ns']) - min(x for x,_ in row['h3_ns'])
    row.update(phase=phase, boot=boot, ifindex=ifindex, profile_id=profile,
               allocated_B=0 if ctl is None else ALLOC, t0_on=mode != 'off', f25_on=mode == 'mixed',
               profile_ok=True, digest_ok=True, guard_ok=True, clocks_ok=True, return_ok=True)
    return row, rx, times
