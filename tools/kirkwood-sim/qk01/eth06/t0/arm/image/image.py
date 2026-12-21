"""Reproduce the qualified ARM link and verify compressed images in disposable space."""
from pathlib import Path
import hashlib
import json
import lzma
import os
import shlex
import shutil
import struct
import subprocess as sp
import sys


def require(ok, label):
    if not ok:
        raise ValueError(label)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def symbols(nm, elf):
    lines = sp.check_output([nm, elf], text=True).splitlines()
    return {f[2]: int(f[0], 16) for f in map(str.split, lines) if len(f) == 3}


def check_image(z, raw, table, bss):
    require(table['_start'] == 0 and table['_edata'] == len(z), "zImage extent")
    require(table['_kernel_bss_size'] == bss, "decompressor BSS")
    require(struct.unpack_from('<III', z, 36) == (0x016f2818, 0, len(z)), "zImage magic")
    start = table['input_data']
    end = table['input_data_end']
    require(0 < start < end - 4 < len(z), "payload range")
    require(table['__piggy_size_addr'] == end - 4, "trailer offset")
    require(struct.unpack_from('<I', z, end - 4)[0] == len(raw), "raw size")
    require(struct.unpack_from('<6I', z, table['_table_start']) ==
            (6, 0x5a534c4b, end - 4, bss, 32768, 65536), "ARM expansion table")
    decoder = lzma.LZMADecompressor(format=lzma.FORMAT_XZ)
    require(decoder.decompress(z[start:end-4], max_length=len(raw) + 1) == raw and
            decoder.eof and not decoder.unused_data and decoder.check == lzma.CHECK_CRC32,
            "XZ round trip")


