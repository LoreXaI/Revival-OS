"""Reproduce the 0011 checks on copies of the r5 and 6.12.119 inputs."""
import argparse
import hashlib
import os
from pathlib import Path
import runpy
import shlex
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
BASE = runpy.run_path(str(HERE.parent / 'kernel/verify.py'))
REV = BASE['REV']
PATCHES = BASE['PATCHES']
INNER = PATCHES / '0011-mem03-raid5-check-cpu.patch'
OUTER = HERE / 'mem03-check-cpu.patch'
INPUTS = {
    'drivers/md/raid5.c': BASE['INPUTS']['drivers/md/raid5.c'],
    'crypto/async_tx/async_xor.c': '76a65cdf45ff1f337d0dd88582f151b551aff275fc8d1ccbec7134409ec4ab0d',
    'include/linux/async_tx.h': BASE['INPUTS']['include/linux/async_tx.h'],
}
apply, tree_hashes = BASE['apply'], BASE['tree_hashes']


def arm_objects(work, src, build):
    """Reuse only trusted local Kbuild flags, directing outputs to scratch."""
    for name in ('crypto/async_tx/async_xor', 'drivers/md/raid5'):
        path = Path(name)
        cmd = build / path.parent / ('.' + path.name + '.o.cmd')
        args = shlex.split(cmd.read_text().splitlines()[0].split(' := ', 1)[1])
        obj = work / (build.name + '-' + path.name + '.o')
        if args[-3] != '-o' or Path(args[-1]).resolve() != src / (name + '.c'):
            raise ValueError(f'Unsupported command for {name}')
        flags = ['-I' + str(build / f[2:]) if f.startswith('-I') else f
                 for f in args[1:-3] if not f.startswith('-Wp,-MMD,')]
        subprocess.run([args[0], '-I' + str(work / 'linux/include'), *flags,
                        '-fmacro-prefix-map=' + str(work / 'linux') + '/=',
                        '-o', obj, work / 'linux' / (name + '.c')], cwd=work, check=True)
        data = obj.read_bytes()
        stock = (build / (name + '.o')).read_bytes()
        print(obj.name, 'ELF', len(stock), '->', len(data), 'stock_identical', data == stock)
        if data[:6] != b'\x7fELF\x01\x01' or data[18:20] != b'\x28\x00':
            raise ValueError('Expected ARM little-endian ELF32')
        if build.name == 'X0D' and b'mem03_' in data:
            raise ValueError('X0D contains MEM03')
        if build.name == 'X1D' and (data == stock or (path.name == 'async_xor'
                and not all(s in data for s in (b'mem03_cpu_check_p', b'mem03_check_p_bypasses')))):
            raise ValueError('X1D object missing changes')


def exercise(work, linux):
    xor = (linux / 'crypto/async_tx/async_xor.c').read_text()
    raid = (linux / 'drivers/md/raid5.c').read_text()
    hdr = (linux / 'include/linux/async_tx.h').read_text()

    def section(src, start, end):
        a = src.index(start)
        return src[a:src.index(end, a)]

    extracts = {
        'MARKER': section(hdr, '#if defined(CONFIG_ARM) && defined(CONFIG_MV_XOR)', '/**'),
        'FLAGS': section(hdr, 'enum async_tx_flags {', '/**'),
        'ELIGIBLE': section(raid, '#ifdef ASYNC_TX_MEM03_CHECK_P', 'static void ops_run_check_p'),
        'TAG': section(raid, '#ifdef ASYNC_TX_MEM03_CHECK_P\n\tif', '\ttx = async_xor_val_offs'),
        'GUARD': section(xor, 'static bool mem03_cpu_p(', '#endif'),
        'BYPASS': section(xor, '#ifdef ASYNC_TX_MEM03_CHECK_P\n\tif', '\tif (device)'),
        'SYNC': section(xor, 'static void\ndo_sync_xor_offs', 'static inline bool'),
        'DROP': section(xor, '\t\tif (submit->flags & ASYNC_TX_XOR_DROP_DST)', '\t\treturn NULL;'),
        'ZERO': section(xor, 'static int page_is_zero', 'static inline struct dma_chan'),
        'VAL': section(xor, '\t\tsubmit->flags |= ASYNC_TX_XOR_DROP_DST;', '\t}\n\tdmaengine_unmap_put'),
    }
    template = (HERE / 'selector.c.in').read_text()
    for key, code in extracts.items():
        marker = '/* ' + key + ' */'
        if template.count(marker) != 1:
            raise ValueError(marker)
        template = template.replace(marker, code)
    (work / 'selector.c').write_text(template)
    for page, dma, smp in [(4096, False, False), (4096, True, False),
                           (65536, True, False), (4096, True, True)]:
        flags = ['-DPAGE_SIZE=' + str(page), '-DCONFIG_ARM', '-DCONFIG_MV_XOR']
        if dma:
            flags.append('-DCONFIG_ASYNC_TX_DMA')
        if smp:
            flags.append('-DCONFIG_SMP')
        subprocess.run(['cc', '-std=gnu11', '-Wall', '-Wextra', '-Werror', '-O2',
                        *flags, 'selector.c', '-o', 'selector'], cwd=work, check=True)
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
        apply(root, OUTER)
        apply(linux, root / INNER)
        exercise(work, linux)
        if args.arm:
            for profile in ('X0D', 'X1D'):
                arm_objects(work, src, src.parent / profile)
        apply(linux, root / INNER, reverse=True)
        apply(root, OUTER, reverse=True)
        if before != (tree_hashes(root), tree_hashes(linux)):
            raise ValueError('round trip')
        print('r5 + Linux apply/revert PASS')


if __name__ == '__main__':
    main()
