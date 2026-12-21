"""Offline smoke. Work only on private copies, never inside either input tree."""
import argparse
import hashlib
import os
from pathlib import Path
import shlex
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
REV = '8caabe228351774008f58f93c66f67821f08e9f4'
PATCHES = Path('buildroot/board/ts419/patches/linux')
INNER = PATCHES / '0010-mem03-raid5-biofill.patch'
INPUTS = {
    'drivers/md/raid5.c': '095aa34a89d5d408ba17aa8b86b627e3791b868ff331a43534955d2ad1353a5a',
    'crypto/async_tx/async_memcpy.c': 'da0cdd5f2dbe571e3d4b0966f58aa545cd6e91bdfdaabda78d9cee0bbd477cd8',
    'include/linux/async_tx.h': '6dd32afc1ae196ee0bee0c6a15cb2cbcdeb4655a4777804c85328b442e5ae742',
}


def tree_hashes(path):
    return {f.relative_to(path): hashlib.sha256(f.read_bytes()).hexdigest()
            for f in path.rglob('*') if f.is_file()}


def apply(work, patch, reverse=False):
    # Explicit patch root, even if running below another checkout.
    subprocess.run(['patch', '--batch', '-p1', '--fuzz=0',
                    '-R' if reverse else '-N', '-i', patch], cwd=work, check=True)


def arm_objects(work, src, build):
    """Reuse flags from trusted, local, already prepared Kbuild directories."""
    for name in ('crypto/async_tx/async_memcpy', 'drivers/md/raid5'):
        path = Path(name)
        cmd = build / path.parent / ('.' + path.name + '.o.cmd')
        args = shlex.split(cmd.read_text().splitlines()[0].split(' := ', 1)[1])
        obj = work / (build.name + '-' + path.name + '.o')
        if args[-3] != '-o' or Path(args[-1]).resolve() != src / (name + '.c'):
            raise ValueError(f'Unsupported command for {name}')
        # Compile from work with the overlaid header first. Keep generated
        # config and the platform include paths. No dependency file in O=.
        flags = ['-I' + str(build / f[2:]) if f.startswith('-I') else f
                 for f in args[1:-3] if not f.startswith('-Wp,-MMD,')]
        subprocess.run([args[0], '-I' + str(work / 'linux/include'), *flags,
                        '-fmacro-prefix-map=' + str(work / 'linux') + '/=',
                        '-o', obj, work / 'linux' / (name + '.c')], cwd=work, check=True)
        data = obj.read_bytes()
        same = data == (build / (name + '.o')).read_bytes()
        print(obj.name, 'ELF', len(data), 'stock_identical', same)
        if data[:6] != b'\x7fELF\x01\x01' or data[18:20] != b'\x28\x00':
            raise ValueError('Expected ARM little-endian ELF32')
        # Added source lines shift __LINE__ in raid5 WARN sites even in X0D.
        if build.name == 'X0D' and (b'mem03_' in data or (path.name == 'async_memcpy' and not same)):
            raise ValueError('X0D changed')
        if build.name == 'X1D' and (same or (path.name == 'async_memcpy'
                and not all(s in data for s in (b'mem03_cpu_biofill', b'mem03_biofill_bypasses')))):
            raise ValueError('X1D object missing changes')


def exercise(work, linux):
    # Compile actual selector + flag assignment from the patched files.
    source = (linux / 'crypto/async_tx/async_memcpy.c').read_text()
    raid = (linux / 'drivers/md/raid5.c').read_text().split('async_copy_data(int frombio', 1)[1]
    flag_setup = raid[raid.index('\tif (frombio)'):raid.index('\tinit_async_submit(')]
    header = (linux / 'include/linux/async_tx.h').read_text()
    flags = header[header.index('enum async_tx_flags {'):header.index('/**\n * struct async_submit_ctl')]
    select = source[source.index('\t/* A preceding segment'):source.index('#endif\n\tif (device)')]
    template = (HERE / 'selector.c.in').read_text()
    harness = template.replace('/* FLAGS */', flags).replace('/* SETUP */', flag_setup)
    (work / 'selector.c').write_text(harness.replace('/* SELECT */', select))
    for page in (None, 4096, 65536):
        flags = ['-DCONFIG_ASYNC_TX_DMA', '-DPAGE_SIZE=' + str(page)] if page else []
        subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror', '-O2',
                        *flags, 'selector.c', '-o', 'selector'],
                       cwd=work, check=True)
        subprocess.run(['./selector'], cwd=work, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('repo', type=Path, help='local Revival repository with r5 object')
    parser.add_argument('linux', type=Path, help='6.12.119 kernel sources')
    parser.add_argument('out', type=Path, help='existing private scratch directory')
    parser.add_argument('--arm', action='store_true', help='trusted sibling X0D/X1D Kbuild dirs')
    args = parser.parse_args()
    src = args.linux.resolve()
    with tempfile.TemporaryDirectory(dir=args.out.resolve()) as wd:
        os.environ['TMPDIR'] = wd
        work = Path(wd)
        root = work / 'r5'
        linux = work / 'linux'
        files = subprocess.check_output(['git', 'ls-tree', '-r', '--name-only', REV, '--', PATCHES],
                                        cwd=args.repo, text=True).splitlines()
        if len(files) != 9 or str(INNER) in files:
            raise ValueError('r5 patch order')
        (root / PATCHES).mkdir(parents=True)
        for f in files:
            (root / f).write_bytes(subprocess.check_output(['git', 'show', REV + ':' + f],
                                                          cwd=args.repo))
        for name, digest in INPUTS.items():
            data = (src / name).read_bytes()
            if hashlib.sha256(data).hexdigest() != digest:
                raise ValueError(name)
            (linux / name).parent.mkdir(parents=True, exist_ok=True)
            (linux / name).write_bytes(data)
        before = tree_hashes(root), tree_hashes(linux)
        apply(root, HERE / 'mem03-biofill.patch')
        apply(linux, root / INNER)
        exercise(work, linux)
        if args.arm:
            for profile in ('X0D', 'X1D'):
                arm_objects(work, src, src.parent / profile)
        apply(linux, root / INNER, reverse=True)
        apply(root, HERE / 'mem03-biofill.patch', reverse=True)
        if before != (tree_hashes(root), tree_hashes(linux)):
            raise ValueError('round trip')
        print('r5 + Linux apply/revert PASS')


if __name__ == '__main__':
    main()
