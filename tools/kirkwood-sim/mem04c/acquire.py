# SPDX-License-Identifier: GPL-3.0-or-later
"""Run the isolated, synthetic, network-free VersatilePB experiment explicitly."""
import json
import os
from pathlib import Path
import subprocess as sp
import sys
import time

from sim07.guest import arm926 as g

HERE = Path(__file__).resolve().parent


def acquire(lab, out, sizes):
    os.umask(0o077)
    g.require(not out.exists() and ',' not in str(out), 'choose a fresh output directory')
    out.mkdir(mode=0o700, parents=True)
    env = dict(os.environ, TMPDIR=str(out))
    p = g.inputs(lab)
    sys.path.insert(0, str(g.QK))
    from guest import seed_dtb
    p.update(source=HERE/'guest.c', fixture=HERE.parent/'mem04/storage.c',
             plan=HERE/'PLAN.md', acquire=Path(__file__))
    root = out/'fs'
    for folder in ('dev', 'proc', 'sys', 'data'):
        (root/folder).mkdir(parents=True)
    seed_dtb(p, out/'seeded.dtb')
    def run(*cmd):
        sp.run(cmd, check=True, timeout=90, env=env, stdin=sp.DEVNULL)
    run(p['cc'], *g.FLAGS, p['source'], '-o', root/'init')
    image = out/'root.ext4'
    with image.open('xb') as f:
        f.truncate(8 << 20)
    run('mkfs.ext4', '-q', '-F', '-O', '^has_journal', '-d', root, image)
    run('e2fsck', '-fn', image)
    pins = g.identity(p, out)
    plan = dict(pins=pins, flags=g.FLAGS, ram=sizes, machine=g.OPTIONS, append=g.APPEND)
    g.write(out/'plan.json', plan)
    for mem in sizes:
        case = out/str(mem)
        case.mkdir()
        disk = case/'scratch.ext4'
        with disk.open('xb') as f:
            f.truncate(224 << 20)
        run('mkfs.ext4', '-q', '-F', '-b', '4096', '-E',
            'lazy_itable_init=0,lazy_journal_init=0', disk)
        opts = g.OPTIONS.copy()
        opts[opts.index('-m')+1] = str(mem)
        log = case/'console.log'
        g.require(g.identity(p,out)==pins, 'drift')
        g.write(case/'start.json',dict(plan=g.sha(out/'plan.json'),disk=g.sha(disk),
                                      start_ns=time.time_ns()))
        with log.open('xb') as f:
            sp.run([p['qemu'], *opts, '-kernel',p['kernel'],'-dtb',out/'seeded.dtb',
                    '-drive',f'file={image},if=scsi,index=0,format=raw,snapshot=on',
                    '-drive',f'file={disk},if=scsi,index=1,format=raw,cache=writeback',
                    '-append',g.APPEND], env=env, stdin=sp.DEVNULL, stdout=f,
                   stderr=sp.STDOUT, check=True, timeout=300)
        data = log.read_bytes()
        g.require(b'MC CLOSED' in data and b'M4 FAIL' not in data and
                  g.identity(p,out)==pins, 'guest incomplete')
        with (case/'audit.log').open('xb') as audit:
            sp.run(['e2fsck','-fn',disk], env=env, check=True, timeout=60,
                   stdout=audit, stderr=sp.STDOUT)
        expected = json.loads((HERE.parents[2]/'wiki/docs/testing/evidence/mem04/v1/storage.json'
                               ).read_bytes())['series']['early']['plan']['files']
        for name in ('hot','scan'):
            dest=case/name
            sp.run(['debugfs','-R',f'dump /{name} {name}',disk],cwd=case,check=True,timeout=60)
            g.require(g.sha(dest)==expected[name], 'data drift')
            dest.unlink()
        g.write(case/'end.json',dict(end_ns=time.time_ns(), start=g.sha(case/'start.json'),
                 disk=g.sha(disk), log=g.sha(log), audit=g.sha(case/'audit.log')))
        print('sealed', mem, flush=True)


if __name__ == '__main__':
    acquire(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), [96,192,144])
