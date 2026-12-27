#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run the historical H3 safety cases against the *production* poll body."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import runpy
import subprocess as sp
import sys
import tempfile

GUARDS = '8862a08a48305f1b35a0b4e94f209da9ad6551fb:tools/ethernet-consolidation/guards/'
MEM = '29214f170259a58575da8ffac3a038b355db3cd1:tools/kirkwood-sim/mem01/driver/'
R5 = '9f4f3725be36c198c47c5e835ca22c55e9f7131d:tools/rc-int-01/ethernet/r5/'
DRIVER = '8686333b897d10e6ce4a6503f9dad0fc454e607c0fff950aa093466bda5b342a'
SHIM = """
#define __iomem
#define INT_MASK 0x68
static unsigned completions, writes, masks[2][32], port_id;
static bool grant = true;
#undef napi_complete_done
#define napi_complete_done(n,done) (!hard ? (completions++, grant) : (abort(),false))
#define writel(v,p) do { \\
    assert(!hard && grant && (v) == (0x1234U << port_id)); \\
    assert((p) == (void *)((char *)&masks[port_id] + INT_MASK)); \\
    writes++; \\
} while (0)
"""
# The synthetic port has one ring. Run the same code with two independent
# register addresses and masks. Explicit repolls emulate the NAPI core.
CHECKS = """
int main(void)
{
    g=&port;
    for (port_id=0;port_id<2;port_id++) {
        setup(1500);
        soft=true;
        unsigned c=completions, w=writes;
        grant=false;
        inject(1,64,OK);
        assert(poll(64)==1 && completions==c+1 && writes==w);
        grant=true;
        assert(!poll(64) && writes==w+1);
        inject(1,64,OK);
        assert(poll(1)==1 && completions==c+2 && writes==w+1);
        assert(!poll(64) && writes==w+2);
        grant=false;
        inject(1,64,OK);
        fail_map=true;
        assert(poll(64)==1 && port.oom && port.rx_oom.pending && writes==w+2);
        zero_budget();
        fire();
        grant=true;
        assert(!poll(64) && !port.oom && writes==w+3);
        assert(delivered==3 && !contexts && !blocked_irqs);
        stop();
        clear();
    }
    printf("{\\"requests\\":%u,\\"writes\\":%u}\\n",completions,writes);
}
"""


def git(name):
    return sp.check_output(['git', 'show', name], cwd=Path(__file__).parent).decode()


def run(args, temp):
    source = args.driver.read_text()
    if sha256(source.encode()).hexdigest() != DRIVER:
        raise ValueError('driver')
    guards, mem = temp/'guards', temp/'mem/driver'
    guards.mkdir()
    mem.mkdir(parents=True)
    for name in ('check.py', 'split.py', 'inject.h', 'cases.c'):
        (guards/name).write_text(git(GUARDS+name))
    shim = git(MEM+'shim.h').replace('int int_mask,rxq_count', 'void *base; int int_mask,rxq_count')
    # Use valid MMIO address arithmetic even with host sanitizers.
    (mem/'shim.h').write_text(shim + SHIM)
    (mem/'host.c').write_text(git(MEM+'host.c').replace(
        'int ret = mv643xx_eth_poll', 'port.base = &masks[port_id]; port.int_mask = 0x1234U << port_id;\n'
        '    int ret = mv643xx_eth_poll'))
    sys.path.insert(0, str(guards))
    check = runpy.run_path(str(guards/'check.py'))['check']
    cases = guards/'cases.c'
    orig = cases.read_text()
    prefix = orig.partition('int main(void)')[0]
    retry = git(R5+'retry.c')
    result = {}
    for kind, body in [('rx_tx', orig), ('retry', prefix+retry),
                       ('denied', prefix+retry.partition('int main(void)')[0]+CHECKS)]:
        cases.write_text(body)
        values = check(source, 3, temp, temp/'mem')
        if kind != 'rx_tx':
            values.pop('mtu_reopens')
        expected = dict(values)
        expected.pop('driver_sha256')
        if kind == 'rx_tx':
            hist = json.loads(git(GUARDS+'host.json'))['H3']
            hist.pop('driver_sha256')
            if hist != expected:
                raise ValueError('historical drift')
        if args.arm_cc:
            sp.run([args.arm_cc, '-static', '-std=gnu11', '-O1', '-DSTAGE=3', '-DR0',
                    '-o', temp/'arm', temp/'host.c'], check=True)
            out = json.loads(sp.check_output([args.qemu, '-cpu', 'arm926', temp/'arm'], timeout=30))
            expected.pop('mtu_reopens', None)
            if out != expected:
                raise ValueError('ARM drift')
        result[kind] = values
    return result


if __name__ == '__main__':
    cli = argparse.ArgumentParser()
    cli.add_argument('driver', type=Path)
    cli.add_argument('--arm-cc')
    cli.add_argument('--qemu')
    with tempfile.TemporaryDirectory() as work:
        print(json.dumps(run(cli.parse_args(), Path(work)), indent=2))
