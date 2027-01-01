"""Measure checked visits to the original H3 division routine. No kernel link."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from build import digest, require, run

OBJ = {
    'net/ipv4/tcp_input': ('tcp_update_pacing_rate', 'tcp_ack', 'tcp_init_transfer',
                           'tcp_finish_connect', 'tcp_rcv_state_process', '__div64_32'),
    'net/ipv4/tcp_output': ('tcp_pace_kick', 'tcp_pacing_check', 'tcp_update_skb_after_send',
                            'tcp_write_xmit', 'tcp_small_queue_check', 'tcp_tso_segs',
                            '__tcp_transmit_skb', 'tcp_send_loss_probe',
                            'tcp_xmit_retransmit_queue', 'div_u64_rem'),
    'net/ipv4/tcp_cubic': ('cubictcp_acked',),
    'net/core/sock': ('sk_setsockopt', 'sk_clone_lock'),
    'arch/arm/lib/div64': ('__do_div64',),
}
SRC = (['arch/arm/lib/div64.S', 'arch/arm/include/asm/div64.h', 'include/net/tcp.h',
        'include/net/sock.h', 'include/net/inet_connection_sock.h', 'net/ipv4/tcp.c',
        'net/ipv4/tcp_ipv4.c', 'net/ipv4/tcp_timer.c', 'net/ipv4/tcp_minisocks.c',
        'net/ipv4/inet_connection_sock.c', 'kernel/time/Kconfig', 'kernel/Kconfig.hz',
        'kernel/sched/features.h', 'kernel/time/tick-sched.c', 'kernel/time/hrtimer.c',
        'drivers/clocksource/timer-orion.c']
       + [base+'.c' for base in OBJ if base.startswith('net/')])
FIELDS = ('HZ', 'HZ_PERIODIC', 'PREEMPT_NONE', 'NO_HZ', 'NET_SCHED', 'TCP_CONG_CUBIC',
          'HIGH_RES_TIMERS', 'SCHED_HRTICK', 'TICK_ONESHOT')


def inspect(objects, work, cross):
    reports = {}
    for base, names in OBJ.items():
        path = objects/(base+'.o')
        listing = run(cross+'objdump', '-dr', path)
        (work/(path.stem+'.asm')).write_text(listing)
        info = {}
        for name in names:
            m = re.search(r'^[0-9a-f]+ <'+name+r'>:\n(.+?)(?:\n\n|\Z)', listing, re.M | re.S)
            require(m is not None, name)
            text = m[1]
            insns = re.findall(r'^\s*[0-9a-f]+:\s+[0-9a-f]{8}\s+([^\n]+)', text, re.M)
            callees = sorted(set(re.findall(r'\bbl\w*\s+[0-9a-f]+ <(\w+)>', text)
                                  + re.findall(r'R_ARM_(?:CALL|JUMP24)\s+(\w+)', text)))
            info[name] = dict(insns=sum(not i.startswith('.') for i in insns),
                              divisions=[s for s in callees if 'div' in s],
                              related=[s for s in callees if s in {f for v in OBJ.values() for f in v}
                                       or 'hrtimer' in s])
        reports[base] = dict(sha256=digest(path), functions=info)
    return reports


def division(objects, work, cross, qemu):
    # For actual payload length and effective pacing rate, not wire bytes or cap.
    cases = [dict(kind='payload_ns', B=n, dividend=n*10**9, divisor=rate)
             for n in (1448, 28960, 65160)
             for rate in [b*2**20 for b in (64, 80, 96, 110, 112, 128)] + [100000000, 125000000]]
    cases += [dict(kind='cubic_rate_Bps', cwnd=10, ratio=200, mss=1448,
                   dividend=1448*80000*200*10, divisor=8*rtt) for rtt in (250, 256, 500, 1000)]
    src = ['.syntax unified', '.arm', '.global _start, __div0', '_start:']
    for case in cases:
        n, d = case['dividend'], case['divisor']
        q, r = divmod(n, d)
        case.update(quotient=q, remainder=r)
        src.extend([f'ldr r0,={n & 0xffffffff}', f'ldr r1,={n >> 32}', f'ldr r4,={d}',
                    'bl __do_div64'])
        for reg, expected in ((2, q & 0xffffffff), (3, q >> 32), (1, r)):
            src.extend([f'ldr r5,={expected}', f'cmp r{reg},r5', 'bne __div0'])
    src.extend(['mov r0,#0', 'mov r7,#1', 'svc #0', '__div0:',
                'mov r0,#1', 'mov r7,#1', 'svc #0', ''])
    (work/'test.S').write_text('\n'.join(src))
    run(cross+'gcc', '-static', '-nostdlib', '-marm', '-march=armv5te', '-o', 'test',
        'test.S', objects/'arch/arm/lib/div64.o', cwd=work)
    nm = run(cross+'nm', '-S', work/'test')
    begin, size = (int(s, 16) for s in re.search(r'(\w+) (\w+) T __do_div64$', nm, re.M).groups())
    run(qemu, '-cpu', 'arm926', '-one-insn-per-tb', '-d', 'exec,nochain', '-D', 'test.log',
        './test', cwd=work)
    visits = []
    for pc_hex in re.findall(r'\[\w+/(\w+)/', (work/'test.log').read_text()):
        pc = int(pc_hex, 16)
        if pc == begin:
            visits.append(0)
        if begin <= pc < begin+size:
            visits[-1] += 1
    require(len(visits) == len(cases), 'QEMU TB shape')
    for case, n in zip(cases, visits):
        case['pc_visits'] = n
    return cases


def configuration(objects, root, work, cross):
    alternate = work/'hr'
    alternate.mkdir()
    original = objects/'.config'
    require(digest(original) == 'e6f1dd0846f208efe38330dc95c6bc0ce3b46c450e68a847b108ae424d547d06', 'H3 config')
    config = alternate/'.config'
    shutil.copyfile(original, config)
    run(root/'scripts/config', '--file', config, '-e', 'HIGH_RES_TIMERS')
    run('make', '-s', '-C', root, 'O='+str(alternate), 'ARCH=arm', 'CROSS_COMPILE='+cross,
        'olddefconfig')

    def read(path):
        return dict(re.findall('^CONFIG_(\\w+)=(.*)$', path.read_text(), re.M))
    baseline, new = read(original), read(config)
    delta = {k:new.get(k, 'n') for k in set(baseline) | set(new) if baseline.get(k) != new.get(k)}
    require(delta == {'TICK_ONESHOT':'y', 'HIGH_RES_TIMERS':'y', 'SCHED_HRTICK':'y'}, 'HR delta')
    return dict(baseline={k:baseline.get(k, 'n') for k in FIELDS},
                original=digest(original), hr=digest(config), delta=delta)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('lab', type=Path)
    parser.add_argument('root', type=Path, help='private REF source view produced by build.py')
    parser.add_argument('dest', type=Path)
    opt = parser.parse_args()
    work = opt.dest.resolve()
    work.mkdir()
    os.environ['TMPDIR'] = str(work)
    cross, qemu = os.environ['CROSS_COMPILE'], os.environ['QEMU']
    objects = opt.lab.resolve()/'eth-06/a/napi96/a/obj'
    root = opt.root.resolve()
    report = dict(sources={s:digest(root/s) for s in SRC},
                  vmlinux=digest(objects/'vmlinux'), configuration=configuration(objects, root, work, cross),
                  arm=inspect(objects, work, cross), qemu=run(qemu,'--version').splitlines()[0],
                  division=division(objects, work, cross, qemu))
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
