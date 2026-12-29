#!/usr/bin/env python3
"""Replay trusted 96 Kbuild inputs in an empty private tree. Never install."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shlex
import subprocess as sp

HERE = Path(__file__).resolve().parent
MD = Path('drivers/md')
TAGS = ('REF', 'C4', 'LDMIA', 'LDMIA-R', 'LDMIA-U', 'LDMIA-R-U', 'C4-R')
PINS = {
    'md-mod': '49d31b9489efe34fa69d70c2446d51f668d745d18bfd0eda290f3286a409247f',
    'REF': '017fd7f2f4536cc85999a25dcfb543bb4effbc64737bba65c945603f5e0de073',
    'LDMIA': 'f0c88ebc429789028ccc377d7a8c728cb8c64af87a254ed7ece925d5bdd9016e',
    'C4': 'ec36bd659e35f6daae067df0260eb43bbebb4c3763a7d62a557fa961d97ed062',
}
SOURCES = {'md.c': 'a35c725362a78ab10d8df88ec8b8823107c49895931f9a8905f97bde1112ced1',
           'raid1.c': '2b3105f8fdb2005a36ad3fe5dce3c1525f293bc583eb9a208144b06d148a8d00'}


def require(ok, label):
    if not ok:
        raise ValueError(label)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(cwd, *args):
    sp.run(args, cwd=cwd, check=True)


def build(obj, src, dest):
    def cmd(name):
        line = (obj / MD / ('.' + name + '.cmd')).read_text().splitlines()[0]
        return shlex.split(line.split(' := ', 1)[1])

    cross = cmd('md.o')[0].removesuffix('gcc')
    config = sha(obj / '.config')
    require(config == 'e6f1dd0846f208efe38330dc95c6bc0ce3b46c450e68a847b108ae424d547d06', 'H3')
    for name, digest in SOURCES.items():
        require(sha(src / MD / name) == digest, name)
    require((obj / MD / 'md-mod.mod').read_text().split() ==
            ['drivers/md/md.o', 'drivers/md/md-bitmap.o'], 'MD objects')
    inputs = ['Module.symvers', 'arch/arm/boot/zImage', 'vmlinux', '.module-common.o',
              'scripts/module.lds', 'drivers/md/md-bitmap.o', 'drivers/md/md-mod.mod.o',
              'drivers/md/raid1.mod.o', 'scripts/mod/modpost']
    variants, abi, patches = {}, {}, {}
    report = dict(config=config, sources=SOURCES, variants=variants, patches=patches,
                  inputs={s: sha(obj / s) for s in inputs},
                  compiler=sp.check_output([cross+'gcc', '--version'], text=True).splitlines()[0])
    dest.mkdir()
    sym = (obj / 'Module.symvers').read_text().splitlines(keepends=True)
    base = dest / 'base.symvers'
    base.write_text(''.join(s for s in sym if s.split()[2] not in
                            ('drivers/md/md-mod', 'drivers/md/raid1')))
    identities = {}
    for tag in TAGS:
        d = dest / tag
        (d / MD).mkdir(parents=True)
        for f in SOURCES:
            (d / MD / f).write_bytes((src / MD / f).read_bytes())
        algo, *extras = tag.split('-')
        for change in ([algo] if algo != 'REF' else []) + extras:
            path = (HERE if change in extras else HERE.parent / 'raid1-opt-01') / (change+'.patch')
            patches[change] = sha(path)
            run(d, 'patch', '--batch', '--fuzz=0', '-p1', '-i', path)
        for stem in ('md', 'raid1'):
            cc = cmd(stem+'.o')
            require(cc[-4:-1] == ['-c', '-o', 'drivers/md/'+stem+'.o'], stem)
            old = str(Path(cc[-1]).parents[2])
            flags = [x.replace(old, str(src)) for x in cc[:-4] if not x.startswith('-Wp,')]
            require('-fno-strict-aliasing' in flags and '-march=armv5te' in flags, 'flags')
            out = d / MD / (stem+'.o')
            run(obj, *flags, '-fmacro-prefix-map='+str(d)+'/=', '-c', '-o', out, out.with_suffix('.c'))
            if tag == 'REF':
                require(sha(out) == sha(obj / MD / out.name), stem+' reference')
        ld = cmd('md-mod.o')
        require(ld[-3] == '-o', 'partial link')
        run(obj, *ld[:-2], d/MD/'md-mod.o', d/MD/'md.o', obj/MD/'md-bitmap.o')
        run(d, obj/'scripts/mod/modpost', '-M', '-E', '-i', base, MD/'md-mod.o', MD/'raid1.o')
        variants[tag] = {}
        for module in ('md-mod', 'raid1'):
            def read(tool, *args):
                return sp.check_output([cross+tool, *args, module+'.ko'], cwd=d, text=True)
            generated = MD / (module+'.mod.c')
            require(sha(d/generated) == sha(obj/generated), module+' modpost')
            ld = cmd(module+'.ko')
            require(ld[-5:] == ['-o', 'drivers/md/'+module+'.ko', 'drivers/md/'+module+'.o',
                                'drivers/md/'+module+'.mod.o', '.module-common.o'], 'link')
            ko = d / (module+'.ko')
            full = d / MD / ko.name
            run(obj, *ld[:-4], full, full.with_suffix('.o'), *ld[-2:])
            run(d, cross+'strip', '--strip-debug', full, '-o', ko)
            if tag == 'REF':
                require(sha(full) == sha(obj / MD / ko.name), module+' reference link')
            core = module == 'md-mod'
            key = ('R' if 'R' in extras else 'md-mod') if core else algo+('-U' if 'U' in extras else '')
            require(sha(ko) == identities.setdefault(key, PINS.get(key, sha(ko))), key+' drift')
            imports = {s.split()[-1] for s in read('nm', '-u').splitlines()}
            exports = sorted(s.split()[-1] for s in read('nm', '--defined-only').splitlines()
                             if '__ksymtab_' in s)
            info = read('readelf', '-p', '.modinfo')
            if tag == 'REF':
                abi[module] = imports, exports, info
            extra = {'yield'} if key == 'R' else set()
            if key.endswith('-U'):
                extra = {'mempool_resize', 'mempool_alloc_preallocated'}
            require((imports, exports, info) == (abi[module][0] | extra, *abi[module][1:]),
                    (tag, module, imports ^ abi[module][0]))
            asm = read('objdump', '-dr')
            listing = ko.with_suffix('.S')
            listing.write_text(asm)
            for symbol in extra:
                require(asm.count('R_ARM_CALL\t'+symbol+'\n') == 1, symbol)
            if not core and algo != 'REF':
                body = re.search(r'^.*? <raid1_different[^>]*>:\n([\s\S]*?)\n\n', asm, re.M)
                require(body and 'memcmp' in body[1] and '#4096' in body[1], 'fallback')
                if algo == 'LDMIA':
                    require(len(re.findall(r'\bldm\s+r[0-9]+!', body[1])) >= 2, 'ldmia')
                (d/'predicate.S').write_text(body[0].strip()+'\n')
            note = ko.with_suffix('.note')
            run(d, cross+'objcopy', '-O', 'binary', '-j', '.note.gnu.build-id', ko, note)
            require(note.stat().st_size == 36 and note.read_bytes()[12:16] == b'GNU\0', 'note')
            variants[tag][module] = dict(sha256=sha(ko), note_sha256=sha(note),
                size=ko.stat().st_size, build_id=note.read_bytes()[16:].hex(),
                source=sha(d/MD/('md.c' if core else 'raid1.c')), listing=sha(listing),
                imports_added=sorted(extra), imports=len(imports), exports=len(exports))
            print(tag, module, ko.stat().st_size, sha(ko)[:12], sha(note)[:12], flush=True)
    require(len(set(identities.values())) == 6, 'unintended equivalence')
    require(len({tuple(m['note_sha256'] for m in v.values()) for v in variants.values()})
            == len(TAGS), 'ambiguous loaded pair')
    (dest/'modules.json').write_text(json.dumps(report, indent=2, sort_keys=True)+'\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('obj', 'src', 'dest'):
        parser.add_argument(key, type=lambda s: Path(s).resolve())
    build(**vars(parser.parse_args()))
