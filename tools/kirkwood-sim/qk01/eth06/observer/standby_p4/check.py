# SPDX-License-Identifier: GPL-3.0-or-later
"""Test P4 publication races on synthetic trees. Only the fixture ELF is used."""
import ast
import json
import os
from pathlib import Path
import select
import subprocess
import sys
import tempfile
import time

if not __debug__ or len(sys.argv)<3:
    raise SystemExit('check.py PREPARED [EMU OPTIONS] FIXTURE')
folder = Path(sys.argv[1]).resolve()
tree = folder/'source'
cmd = sys.argv[2:]
sys.path[:0] = [str(folder), str(tree/'health'), str(tree/'listener')]
from decode import decode
from fixture import args, create_health, locked
from listener_fixture import create_listener

# Reuse SD1 pipe barriers, including the 256-byte check.
script = folder/'check_overlap.py'
functions = [s for s in ast.parse(script.read_text()).body
             if isinstance(s, ast.FunctionDef) and s.name in ('publish','exercise')]
assert len(functions)==2
exec(compile(ast.Module(body=functions, type_ignores=[]), str(script), 'exec'))
results = {}


def run(name, expected, before=None, between=None, during=None):
    with tempfile.TemporaryDirectory() as work:
        root = Path(work)
        create_listener(root)
        create_health(root)
        store = root/'run/revival-storage-health'
        prot = root/'run/revival-storage-protection'
        gate, proof = prot/'gate', prot/'gate-proof'
        (store/'protection-input').write_bytes(
            b'3205\n81 x standby - - passed good x x\n82 x standby - - passed good x x\n')
        (store/'diagnostic-0').write_bytes(b'81 passed good 3200 yes\n{}\n')
        (store/'diagnostic-1').write_bytes(b'82 passed good 1410 yes\n{}\n')
        if before:
            before(proof)
        with locked(root):
            if between:
                seq = 2
                with subprocess.Popen(cmd+args(root), stdin=-1, stdout=-1, stderr=-1) as proc:
                    proc.stdin.write(b'1\n')
                    proc.stdin.flush()
                    assert select.select([proc.stdout],[],[],5)[0]
                    assert b' standby=' in proc.stdout.readline()
                    between(gate,proof)
                    out, err = proc.communicate(b'2\n',timeout=5)
                    assert not err and out.endswith(b'\n') and out.count(b'\n')==1
                    rc, raw = proc.returncode, out[:-1]
            else:
                seq = 1
                rc,raw,_,_ = exercise(root, 'gate' if during else '',
                                      lambda: during(proof), seq)
        assert len(raw)<256, name
        if expected is None:
            assert rc==0 and b' standby=' in raw,(name,raw)
        elif expected=='thermal-maintenance':
            assert rc==1 and raw.endswith(b' fail=thermal-maintenance,1'),(name,raw)
        else:
            assert rc==1 and decode(raw,seq)['first']['code']==expected,(name,raw)
        results[name] = expected or 'admitted'


def field(i, value):
    def edit(proof):
        words = proof.read_text().split()
        words[i] = str(value)
        proof.write_text(' '.join(words)+'\n')
    return edit


def replace(gate,proof,rev=1002,stamp=3201,last=None):
    publish(gate,f'v1 {stamp} 0 0 0 0 0\n'.encode())
    blocks=' '.join(map(str,last or [0]*5))
    publish(proof,f'v1 {rev} {gate.stat().st_ino} {stamp} 0 0 0 0 0 {blocks}\n'.encode())


run('healthy',None)
run('missing','PROOF_OPEN',lambda p:p.unlink())
run('link','PROOF_OPEN',lambda p:(p.unlink(),p.symlink_to('gate')))
run('hardlink','PROOF_META',lambda p:os.link(p,p.with_name('other')))
run('mode','PROOF_META',lambda p:p.chmod(0o600))
run('gate-mode','GATE_META',lambda p:p.with_name('gate').chmod(0o666))
run('embedded-zero','PROOF_META',lambda p:p.write_bytes(p.read_bytes()+b'\0\n'))
run('second-line','PROOF_FIELDS',lambda p:p.write_bytes(p.read_bytes()+b'\n'))
run('oversized','PROOF_META',lambda p:p.write_bytes(b'X'*256+b'\n'))
run('version','PROOF_FIELDS',field(0,'v2'))
run('rev-null','PROOF_REV',field(1,0))
run('padded','PROOF_FIELDS',field(1,'01001'))
run('overflow','PROOF_FIELDS',field(1,2**63))
run('inode','PROOF_BIND',field(2,0))
run('time','PROOF_DECISION',field(3,3199))
for i in range(5):
    run(f'decision-{i}','PROOF_DECISION',field(4+i,1))
    run(f'last-{i}','PROOF_LAST',field(9+i,1001))
    run(f'hidden-{i}','PROOF_BLOCK',between=lambda g,p:replace(
        g,p,rev=1003,last=[1002 if j==i else 0 for j in range(5)]))
run('valid-replacement',None,between=replace)
run('same-second',None,between=lambda g,p:replace(g,p,stamp=3200))
run('revision-back','PROOF_BACK',between=lambda g,p:replace(g,p,rev=1000))
run('rewritten','PROOF_REWRITE',between=lambda g,p:replace(g,p,rev=1001))
run('time-back','PROOF_BACK',between=lambda g,p:replace(g,p,stamp=3199))
run('changed-proof','PROOF_CHANGED',during=field(3,3201))
run('changed-gate','GATE_CHANGED',during=lambda p:field(1,3201)(p.with_name('gate')))
run('same-proof-bytes','PROOF_INODE',during=lambda p:publish(p,p.read_bytes()))
run('proof-gone','PROOF_LOOKUP',during=lambda p:p.unlink())
run('replace-both','GATE_INODE',during=lambda p:replace(p.with_name('gate'),p))
run('pending-after','PENDING',during=lambda p:p.with_name('pending').touch())
run('overflow-after','OVERFLOW',during=lambda p:p.with_name('overflow').touch())
run('helper-drift','thermal-maintenance',lambda p:
    (p.parents[2]/'usr/sbin/revival-storage-health-c').write_text('drift'))
print(json.dumps(results,indent=2,sort_keys=True))
