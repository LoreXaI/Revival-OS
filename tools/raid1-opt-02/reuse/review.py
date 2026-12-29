#!/usr/bin/env python3
"""Exercise the U allocation paths in a disposable, sequential host fixture."""
import argparse
import hashlib
from pathlib import Path
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent


def checked(path, expected):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError(f"Unexpected digest of {path.name}")
    return data.decode()


def section(source, start, end):
    pos = source.index(start)
    return source[pos:source.index(end, pos + 1)]


def fixture(src, work):
    raid = checked(src / 'drivers/md/raid1.c',
                   '2b3105f8fdb2005a36ad3fe5dce3c1525f293bc583eb9a208144b06d148a8d00')
    common = checked(src / 'drivers/md/raid1-10.c',
                     '8dc5d835ab007bc2d36ca02206a3e371b4b8693af88ec2f5c39656591dfe7b0c')
    pool = checked(src / 'mm/mempool.c',
                   '345b2aafead88fe2bcd6c3f8a32991f04b1d80c5403cb7674716d0a0912b7ad7')
    md = checked(src / 'drivers/md/md.c',
                 'a35c725362a78ab10d8df88ec8b8823107c49895931f9a8905f97bde1112ced1')
    patch = checked(HERE.parent / 'U.patch',
                    'fa274e1a51f34512869e5c08c6dd26675b20f605730497063aa623970343ea6e')
    if (raid.count('raid1_alloc_init_r1buf(') != 2 or
            md.count('mddev->pers->sync_request(') != 2 or
            'conf->poolinfo->raid_disks = mddev->raid_disks * 2;' not in raid or
            'mempool_free(r1_bio, &conf->r1buf_pool);\n\n\tlower_barrier(conf, sect);' not in raid):
        raise ValueError("Check producer, allocation geometry and release order")
    target = work / 'raid1.c'
    target.write_text(raid)
    subprocess.run(['patch', '--batch', '--fuzz=0', target.name], input=patch,
                   text=True, check=True, cwd=work)
    updated = target.read_text()
    return ''.join([
        (HERE / 'mocks.h').read_text(),
        section(common, '#define RESYNC_BLOCK_SIZE', '/*\n * Number'),
        section(common, 'struct resync_pages {', 'struct raid1_plug_cb {'),
        section(common, 'static void rbio_pool_free', 'static inline struct page *resync_fetch_page'),
        section(common, 'static inline struct resync_pages *get_resync_pages', '/* generally called'),
        section(pool, 'static __always_inline void add_element',
                '/**\n * mempool_destroy').replace('__always_inline', 'inline'),
        section(pool, 'int mempool_init_node', '/**\n * mempool_create_node'),
        section(pool, 'int mempool_resize', '/*\n * A commonly used alloc and free fn.'),
        section(updated, 'static void * r1bio_pool_alloc', 'static void put_all_bios'),
        section(updated, 'static bool raid1_check_reuse', '/*\n * perform a "sync"'),
        (HERE / 'cases.c').read_text(),
    ])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--src', type=Path, required=True, help='Linux 6.12.119 with H3 patches')
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as temp:
        work = Path(temp)
        code = fixture(args.src, work)
        print('sha256 fixture', hashlib.sha256(code.encode()).hexdigest(), flush=True)
        subprocess.run(['cc', '-std=gnu11', '-O0', '-Wall', '-Werror', '-x', 'c',
                        '-o', 'test', '-'], input=code, text=True, check=True, cwd=work)
        subprocess.run([work / 'test'], check=True, cwd=work)


if __name__ == '__main__':
    main()
