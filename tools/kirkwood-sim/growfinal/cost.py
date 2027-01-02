# SPDX-License-Identifier: GPL-3.0-or-later
"""Audited A32 paths on fixed H3 disassemblies. No cycle or cache model."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import sys

PINS = {
    'G512': 'cd2ed2d0cfb04c76e0be3fb2963dacf79385f87941d78bb1ff08cdf6f7714294',
    'G512-R': '661ec6f102ca587ce25f457e2e572b019e5925bdaed0c3cdd11503c554911751',
    'E256': 'b59f825d2a4fe78a3e2b5e9fa4d425e529cd4f4db409da0f3e7cf5d19fff5390',
    'E256-R': '4169cb90b7b8cd8312f1b3caff1eecc9dfd18de4466bce4e057f65cfe3d7aaa2',
}

# PCs with true ARM predicates in grow512(), in addition to unconditional
# instructions. Low free memory and insufficient clean cache for the veto.
DECISION = {
    'G512': dict(ok='64', A='e8', T='e8', C='15c 160 164', first='244',
                 renew='244', pressure='26c', prev='11c', other=''),
    'G512-R': dict(ok='218 24c', A='2cc', T='', C='340 344 348', first='428',
                   renew='428', pressure='450', prev='300', other='218'),
    'E256': dict(ok='', A='dc 288', T='dc 288', C='150 154 158', first='240 270 274',
                 renew='240 278', pressure='268 2ac 2b0', prev='110 2a0', other='68 288'),
    'E256-R': dict(ok='218', A='2c4 470', T='', C='338 33c 340', first='428 458 45c',
                   renew='428 460', pressure='450 494 498', prev='2f8 488', other='218 250 470'),
}

# S, T, X from the controlled swap 79/80. Both R objects share grow_pair.
PAIR = {'S': '68 74', 'T': '64 70 7c c0 c4', 'X': '64 70 7c cc 130 13c 14c 194'}


def path(mode, event):
    """S0 is the first 16-page miss. Other inputs in COST.md."""
    r = mode.endswith('-R')
    # The two wrappers retain the same control-flow layout within each
    # pair, relocated by the length change of grow512().
    shift = (0x5c if r else 0x64) if mode.startswith('E') else 0
    if event in ('S0', 'S'):
        if r:
            pcs = 'b10 b20 b24 b34 b54 bb0 bd0'
            pcs += ' b78 bdc bec c08 c0c c2c c3c' if event == 'S0' else ' b74 c00 c84'
        else:
            pcs = '928 934 938 948 98c 9ac'
            pcs += ' 9b8 9c8 9e4 9e8 a08 a18' if event == 'S0' else ' 9dc a5c'
        entry = 'page_cache_sync_ra'
    else:
        entry = 'page_cache_async_ra'
        if event == 'X':
            pcs = 'd38 db0 e54' if r else 'b08 b54 bf4'
        else:
            pcs = 'd38 d70 d74' if r else 'b08 b40 b44'
            if event not in ('first', 'renew'):
                pcs += ' e08' if r else ' bac'
    true = {int(pc, 16) + shift for pc in pcs.split()}
    if event not in ('S0', 'S', 'X'):
        cfg = DECISION[mode]
        pcs = cfg[event]
        if event != 'other' and not (event == 'T' and r):
            pcs += ' ' + cfg['ok']
        true.update(int(pc, 16) for pc in pcs.split())
    if r and event in PAIR:
        true.update(int(pc, 16) for pc in PAIR[event].split())
    return entry, true


def audit(mode, directory):
    raw = (directory/mode/'phase/asm.txt').read_bytes()
    if hashlib.sha256(raw).hexdigest() != PINS[mode]:
        raise ValueError(f'{mode} requires a new disassembly review')
    text = raw.decode()
    code = {int(pc, 16): (int(word, 16), op, args)
            for pc, word, op, args in re.findall(
                r'^ *([a-f0-9]+):\s+([a-f0-9]{8})\s+(\w+)\s+([^\n]*)', text, re.M)}
    entry = {name:int(pc, 16) for pc, name in re.findall(
        r'^([a-f0-9]+) <(\w+)>:', text, re.M)}

    def trace(event):
        fn, enabled = path(mode, event)
        pc = entry[fn]
        stack = []
        counts = Counter()
        calls = Counter()
        for _ in range(512):
            word, op, args = code[pc]
            cond = word >> 28 != 14
            branch = (word >> 24) & 15 == 10
            call = (word >> 24) & 15 == 11
            counts['slots'] += 1
            if cond and branch:
                counts['conditional_B'] += 1
            if cond and pc not in enabled:
                if not branch:
                    counts['skipped_nonbranch'] += 1
                pc += 4
                continue
            enabled.discard(pc)
            counts['predicate_true'] += 1
            if op.startswith(('ldr','str','stm','ldm','push','pop')):
                counts['memory_ops'] += 1
            if call:
                name = args.split('<')[1].split('>')[0]
                calls[name] += 1
                if name in ('grow512','grow_pair'):
                    stack.append(pc+4)
                    pc = entry[name]
                    continue
            elif branch:
                pc = int(args.split()[0],16)
                continue
            elif op.startswith('ldm') and 'pc}' in args:
                if not stack:
                    break
                pc = stack.pop()
                continue
            pc += 4
        else:
            raise ValueError('path did not return')
        if enabled:
            raise ValueError((mode, event, enabled))
        if calls['grow_pair'] != int(mode.endswith('-R') and event in PAIR):
            raise ValueError((mode, event, calls))
        return dict(counts, calls=dict(calls))

    results = {ev:trace(ev) for ev in ('S0','A','C','first','renew','pressure','prev','other','S','T','X')}
    # Sequential 264 MiB sample within a larger file. First page index 0,
    # no pre-existing cache, gap or withdrawal. NFS splice fragments of 16.
    total = {'S0':1,'A':1,'C':128,'first':1,'renew':495}
    for key, n in [('ordered_264_MiB',total),('swap_three_events',dict(S=1,T=1,X=1))]:
        results[key] = {metric:sum(results[k][metric]*w for k,w in n.items())
                        for metric in ('slots','predicate_true','conditional_B','memory_ops')}
    return results


if __name__ == '__main__':
    print(json.dumps({m:audit(m, Path(sys.argv[1])) for m in PINS}, indent=2, sort_keys=True))
