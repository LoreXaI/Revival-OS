#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Run the real patched process_checks in the pinned synthetic MEM-04C fixture."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess as sp

import module

HERE = Path(__file__).resolve().parent
SIM = '295f13f24b0ab5d30ae929c0906ff4b455eb888c'
MD = 'drivers/md/raid1.c'
BM = 'lib/bitmap.c'
PINS = {
    MD: '2b3105f8fdb2005a36ad3fe5dce3c1525f293bc583eb9a208144b06d148a8d00',
    BM: 'c616e82207126892621e6285f1d29690b1da0c8f167cab3b9ec898b559942806',
    'page.c': '11bcaba6a834762375ffd4b1ee56ca7f6d6b742db9f897919ea9297e47a178f4',
    'decision.h': 'afb3bb13144978bc5b8220636e79be050d1bcc13670e4d46a6e29535c1e22bd7',
}
COMMON = '-fno-strict-aliasing -fno-builtin -Wall -Wextra -Werror -fno-stack-protector'.split()
HOST = '-O2 -fsanitize=address,undefined -fno-sanitize-recover=all -no-pie'.split()
ARM = ('-Os -march=armv5te -mfloat-abi=soft -marm -mtune=xscale -mapcs '
       '-mno-sched-prolog -fno-omit-frame-pointer -fconserve-stack -static').split()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def run(*cmd, **kwargs):
    return sp.check_output(list(map(str, cmd)), timeout=120, **kwargs)


def replace(code, before, after):
    if code.count(before) != 1:
        raise ValueError(before)
    return code.replace(before, after)


def fixture(tree, dest):
    code = {}
    for name, pin in PINS.items():
        data = ((tree / name).read_bytes() if '/' in name else
                run('git', '-C', HERE, 'show', SIM + ':tools/kirkwood-sim/mem04c/' + name))
        if sha(data) != pin:
            raise ValueError(name)
        code[name] = data.decode()
    page, decision = code['page.c'], code['decision.h']
    (dest / 'prefix.inc').write_text(page[:page.index('/* Return only inequality.')])
    bounds = page[page.index('static void test(void)'):page.index('#ifdef EXTRACTED_MD')]
    (dest / 'bounds.inc').write_text(bounds)
    bitmap = code[BM]
    i = bitmap.index('bool __bitmap_equal(')
    (dest / 'bitmap.inc').write_text('FN '+bitmap[i:bitmap.index('\n}', i)+2] + '\n')
    devices = decision[:decision.index('#define memcmp active')]
    # H3 recovery field at byte 384 in ARM. Simulate the SYNC and REQUESTED
    # bits for both operations, and set CHECK only for the check cases.
    devices = replace(devices, 'MD_RECOVERY_CHECK 0', 'MD_RECOVERY_CHECK 9')
    devices = replace(devices, 'int resync_mismatches,recovery;',
                      'int resync_mismatches; unsigned char pad[376]; int recovery;')
    (dest / 'devices.inc').write_text(replace(devices, 'static predicate active;', ''))
    tests = decision[decision.index('static void decision_test'):]
    # Same oracle, exercise every sector count and one implementation per ELF.
    tests = replace(tests, '    const int sizes[]={1,7,8,9,15,16,63,64,127,128};\n', '')
    tests = replace(tests, 'for(int s=0;s<10;s++)', 'for(int s=1;s<=128;s++)')
    tests = replace(tests, 'for(int k=0;k<COUNT;k++) {', '{')
    tests = replace(tests, '.recovery=check', '.recovery=0x180|(check<<MD_RECOVERY_CHECK)')
    tests = replace(tests, 'active=methods[k];', 'fallback=0;')
    tests = replace(tests, 'process_checks(&r);', 'process_checks(&r); policy(check,mode,n);')
    (dest / 'decisions.inc').write_text(tests.replace('sizes[s]', 's'))
    return code[MD]


