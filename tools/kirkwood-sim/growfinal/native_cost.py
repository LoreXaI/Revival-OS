# SPDX-License-Identifier: GPL-3.0-or-later
"""Rebuild both affected A32 objects with the matching Linux file_ra_state."""
from collections import Counter
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess as sp
import sys

from . import cost, native, variants
from read04.first import require
from read04.object_arm import digest, CONFIG, SHA

CMDS = {'readahead': native.phase.CMD,
        'fadvise': 'ba93a0ae08d28a943dd6c6c507e8747bacbe42c44752f1c5c9835baf3fdad186'}
FILES = ('include/linux/fs.h', 'mm/readahead.c', 'mm/fadvise.c')


def compile_one(obj, src, work, name):
    cmd = obj/f'mm/.{name}.o.cmd'
    require(digest(cmd) == CMDS[name], 'Kbuild recipe')
    args = shlex.split(cmd.read_text().splitlines()[0].split(' := ', 1)[1])
    require(args[-3:] == ['-o', f'mm/{name}.o', str(src/f'mm/{name}.c')]
            and args[1] == f'-Wp,-MMD,mm/.{name}.o.d', 'unexpected command')
    prefix = args[0].removesuffix('gcc')
    dep = work/f'mm/{name}.d'
    args[1] = '-Wp,-MMD,' + str(dep)
    args[2:2] = ['-I' + str(work/'include'), f'-fmacro-prefix-map={work}/=']
    env = dict(os.environ, TMPDIR=str(work))
    if name == 'readahead':
        # No probe in the measured object. Verify the offsets separately.
        layout = work/'layout.c'
        layout.write_text('''#include <linux/fs.h>
static_assert(sizeof(struct file_ra_state) == 32);
static_assert(offsetof(struct file_ra_state, prev_pos) == 24);
static_assert(offsetof(struct file, f_ra) == 88);
''')
        sp.run([args[0], '-Wp,-MMD,' + str(layout.with_suffix('.d')), *args[2:-3],
                '-fsyntax-only', layout], cwd=obj, env=env, check=True)
    source = work/f'mm/{name}.c'
    binary = source.with_suffix('.o')
    sp.run(args[:-3] + ['-o', binary, source], cwd=obj, env=env, check=True)
    deps = dep.read_text().split()
    require(str(work/FILES[0]) in deps and str(src/FILES[0]) not in deps, 'wrong fs.h')
    dis = sp.check_output([prefix + 'objdump', '-dr', binary.name], cwd=binary.parent, text=True)
    asm = work/f'{name}.txt'
    asm.write_text(dis)
    text, data, bss = map(int, sp.check_output([prefix + 'size', binary], text=True).splitlines()[-1].split()[:3])
    return dict(text=text, data=data, bss=bss, binary=digest(binary), source=digest(source),
                disasm=digest(asm), static_bcond=len(re.findall(r'\tb(?:eq|ne|cs|cc|mi|pl|vs|vc|hi|ls|ge|lt|gt|le)\s', dis)))


def build(root, arm, out):
    tree = root/'out/lab-results/grow512-191/build/target2'
    obj, src = tree/'obj', tree/'src'
    require(digest(obj/'.config') == CONFIG and digest(src/FILES[1]) == SHA, 'H3')
    out.mkdir()
    native.undo(root, src, out/'Linux')
    rows = {}
    for mode in ('Linux', 'G512', 'E256', *native.NATIVE):
        w = out/mode
        if mode != 'Linux':
            for field in FILES:
                (w/field).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(src/field, w/field)
        if mode in native.NATIVE:
            sp.run(['patch', '--batch', '--fuzz=0', '-s', '-p1'], input=arm[mode]['delta'],
                   text=True, cwd=w, check=True)
            require(all((w/f).read_bytes() == (out/'Linux'/f).read_bytes()
                        for f in (FILES[0], FILES[2])), 'mismatched rollback')
            require(native.diff(out/'Linux', (w/FILES[1]).read_text(), FILES[1]) ==
                    arm[mode]['full'], 'full vs delta')
        elif mode == 'E256':
            (w/FILES[1]).write_text(variants.early((w/FILES[1]).read_text()))
        row = rows[mode] = {n:compile_one(obj, src, w, n) for n in CMDS}
        row['fs_h'] = digest(w/FILES[0])
        row['total'] = {field:sum(row[n][field] for n in CMDS)
                        for field in ('text','data','bss','static_bcond')}
        if mode == 'G512':
            require(all(row[n]['binary'] == digest(obj/f'mm/{n}.o') for n in CMDS), 'H3 mismatch')
        if mode in native.NATIVE:
            row['same_as_readahead_only'] = row['readahead']['binary'] == arm[mode]['phase']['binary']
    return dict(config=CONFIG, kbuild=CMDS, objects=rows,
                layout=dict(file_ra_state=32, prev_pos_offset=24, f_ra_offset=88))