def image(w, mode, env, prefix, build, tree, h3, out):
    """Use saved Kbuild argv, never evaluate shell scripts from saved command text."""
    boot = Path('arch/arm/boot')
    comp = boot / 'compressed'
    dst = w / comp
    dst.mkdir(parents=True, exist_ok=True)
    env = dict(env, XZ='xz')
    xz = tree / 'scripts/xz_wrap.sh'
    require(digest(xz) == '51d7a6df5d24a3c3e029797566db9905584c765355d9200e095f8e7ec36597b2', "xz_wrap")
    contract = json.loads((h3 / 'receipt.json').read_text())
    require(digest(h3 / 'receipt.json') ==
            'd19096461b3e37d7509eaa037e416b0797cc1f1315d47efd10e2188d09a61acc', "H3 receipt")
    kernel = symbols(prefix + 'nm', w / 'vmlinux')
    size = kernel['__bss_stop'] - kernel['__bss_start']
    resident = kernel['_end'] - kernel['_text']
    require(size >= out[mode]['bss_B'] and kernel['_end'] == kernel['__bss_stop'], "BSS range")
    raw_path = w / boot / 'Image'
    objcopy = [prefix + 'objcopy', '-O', 'binary', '-R', '.comment', '-S']
    sp.run(objcopy + ['vmlinux', raw_path], cwd=w, env=env, check=True)
    raw = raw_path.read_bytes()
    require(len(raw) + size == resident, "resident size")
    payload = sp.check_output(['sh', xz], input=raw, cwd=w, env=env)
    (dst / 'piggy_data').write_bytes(payload + struct.pack('<I', len(raw)))

    def cmd(target, tool):
        source = build / comp / ('.' + target + '.cmd')
        args = shlex.split(source.read_text().splitlines()[0].split(' := ', 1)[1])
        require(args[0] == prefix + tool and args.count('-o') == 1 and
                args[args.index('-o')+1] == str(comp / target), "saved " + target)
        return args

    piggy = cmd('piggy.o', 'gcc')
    require(piggy[-1] == str(tree / comp / 'piggy.S'), "piggy.S")
    piggy = ['-I' + str(build / a[2:]) if a.startswith('-I./') else a for a in piggy]
    sp.run(piggy, cwd=w, env=env, check=True)
    link = cmd('vmlinux', 'ld')
    item = link.index('--defsym') + 1
    require(link[item].startswith('_kernel_bss_size='), "ld BSS location")
    link[item] = '_kernel_bss_size=' + str(size)
    fixed = [comp / 'vmlinux.lds'] + [Path(arg) for arg in link
             if arg.endswith('.o') and arg != str(comp / 'piggy.o')]
    require(len(fixed) == 13 and all(f.parent == comp for f in fixed), "decompressor members")
    for f in fixed:
        shutil.copyfile(build / f, w / f)
    common = {f.name: digest(w / f) for f in fixed}
    if mode == 'H3':
        out['common'] = common
    require(common == out['common'], "decompressor inputs changed")
    sp.run(link, cwd=w, env=env, check=True)
    sp.run(objcopy + [comp / 'vmlinux', boot / 'zImage'], cwd=w, env=env, check=True)
    zpath = w / boot / 'zImage'
    z = zpath.read_bytes()
    elf = dst / 'vmlinux'
    table = symbols(prefix + 'nm', elf)
    check_image(z, raw, table, size)
    # Mutations exist in memory only. Fail if any of the four is accepted.
    for index in (36, table['_table_start'] + 12, table['input_data'], table['input_data_end'] - 4):
        wrong = bytearray(z)
        wrong[index] ^= 1
        try:
            check_image(wrong, raw, table, size)
        except (ValueError, lzma.LZMAError):
            continue
        raise ValueError("unrejected mutation")
    wrapper = len(z) + 64 + contract['dtb_bytes']
    if mode == 'H3':
        require(resident == contract['resident_bytes'] and wrapper == contract['wrapper_bytes'],
                "H3 geometry")
        require(z == (h3 / 'zImage').read_bytes() and digest(zpath) == contract['zimage'],
                "H3 compressed mismatch")
        require(elf.read_bytes() == (h3 / 'decompressor.elf').read_bytes(), "H3 decompressor mismatch")
    out[mode].update(Image=digest(raw_path), zImage=digest(zpath), decompressor=digest(elf),
                     Image_B=len(raw), zImage_B=len(z), xz_B=len(payload),
                     bss_span_B=size, resident_B=resident, rejected_mutations=4,
                     projected_wrapper_B=wrapper, projected_prefix_margin_B=1792*1024-wrapper,
                     projected_slot_margin_B=2048*1024-wrapper)
    require(wrapper <= 1792*1024, "prefix capacity")
    print(mode, "Image", len(raw), "zImage", len(z), "resident", resident, file=sys.stderr)


def main():
    os.umask(0o077)
    fixture = Path(os.environ['FIXTURE']).resolve()
    src = fixture / 'clock/link/link.py'
    reference = src.with_name('result.json')
    require(digest(src) == '89be72af9df416fe0df7b71a9108a757f86c3705335402f5d4e688b4dc8f33d8' and
            digest(reference) == 'f66fdab5febfd03d9a708f69b9be3d331928424b1d0c340f7e9670a523b87ccc',
            "link fixture")
    # Keep every original check. Add a single call before each temporary ELF is replaced.
    text = src.read_text()
    hook = '    return out\n'
    require(text.count(hook) == 1, "link hook")
    extra = """        if mode == 'T0':
            check(out['H3']['zImage'] == '2f75e1e13ab658aad9e11211d98b3ce45f85730a00e8546495d586c24a38e50f', 'H3 required')
        check(info == prior[mode] and common == prior['common_inputs'], 'prior link')
        image(w, mode, env, prefix, build, tree, h3, out)
    out.update(schema='eth06-image-v1',booted=False,wrapper_created=False)
"""
    exec(compile(text.replace(hook, extra + hook), str(src), 'exec'),
         {'prior': json.loads(reference.read_text()), 'image': image})


if __name__ == '__main__':
    main()
