"""Private archive replay, external modules only. Never inserts a module."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

here = Path(__file__).resolve().parent
lab, out = (Path(arg).resolve() for arg in sys.argv[1:])
base = lab / 'raid1-read-03/c-b/micro'
src = base / 'source'
diag = base / 'kernel/target'
h3 = lab / 'eth-06/a/napi96/a'
dtb = h3.parent / 'dtb-a/H3-01B.dtb'
driver = 'drivers/net/ethernet/marvell/mv643xx_eth'
cross = os.environ['CROSS_COMPILE']
out.mkdir()
os.environ['TMPDIR'] = str(out)
os.environ.pop('M', None)


def run(*args):
    return subprocess.check_output(args, text=True)


def sha(path, expected=None):
    value = hashlib.sha256(path.read_bytes()).hexdigest()
    if expected and value != expected:
        raise ValueError(f'Unexpected SHA256 for {path}')
    return value


def overlay(old, new, replacements):
    new.mkdir()
    for entry in old.iterdir():
        target = new / entry.name
        sub = replacements.get(entry.name)
        if isinstance(sub, dict):
            overlay(entry, target, sub)
        elif sub:
            shutil.copyfile(sub, target)
        else:
            target.symlink_to(entry)


def verify(condition, message):
    if not condition:
        raise ValueError(message)


result = dict(kit=sha(base / 'kit/diag.json', '1f98ffba7957ca6a80ded6bd6f07b2c2e29c8a6051ca51e85318a0b8c96b3b04'),
              dtb=sha(dtb, '5864b79f62f17c212a2459d99eed70e85aee853463e56a6f064c7c7d67e96c9a'),
              gcc=run(cross+'gcc', '-dumpfullversion').strip(),
              execution='offline, no module loaded, mock driver core', observed={'GE0': None, 'GE1': None})
sha(diag/'original.h', '67f98e7975d80b6eb526b40e71ea26962e7e05278d9f2637dfb641dea7d52db5')
sha(diag/'original.c', '415f9bad3f240660c62eb7add90a77862431bdda54dc3c4512a36c68f2bda147')
overlay(src, out/'h3-src', {'include': {'linux': {'fs.h': diag/'original.h'}},
                             'mm': {'readahead.c': diag/'original.c'}})
for name, archive, sources, route, image in [
        ('H3', h3, out/'h3-src', 'return', '6f23c4f91ce9e44790cc3d2f8df6906eb9bcb3928587a40f28e1a9118e3a3b2a'),
        ('03B-C', diag, src, 'forward', '86dc41a5075e690f405ce826f6d756156251b6cfc00191bd13c31f9485947047')]:
    orig = archive/'obj'
    module = out/name
    obj = out/(name+'-obj')
    module.mkdir()
    obj.mkdir()
    data = result[name] = {}
    uimage = base/'kit'/route/'revival-direct.uImage'
    data['uImage'] = sha(uimage, image)
    z = orig/'arch/arm/boot/zImage'
    data['zImage'] = sha(z)
    verify(uimage.read_bytes()[64:] == z.read_bytes()+dtb.read_bytes(), 'payload')
    elf = orig/'vmlinux'
    data['vmlinux'] = sha(elf, 'e6413c73265e1d2c8719741c57081f0b6b369c203876f77c73c8f7d80db7286d'
                           if archive == h3 else 'f747210e6050d1f9b9bff4b94122f4bfdb535d93afb0d0844ef143f57ed3aefc')
    run(cross+'objcopy', '-O', 'binary', '-j', '.notes', elf, module/'notes')
    data['notes'] = sha(archive/'notes', sha(module/'notes'))
    data['config'] = sha(orig/'.config', 'e6f1dd0846f208efe38330dc95c6bc0ce3b46c450e68a847b108ae424d547d06')
    data['driver_object'] = sha(orig/(driver+'.o'), '79f6b2c8f1a6ebfa4f5f5271e4883ca299e98e55cad23974e5f7a053e36fb292')
    data['symvers'] = sha(orig/'Module.symvers', 'daf240c89b4283916ac8cb6ac37858da63297f35cbfb91575d5b1247d50cf9fb')
    source = h3/'driver.c' if archive == h3 else src/(driver+'.c')
    data['driver_source'] = sha(source, '8686333b897d10e6ce4a6503f9dad0fc454e607c0fff950aa093466bda5b342a')
    text = source.read_text()
    first = text.index('struct mv643xx_eth_shared_private {')
    last = text.index('\n', text.index('#define TX_BW_CONTROL_NEW_LAYOUT', first))
    (module/'profile.h').write_text(text[first:last]+'\n')
    for f in ('Makefile', 'hw_tx_observe.c'):
        shutil.copyfile(here/f, module/f)
    for f in ('.config', 'Module.symvers'):
        shutil.copyfile(orig/f, obj/f)
    for d in ('include', 'scripts', 'arch/arm/include/generated'):
        shutil.copytree(orig/d, obj/d, symlinks=True)
    (obj/'source').symlink_to(sources)
    run('make', '-s', '-C', sources, f'O={obj}', 'ARCH=arm',
        'CROSS_COMPILE='+cross, f'M={module}', 'modules')
    ko = module/'hw_tx_observe.ko'
    data['module'] = sha(ko)
    data['module_bytes'] = ko.stat().st_size
    data['vermagic'] = re.search(r'vermagic=(.*)', run('strings', ko))[1].strip()
    exports = {row.split()[1]: row.split()[2:4] for row in (orig/'Module.symvers').read_text().splitlines()}
    imports = sorted(row.split()[-1] for row in run(cross+'nm', '-u', ko).splitlines())
    expected = {'_printk', 'device_is_bound', 'mutex_trylock', 'mutex_unlock',
                'of_device_is_available', 'of_device_is_compatible', 'of_find_device_by_node',
                'of_find_node_opts_by_path', 'platform_get_resource', 'put_device', 'strcmp'}
    verify(set(imports) == expected, 'inspect changed dependencies')
    linked = {row.split()[-1] for row in run(cross+'nm', elf).splitlines() if row.strip()}
    verify(all('__ksymtab_'+s in linked for s in imports), 'missing linked export')
    data['imports'] = {symbol: exports[symbol] for symbol in imports}
    verify(all(exports[s][0] == 'vmlinux' for s in imports), 'external dependency')
    (module/'module.asm').write_text(run(cross+'objdump', '-dr', ko))
    (module/'probe.asm').write_text(run(cross+'objdump', '-d', '--disassemble=mv643xx_eth_shared_probe', elf))
    verify('ldr\tr4, [r3, #12]' in (module/'module.asm').read_text(), 'observer offset')
    verify('str\tr3, [r4, #12]' in (module/'probe.asm').read_text(), 'driver offset')
verify(result['H3']['module'] == result['03B-C']['module'], 'different modules')
verify((out/'H3/profile.h').read_bytes() == (out/'03B-C/profile.h').read_bytes(), 'profile')
body = (here/'hw_tx_observe.c').read_text()
(out/'body.inc').write_text(body[body.index('static_assert('):body.index('module_init(')])
run(cross+'gcc', '-std=gnu11', '-static', '-march=armv5te', '-Wall', '-Wextra', '-Werror',
    '-I', out, '-I', out/'H3', '-o', out/'fixture', here/'fixture.c')
result['arm926_userspace'] = run(os.environ['QEMU'], '-cpu', 'arm926', out/'fixture').strip()
print(json.dumps(result, indent=2, sort_keys=True))
