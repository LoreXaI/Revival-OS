# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare *hypothetical* two-read results to a witnessed publication sequence."""
import json
import os
from pathlib import Path
import runpy
import select
import subprocess as sp
import sys
import tempfile
import time

if not __debug__ or len(sys.argv) < 5:
    raise SystemExit('check.py TREE PUBLISHER_SOURCE_DIR HOST_EVALUATOR [EMU OPTIONS] FIXTURE')
tree, source, publisher = map(Path, sys.argv[1:4])
sys.path[:0] = [str(tree/'health'), str(tree/'listener'),
                str(Path(__file__).resolve().parent.parent/'standby_diagnostic')]
from fixture import args, create_health, locked, digest, MD
from listener_fixture import create_listener
from decode import decode

Fixture = runpy.run_path(str(source/'test-storage-protection.py'))['Fixture']
cmd = sys.argv[4:]


def replace(path, data, mode=0o644):
    tmp = path.with_suffix('.next')
    tmp.write_bytes(data)
    tmp.chmod(mode)
    tmp.replace(path)


def exercise(root, point, change, again, setup):
    r, w = os.pipe()
    ack, send = os.pipe()
    env = dict(os.environ, FIXTURE_POINT=point, FIXTURE_IN=str(ack), FIXTURE_OUT=str(w))
    # A single outstanding sequence. Do not send a third request or renew the clock.
    try:
        with sp.Popen(cmd+args(root), pass_fds=(ack,w), env=env, stdin=-1,
                      stdout=-1, stderr=-1, bufsize=0) as proc:
            try:
                def release(action):
                    assert select.select([r], [], [], 4)[0] and os.read(r, 1) == b'!'
                    action()
                    os.write(send, b'!')
                proc.stdin.write(b'1\n')
                release(lambda: None)
                assert select.select([proc.stdout], [], [], 4)[0]
                assert b' standby=' in proc.stdout.readline()
                setup()
                start = time.monotonic_ns()
                # Model previous health reply four seconds before the next request.
                deadline = start - 4_000_000_000 + 9_000_000_000
                proc.stdin.write(b'2\n')
                release(change)
                events = select.select([r, proc.stdout], [], [], 4)[0]
                if r in events:
                    release(again)
                raw, err = proc.communicate(timeout=4)
                end = time.monotonic_ns()
                assert proc.returncode == 1 and raw.count(b'\n') == 1
                first = decode(raw.rstrip(b'\n'), 2)
                assert start <= first['monotonic_ns'] <= end
                return first, err.decode().splitlines(), start, end, deadline
            finally:
                if proc.poll() is None:
                    proc.kill()
    finally:
        for fd in (r, w, ack, send):
            os.close(fd)


