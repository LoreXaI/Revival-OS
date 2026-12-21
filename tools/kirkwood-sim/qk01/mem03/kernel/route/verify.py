# SPDX-License-Identifier: GPL-3.0-or-later
"""Run the 0010/0011 selectors and the healthy RAID5 read routing fixture."""
import argparse
import hashlib
import os
from pathlib import Path
import runpy
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
BIO = runpy.run_path(str(HERE.parent / 'verify.py'))
CHECK = runpy.run_path(str(HERE.parents[1] / 'check-cpu/verify.py'))
INPUTS = {
    **BIO['INPUTS'], **CHECK['INPUTS'],
    'drivers/md/raid5-cache.c': '200e048407b54f6b967c6ca4220e664ab0234f0795f36022f3031c1b3822b61e',
}


def route(work, linux):
    def section(source, start, end):
        pos = source.index(start)
        return source[pos:source.index(end, pos)]

    raid = (linux / 'drivers/md/raid5.c').read_text()
    cache = (linux / 'drivers/md/raid5-cache.c').read_text()
    header = (linux / 'include/linux/async_tx.h').read_text()
    memcpy = (linux / 'crypto/async_tx/async_memcpy.c').read_text()
    extracts = {
        'IN_CHUNK': section(raid, 'static int in_chunk_boundary(', '/*'),
        'DIRECT_BRANCH': section(raid, 'static int raid5_read_one_chunk(',
                                 '\tmd_account_bio(mddev, &raid_bio);'),
        'CACHE': section(cache, 'bool r5c_big_stripe_cached(', 'static int r5l_load_log('),
        'CHUNK': section(raid, 'static struct bio *chunk_aligned_read(', '\n}') + '\n}',
        'DISPATCH': section(raid, '\tif (rw == READ && mddev->degraded == 0 &&',
                            '\tif (unlikely(bio_op(bi) == REQ_OP_DISCARD))'),
        'FLAGS': section(header, 'enum async_tx_flags {', '/**\n * struct async_submit_ctl'),
        'COPY': section(raid, 'static struct dma_async_tx_descriptor *\nasync_copy_data(',
                        'static void ops_complete_biofill('),
        'SELECT': section(memcpy, '\t/* A preceding segment', '#endif\n\tif (device)'),
    }
    text = (HERE / 'route.c.in').read_text()
    for name, code in extracts.items():
        marker = '/* ' + name + ' */'
        if text.count(marker) != 1:
            raise ValueError(marker)
        text = text.replace(marker, code)
    (work / 'route.c').write_text(text)
    subprocess.run(['cc', '-std=gnu11', '-O1', '-Wall', '-Werror', '-Wno-unused-variable',
                    '-fsanitize=undefined', '-fno-sanitize-recover=all',
                    'route.c', '-o', 'route'], cwd=work, check=True)
    subprocess.run(['./route'], cwd=work, check=True)


def apply(directory, patch, reverse=False):
    # Both patches touch raid5.c. Accept line offsets, never missing context.
    subprocess.run(['patch', '--batch', '--no-backup-if-mismatch', '--fuzz=0',
                    '-p1', '-R' if reverse else '-N', '-i', patch], cwd=directory, check=True)


def exercise(src, work):
    root, linux = work / 'r5', work / 'linux'
    (root / BIO['PATCHES']).mkdir(parents=True)
    for name, digest in INPUTS.items():
        data = (src / name).read_bytes()
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError(name)
        (linux / name).parent.mkdir(exist_ok=True, parents=True)
        (linux / name).write_bytes(data)
    hashes = BIO['tree_hashes']
    before = hashes(root), hashes(linux)
    layers = ((BIO, HERE.parent / 'mem03-biofill.patch'), (CHECK, CHECK['OUTER']))
    for mod, patch in layers:
        apply(root, patch)
        apply(linux, root / mod['INNER'])
    for mod, _ in layers:
        mod['exercise'](work, linux)
    route(work, linux)
    for mod, patch in reversed(layers):
        apply(linux, root / mod['INNER'], reverse=True)
        apply(root, patch, reverse=True)
    if before != (hashes(root), hashes(linux)):
        raise ValueError('round trip')
    print('PASS 0010+0011 apply/revert')


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('linux', type=Path, help='Linux 6.12.119 sources before 0010/0011')
    cli.add_argument('scratch', type=Path, help='existing private work directory')
    args = cli.parse_args()
    with tempfile.TemporaryDirectory(dir=args.scratch.resolve()) as tmp:
        os.environ['TMPDIR'] = tmp
        exercise(args.linux.resolve(), Path(tmp))