def negative_controls(od, binary, words, calls):
    # Exercise the verifier without executing modified code.
    for modified, mapping in (
        ([words[0] ^ 1, *words[1:]], calls),
        (words, {**calls, min(calls): 'reference'}),
    ):
        try:
            module.verify(od, binary, modified, mapping)
        except ValueError:
            continue
        raise ValueError('verifier missed a changed instruction or destination')


def exercise(args):
    os.umask(0o077)
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    base = fixture(args.linux, out)
    report = dict(sources=PINS, mem04c=SIM, flags=dict(common=COMMON, host=HOST, arm=ARM),
                  cc=run(args.cc, '-dumpfullversion').decode().strip(),
                  gcc=run('gcc', '-dumpfullversion').decode().strip(),
                  qemu=run(args.qemu, '--version').decode().splitlines()[0], variants={})
    od = args.cc.removesuffix('gcc') + 'objdump'
    for variant in ('REF', 'BITMAP', 'C4', 'LDMIA'):
        work = out / variant
        work.mkdir()
        src = work / 'raid1.c'
        src.write_text(base)
        row = report['variants'][variant] = {}
        if variant != 'REF':
            patch = (HERE.parent / (variant+'.patch')).read_bytes()
            row['patch_sha256'] = sha(patch)
            run('patch', '-F0', '--batch', '--forward', src, input=patch)
        text = src.read_text()
        row['raid1_c_sha256'] = sha(src.read_bytes())
        pos = text.index('static void process_checks(')
        start = text.index('static noinline bool raid1_different(') if variant != 'REF' else pos
        checks = text[start:text.index('\n}', pos)+2]+'\n'
        (work / 'checks.inc').write_text(checks)
        compiled = args.modules / variant
        ko = compiled / 'raid1.ko'
        if sha(ko.read_bytes()) != module.MODULES[variant] or src.read_bytes() != (compiled / MD).read_bytes():
            raise ValueError(variant + ' module or source')
        row['module_sha256'] = module.MODULES[variant]
        modes = [
                ('host', 'gcc', HOST, []), ('arm926', args.cc, ARM, [args.qemu, '-cpu', 'arm926'])]
        if variant != 'REF':
            words, calls = module.extract(od, variant, ko, work)
            (work / 'process.inc').write_text(text[pos:text.index('\n}', pos)+2]+'\n')
            modes.append(('module', args.cc, ARM, [args.qemu, '-cpu', 'arm926']))
        for platform, compiler, flags, prefix in modes:
            binary = work / platform
            optimized = variant != 'REF' and (variant != 'LDMIA' or platform != 'host')
            options = ['-DFAST='+str(int(optimized)), '-D'+variant]
            if platform == 'host' and variant == 'LDMIA':
                options.append('-Wno-unused-parameter')
            if platform == 'module':
                options.extend(['-DMODULE_BODY', work/'helper.S'])
            run(compiler, *COMMON, *flags, *options, '-I', work, '-I', out,
                HERE/'verify.c', '-o', binary)
            if platform == 'module':
                row['linked'] = module.verify(od, binary, words, calls)
                negative_controls(od, binary, words, calls)
            logs = run(*prefix, binary).decode()
            (work / (platform+'.log')).write_text(logs)
            fields = logs.split()
            result = dict(zip(fields[::2], map(int, fields[1::2])))
            if result != dict(predicates=159746, MEM04C=159746, extra=7,
                              fast=8203 if optimized else 0, abi=4 if prefix else 0,
                              decisions=1790, repair_cases=895, compared=7008):
                raise ValueError(logs)
            row[platform] = result
            print(variant, platform, result, flush=True)
    (out / 'report.json').write_text(json.dumps(report, indent=2, sort_keys=True)+'\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--linux', type=Path, required=True)
    parser.add_argument('--modules', type=Path, required=True)
    parser.add_argument('--cc', required=True)
    parser.add_argument('--qemu', required=True)
    parser.add_argument('--out', type=Path, required=True)
    exercise(parser.parse_args())
