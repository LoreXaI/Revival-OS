# SPDX-License-Identifier: GPL-3.0-or-later
"""Run the actual patched refill/reclaim/poll functions with synthetic rings."""
from pathlib import Path
import subprocess as sp
import tempfile
import sys
import os
import json
from derive import derive, HERE


def sections(text):
    def part(start, end):
        i = text.index(start)
        return text[i:text.index(end, i)]
    return dict(
        layout=part('#define IS_TSO_HEADER', '/* global ****') +
               part('struct mib_counters {', '/* port register accessors') +
               part('static struct mv643xx_eth_private *rxq_to_mp', 'static void rxq_enable') +
               part('struct t0_cause {', 'static inline void t0_irq') +
               part('#define F6_ARM', 'static int f6_set'),
        data=part('static int rxq_refill(', '/* tx ******') +
             part('static int txq_reclaim(', '/* tx rate control') +
             part('static int mv643xx_eth_refill_turn(', '#ifdef CONFIG_MV643XX_ETH_T0') +
             part('static void t0_work(', 'static void t0_finish') +
             part('#ifdef CONFIG_MV643XX_ETH_T0\nstatic noinline int t0_poll_body',
                  '#ifdef CONFIG_MV643XX_ETH_T0\nstatic int mv643xx_eth_poll'))


def run(base, out):
    src = derive(base.read_bytes())
    common = ['-std=gnu11', '-O1', '-Werror', '-Wall', '-Wno-unused-variable',
              '-I.', str(HERE/'replay.c'), '-o', 'run']
    events = []
    with tempfile.TemporaryDirectory(dir=out) as folder:
        for name, body in sections(src).items():
            (Path(folder)/(name+'.h')).write_text(body)
        for align in (0, 16):
            for arch, cc, prefix in [
                ('host', ['cc','-no-pie','-fsanitize=undefined,address','-fno-sanitize-recover=all'], []),
                ('arm926', [os.environ['CC'], '-static'], [os.environ['QEMU'], '-cpu', 'arm926'])]:
                sp.run([*cc, f'-DSKB_DMA_REALIGN={align}', *common], check=True, cwd=folder)
                events.append(dict(arch=arch, realign=align, output=sp.check_output(
                    [*prefix, './run'], cwd=folder, timeout=15, text=True).strip()))
    if len(set(r['output'] for r in events)) != 1:
        raise ValueError('host/ARM replay mismatch')
    return events


if __name__ == '__main__':
    print(json.dumps(run(Path(sys.argv[1]), Path(sys.argv[2])), indent=2))
