"""One private B05 session, using the unmodified B04 tmpfs driver as base."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import runpy

B04 = Path(__file__).resolve().parents[2] / 'sim07/guest/b04/runner.py'
if not __debug__ or hashlib.sha256(B04.read_bytes()).hexdigest() != (
        'fc2e253e4972129c6efe5035dafd0cf37d075a756a5e3d04e6211f1f96ac1656'):
    raise ValueError('B04 adapter mismatch or assertions disabled')
old = runpy.run_path(str(B04))
b03 = old['previous']
sha = b03['sha']
LIMITS = [None, 8192, 32768, 16384, None]
ORDER = [[1024, x is not None] for x in LIMITS]

SNAP = """
        raw=vm.sh('cat '+md+'/sync_action '+md+'/sync_completed '+md+'/degraded '+md+
                  '/mismatch_cnt '+md+'/sync_speed_max /sys/block/sdb/stat /sys/block/sdc/stat /proc/uptime && head -1 /proc/stat').splitlines()[-9:]
        assert len(raw)==9 and raw[8].split()[0]=='cpu'
        event=dict(start_ns=begin,end_ns=ns(),status=[v.strip() for v in raw[:4]],
                   speed_max=raw[4].strip(),sdb_stat=list(map(int,raw[5].split())),
                   sdc_stat=list(map(int,raw[6].split())),uptime_s=float(raw[7].split()[0]),
                   cpu_ticks=list(map(int,raw[8].split()[1:9])))
        assert len(event['cpu_ticks'])==8 and len(event['sdb_stat'])==len(event['sdc_stat'])==17
        return event
"""
PRE = """
        pre=snap()
        assert pre['status']==idle and pre['speed_max'].endswith(' (system)')
        target=str(LIMITS[idx])+' (local)' if active else pre['speed_max']
        if active:
            vm.sh("echo "+str(LIMITS[idx])+" >"+md+"/sync_speed_max && echo check >"+md+"/sync_action && sleep 5")
        else:
            vm.sh("sleep 5")
"""
DRAIN = """
            assert int(after['status'][1].split()[0])>=int(before['status'][1].split()[0])
            assert all(after[k][2]>before[k][2] for k in ('sdb_stat','sdc_stat'))
            previous_timeout=vm.g.timeout
            try:
                vm.g.timeout=100
                vm.sh('for i in $(seq 80); do [ "$(cat '+md+'/sync_action)" = idle ] && break; sleep 1; done && [ "$(cat '+md+'/sync_action)" = idle ] && echo system >'+md+'/sync_speed_max')
            finally:
                vm.g.timeout=previous_timeout
"""


def compose():
    src = old['compose']()

    def splice(start, stop, new):
        nonlocal src
        assert src.count(start) == src.count(stop) == 1
        left = src.index(start)
        right = src.index(stop, left)
        src = src[:left] + new + src[right:]

    splice("        raw=vm.sh('cat '+md", "    idle=['idle'", SNAP)
    splice("        assert snap()['status']==idle", "        ram('pre-'", PRE)
    splice("            assert int(after['status']", "            back=snap()", DRAIN)
    for left, right in [
        ("log('before',idx=idx,md=before,", "log('before',idx=idx,md=before,pre=pre,"),
        ("assert before['status'][2:]", "assert before['speed_max']==target\n        assert before['status'][2:]"),
        ("assert after['status'][0]", "assert after['speed_max']==target\n        assert after['status'][0]"),
        ("assert back['status']==idle", "assert back['status']==idle and back['speed_max']==pre['speed_max']"),
        ("vm.sh('cmp '+template+' /run/control.conf && rm testdata && sync && revival-smb-read-write stop')",
         "vm.sh('revival-smb-read-write stop && umount '+template+' && cmp '+template+' /run/control.conf && rm testdata && sync')"),
    ]:
        assert src.count(left) == 1
        src = src.replace(left, right)
    compile(src, 'p4-guest-b05', 'exec')
    return src


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['plan', 'run'])
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--freeze-sha256', required=True)
    parser.add_argument('--plan-sha256')
    args = parser.parse_args()
    out = args.out.resolve()
    assert out.parent == Path('out/lab-results/sim-07b/guest').resolve()
    assert re.fullmatch('[a-f0-9]{64}', args.freeze_sha256)
    os.umask(0o077)
    src = compose()
    plan = dict(session=out.name, order=ORDER, freeze_sha256=args.freeze_sha256,
                driver_sha256=hashlib.sha256(src.encode()).hexdigest(),
                adapter_sha256=sha(Path(__file__)), inputs=b03['PINS'], client_buffer_B=1048576,
                bytes=49 << 20, md_cap_KiB_s=LIMITS, lead_s=5, fit=False)
    pin = out / 'plan.json'
    if args.action == 'plan':
        out.mkdir(exist_ok=True)
        with pin.open('x') as f:
            print(json.dumps(plan, sort_keys=True, indent=2), file=f)
        print(sha(pin))
        return
    assert sha(pin) == args.plan_sha256 and json.loads(pin.read_text()) == plan
    (out/'consumed').touch(exist_ok=False)
    # Keep B03 file names inside the separate session for the original reader.
    os.environ.update(A=str(b03['A'].resolve()), H=str(out), T=str(b03['TREE'].resolve()), LABEL='b03')
    space = dict(__file__=str(b03['F6']/'g1.py'), ORDER=ORDER, LIMITS=LIMITS,
                 F6=b03['F6'].resolve(), allocated=b03['allocated'], sparse_copy=b03['sparse_copy'])
    exec(compile(src, 'p4-guest-b05', 'exec'), space)


if __name__ == '__main__':
    main()
