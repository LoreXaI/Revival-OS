"""Private lab adapter. Reuse 86's pinned P4 runner and 83's RAID1 check."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
from types import SimpleNamespace

BASE = Path('out/lab-results')
F6 = BASE / 'eth-06/a/f6-86/smb'
A = BASE / 'sys-01/close/finish-a0/owner90/p4-79-a'
TREE = BASE / 'sys-01/b/operational-v1/resume-07/worker-efficiency-v1/h3-operational-v2/diagnostic-client-tree'
PINS = {
    'g1.py': '618c4fa9167670866ffe7f48deb1d3a60afdb217b677305645164a328ea9d7b1',
    'input.sha256': '3819b0e803243d46f60892838d9f1674c569dbff462b1ec4ad1f4198b66b221f',
    '8192.conf': 'b9922de9845e861bb8856266f6cadcb72f7a7dfec91b49655ebe72aabd1c980b',
    '1024.conf': 'a13cfbd35dddc46475a06b4c20a664a891f2ab2ce44178b46dc3020fa1fad42d',
}
ORDER = [(8192,False), (1024,False), (1024,True), (8192,True), (8192,False)]


def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def sparse_copy(src, dst, length):
    """The target has just been truncated, so skipped zero pages are holes."""
    while chunk := src.read(4096):
        if chunk == bytes(4096):
            dst.seek(len(chunk), 1)
        else:
            dst.write(chunk)


def allocated(w):
    used = sum(p.stat().st_blocks * 512 for p in w.rglob('*') if p.is_file())
    if used > 490 * 1024**2:
        raise ValueError('space')
    return used


def compose():
    assert __debug__
    for name, digest in PINS.items():
        assert sha(F6 / name) == digest, name
    for line in (F6 / 'input.sha256').read_text().splitlines():
        digest, name = line.split()
        assert sha(Path(name)) == digest, name
    src = (F6 / 'g1.py').read_text()

    def patch(old, new):
        nonlocal src
        assert src.count(old) == 1, old
        src = src.replace(old, new)

    patch('"\'6G\'"', '"\'512M\'"')
    patch("dir='/dev/shm'", "dir=D")
    patch("D/(str(cap)+'.conf')", "F6/(str(cap)+'.conf')")
    patch("    root=prep(w);vm=Trial(w)", """    R['make_disk'].__globals__['shutil']=SimpleNamespace(copyfileobj=sparse_copy)
    root=prep(w)
    R['check_root'](root,w/'disk')
    (w/'state.ext4').unlink()
    log('disk',allocated_B=allocated(w))
    vm=Trial(w)""")
    patch("    for idx,cap in enumerate((8192,960,1920,1024,2048,2048,1024,1920,960,8192)):\n        setting=(cap<<10) if idx>=5 else 0",
          """    md='/sys/block/md0/md'
    def snap():
        begin=ns()
        raw=vm.sh('cat '+md+'/sync_action '+md+'/sync_completed '+md+'/degraded '+md+'/mismatch_cnt').splitlines()
        return dict(start_ns=begin,end_ns=ns(),status=[v.strip() for v in raw[-4:]])
    idle=['idle','none','0','0']
    assert snap()['status']==idle
    for idx,(cap,active) in enumerate(ORDER):
        setting=1048576""")
    patch("        if idx > 1:", "        if idx and ORDER[idx-1][0]!=8192:")
    patch("        initial=edge()", """        assert snap()['status']==idle
        if active:
            vm.sh("echo 32768 >"+md+"/sync_speed_max && echo check >"+md+"/sync_action && sleep 1")
        initial=edge()""")
    patch("        r=subprocess.run([trace,", """        before=snap()
        log('before',idx=idx,md=before,allocated_B=allocated(w))
        assert before['status'][0]==('check' if active else 'idle')
        assert before['status'][2:]==['0','0']
        r=subprocess.run([trace,""")
    patch("        final=edge()", """        after=snap()
        log('after',idx=idx,md=after,allocated_B=allocated(w),rc=r.returncode)
        final=edge()
        assert after['status'][0]==before['status'][0] and after['status'][2:]==['0','0']
        if active:
            assert int(after['status'][1].split()[0])>int(before['status'][1].split()[0])
            vm.sh('for i in $(seq 80); do [ "$(cat '+md+'/sync_action)" = idle ] && break; sleep 1; done && echo system >'+md+'/sync_speed_max')
            back=snap()
            log('restored',idx=idx,md=back)
            assert back['status']==idle""")
    patch("        dst.unlink()", """        assert [x['event'] for x in data]==['begin']+['eligible','submit','recv','sink']*len(submits)+['end']
        assert all(int(x['status'])==0 for x in data)
        dst.unlink()""")
    patch("    log('close')", """    log('close',allocated_B=allocated(w))""")
    compile(src, 'p4-guest-b03', 'exec')
    return src


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['plan', 'run'])
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--freeze-sha256', required=True)
    parser.add_argument('--plan-sha256')
    args = parser.parse_args()
    out = args.out.resolve()
    assert out.is_relative_to(Path('out/lab-results/sim-07').resolve())
    assert re.fullmatch('[a-f0-9]{64}', args.freeze_sha256)
    os.umask(0o077)
    src = compose()
    plan = dict(session=out.name, order=list(map(list, ORDER)), freeze_sha256=args.freeze_sha256,
                driver_sha256=hashlib.sha256(src.encode()).hexdigest(),
                adapter_sha256=sha(Path(__file__)), inputs=PINS, client_buffer_B=1048576,
                bytes=49 << 20, md_cap_KiB_s=32768, fit=False)
    pin = out / 'plan.json'
    if args.action == 'plan':
        out.mkdir(exist_ok=True)
        with pin.open('x') as f:
            print(json.dumps(plan, sort_keys=True, indent=2), file=f)
        print(sha(pin))
        return
    assert sha(pin) == args.plan_sha256 and json.loads(pin.read_text()) == plan
    os.environ.update(A=str(A.resolve()), H=str(out), T=str(TREE.resolve()), LABEL='b03')
    space = dict(__file__=str(F6/'g1.py'), ORDER=ORDER, F6=F6.resolve(),
                 allocated=allocated, sparse_copy=sparse_copy)
    exec(compile(src, 'p4-guest-b03', 'exec'), space)


if __name__ == '__main__':
    main()
