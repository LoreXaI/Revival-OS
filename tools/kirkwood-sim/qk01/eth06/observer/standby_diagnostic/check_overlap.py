# SPDX-License-Identifier: GPL-3.0-or-later
"""Force publication interleavings against a synthetic tree, never a live device."""
from pathlib import Path
import json
import os
import re
import select
import subprocess
import sys
import tempfile
import time

from decode import decode, diagnostic_decoder, DISK, PLAIN, MARKERS

if not __debug__ or len(sys.argv) < 3:
    raise SystemExit('usage: check_overlap.py TREE [EMU OPTIONS] FIXTURE')
here = Path(__file__).resolve().parent
tree = Path(sys.argv[1]).resolve()
sys.path[:0] = [str(tree/'health'), str(tree/'listener')]
from fixture import args, create_health, locked, MD
from listener_fixture import create_listener

cmd = sys.argv[2:]
pub = b'3205\n81 x standby - - passed good x x\n82 x standby - - passed good x x\n'
status = b'{"schema":1,"mode":"normal","evaluated_generation":1001}'
results = {}


def publish(path, data):
    tmp = path.with_suffix('.tmp')
    tmp.write_bytes(data)
    tmp.replace(path)


def exercise(root, point, change, seq):
    # A fixture-only pipe barrier blocks after reading and before fstatat.
    # No sleep-based inference about who won the race.
    r, w = os.pipe()
    ack, send = os.pipe()
    env = dict(os.environ, FIXTURE_POINT=point, FIXTURE_IN=str(ack), FIXTURE_OUT=str(w))
    try:
        with subprocess.Popen(cmd+args(root), pass_fds=(ack,w), env=env, stdin=-1,
                              stdout=-1, stderr=-1) as proc:
            try:
                for i in range(1, seq):
                    proc.stdin.write(f'{i}\n'.encode())
                    proc.stdin.flush()
                    assert select.select([r], [], [], 5)[0] and os.read(r, 1) == b'!'
                    os.write(send, b'!')
                    assert select.select([proc.stdout], [], [], 5)[0]
                    assert b' standby=' in proc.stdout.readline()
                begin = time.monotonic_ns()
                proc.stdin.write(f'{seq}\n'.encode())
                proc.stdin.flush()
                if point:
                    assert select.select([r], [], [], 5)[0] and os.read(r, 1) == b'!'
                    change()
                    os.write(send, b'!')
                raw, err = proc.communicate(timeout=5)
                end = time.monotonic_ns()
                assert not err and raw.endswith(b'\n') and raw.count(b'\n') == 1
                assert len(raw) <= 256
                return proc.returncode, raw[:-1], begin, end
            finally:
                if proc.poll() is None:
                    proc.kill()
    finally:
        for fd in (r, w, ack, send):
            os.close(fd)


def case(name, tag, point='gate', *, second=None, markers='00--00', slot=None,
         advance=False, missing=False):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        create_listener(root)
        create_health(root)
        store = root/'run/revival-storage-health'
        prot = root/'run/revival-storage-protection'
        gate = prot/'gate'
        inp = store/'protection-input'
        state = prot/'status.json'
        inp.write_bytes(pub)
        (store/'diagnostic-0').write_bytes(b'81 passed good 3200 yes\n{}\n')
        (store/'diagnostic-1').write_bytes(b'82 passed good 1410 yes\n{}\n')
        state.write_bytes(status if not missing else b'{}')
        if name == 'before':
            publish(gate, gate.read_bytes())
        if name == 'bad_member':
            (root/MD/'rd1/state').write_bytes(b'faulty\n')
        if name == 'degraded':
            (root/MD/'degraded').write_bytes(b'1\n')
        if name.startswith('entry_'):
            (prot/name[6:]).touch()
        if name == 'bad_bit':
            gate.write_bytes(b'v1 3200 0 0 0 X 0\n')

        def change():
            if advance:
                publish(state, status.replace(b'1001', b'1002'))
            if name in ('periodic', 'same_bytes', 'double', 'degraded'):
                publish(gate, gate.read_bytes().replace(b'3200', b'3209') if advance
                        else gate.read_bytes())
            if name == 'gate_removed':
                gate.unlink()
            if name in ('input', 'double'):
                publish(inp, pub.replace(b'3205', b'3206'))
            if name.startswith('exit_'):
                (prot/name[5:]).touch()
            if name == 'both_markers':
                (prot/'pending').touch()
                (prot/'overflow').touch()

        seq = 8 if name == "periodic" else 1
        with locked(root):
            rc, raw, start, end = exercise(root, point, change, seq)
        if not tag:
            assert rc == 0 and b' standby=' in raw and b' sd1=' not in raw, (name, raw)
            results[name] = dict(outcome='success')
            return
        assert rc == 1, (name, rc)
        d = decode(raw, seq)
        assert start <= d['monotonic_ns'] <= end
        assert d['first']['code'] == tag and (d['secondary'] or {}).get('code') == second
        assert (d['generation_before'],d['generation_after']) == (
            (None,None) if missing else (1001,1002 if advance else 1001))
        assert raw.endswith(b',' + markers.encode()), (name,raw)
        if slot:
            assert slot in d['first'].items()
        results[name] = {k:v for k,v in d.items() if k != 'monotonic_ns'}
        return raw