def run(root, name):
    create_listener(root)
    create_health(root)
    f = Fixture(root, [str(publisher)])
    f.write('sys/class/block/sdb/diskseq','81\n')
    f.write('sys/class/block/sdc/diskseq','82\n')
    f.write('sys/class/block/md72/md/degraded','0\n')
    f.write('run/revival-storage-health/protection-input',
            '3205\n81 sdb standby - - passed good 1 -\n82 sdc standby - - passed good 2 -\n')
    f.write('run/revival-storage-health/diagnostic-0','81 passed good 3200 yes\n{}\n')
    f.write('run/revival-storage-health/diagnostic-1','82 passed good 1410 yes\n{}\n')
    folder = root/'run/revival-storage-protection'
    folder.chmod(0o755)
    gate = folder/'gate'
    history = folder/'history'
    inp = root/'run/revival-storage-health/protection-input'
    events = []
    ids = {0: None}

    def generation(n):
        if n not in ids:
            assert n > max(ids)
            ids[n] = len(ids)
        return ids[n]

    def publish(action='evaluate', fault=False):
        env = dict(os.environ, FIXTURE_HISTORY=str(history) if fault else '')
        rc = sp.run([publisher,action,'--fixture',root], env=env, timeout=3).returncode
        assert rc == int(fault)
        gen = json.loads((folder/'status.json').read_bytes())['evaluated_generation']
        receipts = json.loads(history.read_bytes())['receipts']
        events.append(dict(action=action, history_fault=fault, generation=generation(gen),
                           gate=gate.read_text().strip(), pending=(folder/'pending').exists(),
                           receipt_count=len(receipts), last_committed_mode=receipts[-1]['mode']))
        assert events[-1]['pending'] == fault

    initial = 3209 if name in ('newer','unsafe_newer') else 3210
    f.write('proc/uptime', f'{initial}.50 25.11\n')
    publish()
    original = gate.read_bytes()
    assert original == f'v1 {initial} 0 0 0 0 0\n'.encode(), events
    f.write('proc/uptime', '3210.50 25.11\n')

    def change():
        if name in ('unsafe_recovery','unsafe_newer','unsafe_two'):
            views = [root/'proc/self/mountinfo',root/'proc/mounts']
            saved = [p.read_bytes() for p in views]
            for p in views:
                p.write_bytes(b'')
            publish(fault=name!='unsafe_two')
            assert events[-1]['gate'].split()[4]=='1'
            for p,data in zip(views,saved):
                p.write_bytes(data)
            publish('drain' if name!='unsafe_two' else 'evaluate')
            if name == 'unsafe_recovery':
                assert gate.read_bytes() == original, events
        elif name in ('equal','newer','multiple'):
            publish()
            if name == 'multiple':
                publish()
        elif name == 'input':
            replace(inp, inp.read_bytes())
        else:
            data = dict(regressed=b'v1 3209 0 0 0 0 0\n', future=b'v1 3211 0 0 0 0 0\n',
                        changed=b'v1 3210 1 0 0 0 0\n', version=b'v2 3210 0 0 0 0 0\n',
                        stale=b'v1 2879 0 0 0 0 0\n', hold=b'v1 3210 1 1 1 0 0\n')
            replace(gate, data.get(name,original), 0o666 if name=='mode' else 0o644)
            if name in ('pending','overflow','transient_overflow'):
                flag = folder/name.removeprefix('transient_')
                flag.touch()
                if name.startswith('transient_'):
                    flag.unlink()
            if name == 'raid_second':
                (root/MD/'degraded').write_text('1\n')

    def again():
        if name == 'unstable':
            replace(gate, original)
        if name == 'late_pending':
            (folder/'pending').touch()

    def before_change():
        # A concurrent veto in the first body may be masked by the inode failure.
        if name == 'raid_first':
            (root/MD/'degraded').write_text('0\n')
        if name == 'carrier_first':
            (root/'sys/class/net/eth0/carrier').write_text('1\n')
        change()

    def setup():
        if name == 'raid_first':
            (root/MD/'degraded').write_text('1\n')
        if name == 'carrier_first':
            (root/'sys/class/net/eth0/carrier').write_text('0\n')
    with locked(root):
        first, lines, start, end, deadline = exercise(
            root, 'input' if name=='input' else 'gate', before_change, again, setup)
    rows = []
    veto = first
    for line in lines:
        if line.startswith('SD1 '):
            veto = decode(line[4:].encode(),2)
            assert start <= veto['monotonic_ns'] <= end
            continue
        meta, gate_text = line.split(' |')
        ns, pre, post, result, body, primary, secondary, checks, flags, attr, valid, identity = meta.split()
        assert start <= int(ns) <= end
        if result == 'storage':
            assert veto is not None and veto['first']['code'] == primary
            assert veto['monotonic_ns'] <= int(ns)
            assert [veto['generation_before'],veto['generation_after']] == [int(pre),int(post)]
        else:
            assert veto is None
        rows.append(dict(veto_ns=veto['monotonic_ns']-start if veto else None,
                         gate=gate_text, generation=[generation(int(pre)),generation(int(post))],
                         observed_ns=int(ns)-start, outcome=result, body=body, first=primary,
                         last=secondary, markers=checks, after=flags, attributes=bool(int(attr)),
                         continuous=bool(int(valid)), identity_matches=identity==digest(root)))
        veto = None
    assert 1 <= len(rows) <= 2 and first['first']['code']==rows[0]['first']
    assert first['generation_before'] in ids and first['generation_after'] in ids
    assert end < deadline
    return dict(observations=rows, publisher=events, elapsed_ns=end-start,
                original_deadline_ns=deadline-start, admitted=False)


