"""Read-only replay of one reduced target with the pinned DMA2 fixtures.

Usage: python3 -B reduced/dma_replay.py TARGET NEW_DIR [--qemu-arm PATH]
Use the same CC (cross GCC) as the target and an executable private TMPDIR.
No live interface, no physical access. Host fixtures are sequential.
"""
import argparse
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess as sp

HERE = Path(__file__).resolve().parent
OLD = HERE.parent / 'dma2'
prior = runpy.run_path(str(OLD / 'replay.py'))
digest = prior['digest']
require = prior['require']


def replace(text, old, new):
    require(text.count(old) == 1, old)
    return text.replace(old, new)


def gate_test(out, shmem, unified):
    # Same extraction as dma2/gate_source, but from the actual patched file.
    gate = (HERE / 'gate.inc').read_text()
    if unified:
        require(digest(shmem.encode()) ==
                '209036217b170a1212b2cfc8a24c0932487578e46af06bece62b732aa52a4f57',
                'unexpected unified source')
        start = shmem.index('/* Private laboratory gate.')
        end = 'EXPORT_SYMBOL_GPL(shmem_rx_withdraw);'
        gate = shmem[start:shmem.index(end, start)+len(end)]
    require(shmem.count(gate) == 1, 'unexpected compiled gate source')
    sections = (
        ('unsigned int revival_cb_mode(struct net_device *dev)\n{', 'EXPORT_SYMBOL_GPL(revival_rx_vector)'),
        ('static int rx_open(', 'static bool rx_file_ok('),
        ('static ssize_t rx_arm(', 'static const struct proc_ops rx_ops'),
        ('static int __init rx_init(', 'late_initcall(rx_init)'),
    )
    text = '\n'.join(gate[gate.index(a):gate.index(b)] for a,b in sections)
    (out / 'gate.inc').write_text(text)
    test = replace((OLD / 'gate.c').read_text(), '"revival_rx2"', '"revival_rx2r"')
    test = replace(test, '    reject((struct rx_select){.mode=33',
                   '    reject((struct rx_select){.mode=25, .fd=7}, -EINVAL);\n'
                   '    reject((struct rx_select){.mode=33')
    test = replace(test, 'check(snap[1] == m', 'check(snap[0] == 0x52583252 && snap[1] == m')
    if unified:
        test = replace(test, 'static bool admin, rx_owned;', """static bool admin;
static atomic_t revival_rxra_owner;
#define rx_owned revival_rxra_owner
#define atomic_cmpxchg_acquire(p,a,b) __sync_val_compare_and_swap(p,a,b)
#define atomic_set_release(p,v) __atomic_store_n(p,v,__ATOMIC_RELEASE)""")
        test = replace(test, 'check(rx_ctl && !rxpage_lock', 'check(!rx_ctl && !rxpage_lock')
    (out / 'gate.c').write_text(test)
    sp.run(['cc','-std=gnu11','-O2','-Wall','-Wextra','-Werror','-Wno-unused-parameter',
            '-Wno-sign-compare','-fsanitize=undefined','-fno-sanitize-recover=all',
            'gate.c','-o','gate'], cwd=out, check=True)
    stats = json.loads(sp.check_output(['./gate'], cwd=out, timeout=10))
    require(stats == dict(initialization_cases=3,lookups=61,invalidated=16,drains=20,rejected=14),
            'gate regression')
    stats.update(gate_sha256=digest(gate.encode()), extracted_sha256=digest(text.encode()))
    return stats


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('target', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--qemu-arm', type=Path)
    parser.add_argument('--unified', action='store_true')
    args = parser.parse_args()
    base = json.loads((HERE.parent / 'dma/result.json').read_text())
    reference = json.loads((OLD / 'result.json').read_text())
    prior['verify'](reference)
    rel = prior['rel']
    target, out = args.target.resolve(strict=True), args.output.resolve()
    src = target / 'src' / (rel+'.c')
    obj = target / 'obj' / (rel+'.o')
    require(digest(src.read_bytes()) == reference['source'], 'source differs from RX2')
    require(digest(obj.read_bytes()) == reference['object'], 'object differs from RX2')
    require(target not in out.parents, 'separate workspace')
    out.mkdir(mode=0o700)
    gate = gate_test(out, (target / 'src/mm/shmem.c').read_text(), args.unified)
    host = prior['check_adapter'](src.read_text(), out, base)
    require(host == reference['host'], 'driver regression')
    report = dict(gate=gate, host=host, source=reference['source'], object=reference['object'],
                  helper_sha256=reference['helper_sha256'], arm_copy=None,
                  coverage='host adapters with simulated ownership and MMIO, no physical coherence timing')
    if args.qemu_arm:
        cc = os.environ['CC']
        asm = sp.check_output([cc.removesuffix('gcc')+'objdump','-dr',obj], text=True)
        shutil.copyfile(obj, out / 'mv643xx_eth.o')
        arm = prior['dma']['arm_copy'](cc,out,asm,args.qemu_arm.resolve(strict=True))
        require(arm['helper_sha256'] == report['helper_sha256'], 'helper differs from RX2')
        report['arm_copy'] = arm
    print(json.dumps(report, sort_keys=True, indent=2))


if __name__ == '__main__':
    os.umask(0o077)
    main()