# Predicate-true PCs for the audited inputs. The shared sync code is
# relocated by 0x230 bytes between Linux and NG/NE.
PINS = dict(cost.PINS, Linux='5b66cba242d79561609defa92281df66cbee76c1512f0e82a77388e125f99b7d',
            NG='36d53617b4ac69f05b87ea31ba459a4d4ca1b61d92d539280beb1f0f22733516',
            NE='a372ce0545223c5f95a16f3f04ffc21c7ae8d4e6269f44f778cb3db4371202a2')
ASYNC = {
    'NG': dict(A='b18 b38 b40 b9c', first='b18 b38 58 208', renew='b1c b2c 58 208',
               pressure='b1c b2c 58 230 b54 bd0', prev='b18 b38 58 e4 b54 b9c',
               other='b18 b38 b54 b9c'),
    'NE': dict(A='b18 b34 b90', first='b18 b30 58 208', renew='b10 b14 b28 58 208',
               pressure='b10 b14 b28 58 230 b48 bc4', prev='b18 b30 58 e4 b48 b90',
               other='b18 b30 b48 b90')
}


def path(mode, event):
    if mode in cost.PINS:
        return cost.path(mode, event)
    if event == 'S0':
        base = '8f0 8fc 900 910 950 970 97c 98c 9a8 9ac 9cc 9dc'
        shift = 0x230 if mode == 'Linux' else 0
        return 'page_cache_sync_ra', {int(pc, 16)-shift for pc in base.split()}
    if mode == 'Linux':
        return 'page_cache_async_ra', {0x89c}
    return 'page_cache_async_ra', {0xacc} | {int(pc, 16) for pc in ASYNC[mode][event].split()}


def audit(mode, directory):
    # As in cost.audit, follow direct branches and the local grow512 call.
    # Also enter page_cache_ra_order to include the wrapper when present.
    asm = directory/mode/'readahead.txt'
    require(digest(asm) == PINS[mode], 'revisit predicates for this disassembly')
    text = asm.read_text()
    code = {int(pc, 16): (int(word, 16), op, args)
            for pc, word, op, args in re.findall(
                r'^ *([a-f0-9]+):\s+([a-f0-9]{8})\s+(\w+)\s+([^\n]*)', text, re.M)}
    entry = {name:int(pc, 16) for pc, name in re.findall(
        r'^([a-f0-9]+) <(\w+)>:', text, re.M)}

    def trace(event):
        fn, enabled = path(mode, event)
        pc, stack = entry[fn], []
        slots = branches = true = 0
        calls = Counter()
        for _ in range(512):
            word, op, args = code[pc]
            cond = word >> 28 != 14
            branch = (word >> 24) & 15 == 10
            call = (word >> 24) & 15 == 11
            slots += 1
            branches += int(cond and branch)
            if cond and pc not in enabled:
                pc += 4
                continue
            enabled.discard(pc)
            true += 1
            if call:
                name = args.split('<')[1].split('>')[0]
                calls[name] += 1
                if name in ('grow512','page_cache_ra_order'):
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
        require(not enabled and calls['do_page_cache_ra'] == 1, (mode, event, enabled))
        return dict(slots=slots, predicate_true=true, conditional_B=branches, calls=dict(calls))

    if mode == 'Linux':
        n = dict(S0=1, A=1, renew=2111)
        events = list(n)
    else:
        n = dict(S0=1, A=1, first=1, renew=527)
        if mode in cost.PINS:
            n.update(C=128, renew=495)
        events = [*n, 'pressure','prev','other']
    rows = {ev:trace(ev) for ev in events}
    return dict(events=rows, ordered_264_MiB=dict(
        counts=n, slots=sum(w * rows[k]['slots'] for k,w in n.items()),
        conditional_B=sum(w * rows[k]['conditional_B'] for k,w in n.items())))


if __name__ == '__main__':
    root, arm, out = (Path(arg).resolve() for arg in sys.argv[1:])
    result = build(root, json.loads(arm.read_bytes()), out)
    result["paths"] = {m:audit(m, out) for m in result["objects"]}
    result["arm_sha256"] = digest(arm)
    print(json.dumps(result, indent=2, sort_keys=True))
