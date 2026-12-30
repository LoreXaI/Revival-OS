#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare BusyBox builds on the same simulated healthy cycle, never on a NAS."""
import argparse
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

import fixture as f


def count(home):
    births = []
    pids = set()
    for path in home.glob('fork.*'):
        parent = path.suffix[1:]
        pids.add(parent)
        for line in path.read_text().splitlines():
            f.require('(INJECTED)' not in line, 'unexpected network operation')
            if re.match(r'^\S+ (?:v?fork|clone3?)\(', line) and re.search(r'= \d+$', line):
                births.append((line.split()[0], parent, line.split()[-1]))
    births.sort()
    f.require(len(set(t for t, _, _ in births)) == len(births), 'ambiguous order')
    children = {c for _, _, c in births}
    f.require(len(births) == len(children) and children < pids, 'missing child')
    root, = pids - children
    # The first direct child with descendants is the check subshell.
    offset = next(i for i, t in enumerate(births) if t[1] != root)-1
    f.require(offset in (4, 5), 'unrecognized startup')
    ids = {root: 0}
    parents = []
    for _, pid, child in births[offset:]:
        ids[child] = len(ids)
        parents.append(ids[pid])
    return offset, parents


def replay(box, profile, active):
    f.require(box.name == 'busybox' and re.fullmatch(r'/[a-zA-Z0-9._/-]+', str(box)) and
              len(str(box)) < 180 and box.is_file(), 'absolute busybox path')
    with tempfile.TemporaryDirectory() as tmp:
        home = Path(tmp)
        with f.render(home, f.sources(profile)):
            # Use these actual applets, including readlink in command substitution.
            for path in home.rglob('*'):
                if path.is_symlink() and path.parent == home/'bin':
                    path.unlink()
                    path.symlink_to(box)
                elif path.is_file() and not path.is_symlink() and path.read_bytes().startswith(b'#!/bin/busybox sh'):
                    source = path.read_text().replace('#!/bin/busybox sh', f'#!{box} sh')
                    source = source.replace('fake-readlink "/proc/$pid/exe"', f'readlink "{home}/proc/$pid/exe"')
                    path.write_text(source)
            (home/'bin/readlink').symlink_to(box)
            target = home/'proc/321/exe'
            target.parent.mkdir(parents=True)
            target.symlink_to(home/'usr/sbin/smbd')
            snap = home/'run/revival-supervision/snapshot'
            before = snap.stat()
            args = ['strace','-qq','-ff','-ttt','-s','512','-e','trace=process,socket,connect',
                    '-e','inject=socket,connect:error=EPERM','-o','fork','./test','run']
            run = subprocess.run(args, cwd=home, env={'PATH': str(home/'bin')},
                                 executable=shutil.which('strace'), capture_output=True, timeout=10)
            f.require(not run.returncode and not run.stdout and not run.stderr and
                      snap.stat().st_ino == before.st_ino and snap.read_bytes() ==
                      b'mode=normal\nraid=healthy\n', 'unexpected fixture effect')
            startup, parents = count(home)
            ids, expected, omitted = {}, [], []
            for row in f.expected(profile):
                if active and row['proposed'] == 'mkdir -p':
                    omitted.append(row['id'])
                    continue
                ids[row['id']] = len(ids)
                if row['creator'] is not None:
                    expected.append(ids[row['creator']])
            f.require(parents == expected and startup == 5-int(active), 'unexpected tree')
            return dict(startup=startup, cycle=len(parents), omitted=omitted, creators=parents)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    args = parser.parse_args()
    base = args.directory.resolve()
    data = {}
    for name in ['ref', 'solo', 'stand', 'nf']:
        directory = base/name
        config = set((directory/'.config').read_text().splitlines())
        for option, value in [('SH_STANDALONE', name in ('stand','nf')),
                              ('SH_NOFORK', name in ('solo','nf')), ('PREFER_APPLETS', False)]:
            f.require(('CONFIG_FEATURE_'+option+'=y' in config) == value, 'wrong options')
        f.require(not any(line.startswith('CONFIG_ASH_SLEEP=') for line in config), 'sleep')
        data[name] = {profile: replay(directory/'busybox', profile, name == 'nf')
                      for profile in ('ref', 'combined')}
    print(json.dumps(data, sort_keys=True, indent=2))


if __name__ == '__main__':
    main()