def decision(case, now):
    """What the two observations alone would imply, never a live verdict."""
    if now >= case['original_deadline_ns']:
        return 'deadline'
    rows = case['observations']
    if len(rows) < 2:
        return 'excluded'
    a,b = rows
    if b['outcome'] != 'ok':
        return 'second_veto'
    if any(not (x['attributes'] and x['continuous'] and x['identity_matches']
                and x['after']=='00' and all(x['generation'])) for x in rows):
        return 'untrusted'
    if a['generation'][0] > a['generation'][1]:
        return 'generation'
    if a['generation'][1] != b['generation'][0] or b['generation'][0] != b['generation'][1]:
        return 'generation'
    left, right = a['gate'].split(), b['gate'].split()
    if left[0] != right[0] or left[2:] != right[2:]:
        return 'decision'
    if int(right[1]) < int(left[1]):
        return 'regression'
    return 'would_continue'


expected = {
    'equal':'would_continue', 'newer':'would_continue', 'regressed':'regression',
    'future':'second_veto', 'stale':'second_veto', 'version':'second_veto',
    'changed':'decision', 'hold':'second_veto', 'mode':'untrusted',
    'unstable':'second_veto', 'pending':'excluded', 'overflow':'excluded',
    'late_pending':'second_veto', 'raid_first':'excluded', 'raid_second':'second_veto',
    'carrier_first':'excluded', 'input':'excluded', 'multiple':'would_continue',
    'unsafe_two':'decision', 'unsafe_recovery':'would_continue',
    'transient_overflow':'would_continue',
    'unsafe_newer':'would_continue',
}


def main():
    cases = {}
    for name, result in expected.items():
        with tempfile.TemporaryDirectory() as d:
            case = run(Path(d),name)
        verdict = decision(case,case['elapsed_ns'])
        assert verdict == result, (name,case,verdict)
        assert len(case['observations']) == (1 if result == 'excluded' else 2)
        case['endpoint_rule'] = verdict
        cases[name] = case
    for name in ('equal','newer'):
        test = cases[name]
        assert decision(test,test['original_deadline_ns']-1)=='would_continue'
        assert decision(test,test['original_deadline_ns'])=='deadline'
        assert decision(test,test['original_deadline_ns']+1)=='deadline'

    def visible(name):
        return [{k:v for k,v in row.items() if k not in ('observed_ns','veto_ns')}
                for row in cases[name]['observations']]
    assert visible('equal') == visible('unsafe_recovery')
    assert visible('newer') == visible('unsafe_newer')
    assert cases['equal']['publisher'][-1]['receipt_count'] == 2
    fault = cases['unsafe_recovery']['publisher']
    assert [x['generation'] for x in fault] == [1,2,2]
    assert [x['receipt_count'] for x in fault] == [1,1,2]
    assert fault[1]['pending'] and not fault[-1]['pending']
    assert fault[-1]['last_committed_mode'] == 'normal'
    assert cases['input']['observations'][0]['first']=='INPUT_INODE'
    assert cases['carrier_first']['observations'][0]['body']=='carrier'
    assert cases['raid_first']['observations'][0]['last']=='GATE_INODE'
    assert cases['unstable']['observations'][1]['first']=='GATE_INODE'
    print(json.dumps(cases, indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
