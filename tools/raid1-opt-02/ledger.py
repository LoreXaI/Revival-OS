#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Audit independent claims after collection. Cannot rewrite live qualification."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import plateau
import interrupted
import reader
import retrospective

need = plateau.need


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def classify(e):
    # No axis derives from the overall status or another axis.
    data = dict(array=e['array_status'], payload=e['payload_status'])
    measurement = e['metric_scope']
    telemetry = e['telemetry']
    recovery = dict(md=e['md_return'], listener=e.get('listener', 'not_applicable'))
    return dict(integrity=data, measurements=measurement, telemetry=telemetry, recovery=recovery)


def collect(root, pin, tag):
    plateau.solo.verify(root, pin)
    result = read(root/'result.json')
    ctrl = read(root/'controller.json')
    gate = read(root/'gate.json')
    plan = gate['plan']
    need(root.name == gate['id'] and gate['a_freeze_sha256'] == plateau.FREEZE, 'id/freeze')
    pre = plateau.solo.idle(root, 'before')
    facts = dict(run=root.name, parent_sha256=pin, variant=tag,
                 formal_timing=result.get('timing_eligible'),
                 formal_functional=result.get('functional_eligible'),
                 payload_status='not_applicable', array_status='not_verified',
                 native_final=ctrl['final'], md_return='not_verified')
    if root.name == 'raid1-opt-02-ldmiar-solo-01':
        close = root.parent/'solo-01-scope-close.json'
        proof = read(close)
        need(proof['rc'] == proof['stderr_lines'] == 0 and
             {'sync_action idle','sync_completed none','sync_min 0','degraded 0',
              'mismatch_cnt 0','forced_shutdown 0','errors_count 0','scope released'}
             <= set(proof['lines']), 'supplementary receipt')
        need([s.split()[0] for s in (root/'events').read_text().splitlines()] ==
             ['ARMED','GO','START_ERROR','FINAL'], 'before ACK')
        facts.update(supplement_sha256=digest(close), array_status='no_anomaly_in_recovery',
                     md_return='scope_released_later', metric_scope='no_check',
                     telemetry='pre_only_start_error')
        return facts
    post = plateau.solo.idle(root, 'after')
    need(all(r['boot_sha256']==plan['identity'] and r['array_diskseq']==pre[0]['array_diskseq']
             and r['sync_min']==0 for r in pre+post), 'bookends')
    if (result['remote_cleanup_verified'] and ctrl['final']=='cancelled_verified'
            and result['state']=='released'):
        facts['md_return']='native_cancel_scope_and_two_idle_verified'
    facts['array_status']='no_anomaly_at_idle_edges'
    if '-solo-' in root.name:
        n = len((root/'check.jsonl').read_bytes().splitlines()) if (root/'check.jsonl').exists() else 0
        facts.update(active_frames=n, telemetry=f'{n}/9')
        if result.get('timing_eligible'):
            plateau.summary(root, pin, tag)
            facts['metric_scope']='isolated_plateau'
        elif n >= 2:
            interrupted.prefix(root, pin)
            facts['metric_scope']='diagnostic_prefix'
        else:
            facts['metric_scope']='no_interval'
    elif '-mixed-' in root.name:
        child = root/(root.name+'-smb')
        cpin = digest(child/'manifest.json')
        plateau.solo.verify(child, cpin)
        reset = read(child/'cleanup.json')
        app = read(child/'result.json')
        facts.update(child_sha256=cpin, postflight=app['postflight_verified'],
                     listener='ordinary' if result['listener_release_verified'] else 'unverified')
        listener = read(child/'listener-cleanup.json')
        rollback = read(child/'listener-rollback.json')
        if (not result['listener_release_verified'] and app['listener-cleanup_witness']
                and listener['auth_absent'] and listener['listener_reaped'] and listener['verified']
                and not listener['uncertain_residue'] and rollback['status']=='verified'
                and app['cleanup_verified'] and reset['verified'] and reset['remaining']==[]):
            facts['listener']='fallback_cleanup_witness'
        if pin == retrospective.PARENT:
            payload = root.parent/'runtime-contract-review/ref-mixed-01-diagnostic/get-01.payload'
            transfer = retrospective.inspect(root,payload)['transfer']
            facts.update(payload_status='verified_sha256_and_length',
                         payload_sha256=transfer['payload_sha256'], delivered_B=transfer['bytes'],
                         metric_scope='diagnostic_GET_and_intervals', telemetry='missing_POST_census_and_TCP_pair')
        elif root.name=='raid1-opt-02-ldmia-mixed-02':
            need(len((child/'get-prefix.csv').read_bytes().splitlines()) == 1, 'unexpected GET')
            facts.update(payload_status='no_GET', metric_scope='administrative_PRE_only',
                         telemetry='missing_active_before')
        else:
            raise ValueError('review new mixed contract')
    elif '-fd3-' in root.name:
        status = read(root/'worker-status.json')
        delta = [post[0]['array_stat'][i]-pre[-1]['array_stat'][i] for i in (0,1,2,6)]
        facts.update(volume_reads_merges_sectors_written=delta, worker_rc=status['rc'],
                     native_samples=result['native_sample_counts'],
                     payload_status='no_report', metric_scope='no_reader_time',
                     telemetry='missing_reader_output')
        if (root/'worker-stdout').exists():
            r = reader.measure(root,pin)
            full = r['pread_ns']['n']==1024 and r['status']==0 and delta==[1024,0,8192,0]
            facts.update(pread_ns=r['pread_ns'], delivered_B=r['delivered_B'],
                         payload_status='length_and_volume_verified_content_untested' if full else 'partial_or_other_IO',
                         metric_scope='reader_window' if result['timing_eligible'] and full and r['all_completed'] else 'diagnostic_pread',
                         telemetry=dict(done=(root/'worker-stdout').read_bytes().splitlines()[-1].startswith(b'DONE '),
                                        active_after=(root/'worker-after.json').exists()))
    else:
        raise ValueError('profile')
    return facts


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    parser.add_argument('pins', type=Path)
    args = parser.parse_args()
    facts = [collect(args.archive/name, pin, tag) for name, pin, tag in read(args.pins)]
    print(json.dumps([dict(evidence=e, axes=classify(e)) for e in facts], indent=2))