patch = (here/'storage.patch').read_text()
assert set(re.findall(r'BAD\(([A-Z_0-9]+),', patch)) | {'MOUNT_DATA'} == PLAIN
assert set(re.findall(r'BAD_AT\(([A-Z_0-9]+),', patch)) == DISK | {'GATE_BIT'}
assert all('"'+tag+'"' in patch for tag in MARKERS)
case('before', None)
case('status_only', None, advance=True)
case('unavailable_status', None, missing=True)
eighth = case('periodic', 'GATE_INODE', advance=True)
assert eighth.startswith(b'8 fail=storage,1 sd1=GATE_INODE:0,')
raw = case('same_bytes', 'GATE_INODE')
case('gate_removed', 'GATE_LOOKUP')
case('input', 'INPUT_INODE', 'input', markers='000000')
case('double', 'INPUT_INODE', 'input', second='GATE_INODE', advance=True)
case('degraded', 'MD_DEGRADED', second='GATE_INODE', advance=True)
case('bad_member', 'IN_SYNC', '', markers='000000', slot=('member',2))
case('bad_bit', 'GATE_BIT', '', markers='000000', slot=('field',6))
case('entry_pending', 'PENDING', '', markers='1---10', slot=('check',1))
case('entry_overflow', 'OVERFLOW', '', markers='01--01', slot=('check',1))
case('exit_pending', 'PENDING', markers='001-10', slot=('check',2))
case('exit_overflow', 'OVERFLOW', markers='000101', slot=('check',2), missing=True)
case('both_markers', 'PENDING', markers='001-11', slot=('check',2))


def reject(frame, channel, seq):
    assert frame == b'a=407,1000 1 fail=storage,1' and channel == 'health' and seq == 1
    return None, dict(failure='remote-storage', remote_rc=1)


_, row = diagnostic_decoder(reject)(raw, 'health', 1)
assert row['rejected_frame_hex'] == raw.hex() and row['failure'] == 'remote-storage'
_, denied = diagnostic_decoder(lambda *_: (None, {}))(raw, 'health', 1)
assert denied['failure'] == 'standby-guard-rejected'
bad = [raw+b'\n', raw[11:], raw.replace(b'INODE', b'MADEUP'), raw*4,
       raw.replace(b':0,', b':1,'), raw.replace(b'1001', b'9223372036854775808'),
       raw.replace(b'1001', b'01001'), raw[:-1], raw[:-1]+b'-', raw.replace(b' 1 fail', b' 2 fail')]
for frame in bad:
    try:
        decode(frame, 1)
    except ValueError:
        if len(frame) < 256:
            _, row = diagnostic_decoder(reject)(frame, 'health', 1)
            assert row['failure'] == 'standby-guard-rejected'
            assert row['rejected_frame_hex'] == frame.hex()
        continue
    raise AssertionError('malformed frame accepted')
print(json.dumps(dict(cases=results, malformed_rejected=len(bad),
                      predicate_codes=len(PLAIN)+len(DISK)+len(MARKERS)+1), sort_keys=True, indent=2))
