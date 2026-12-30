#!/usr/bin/env python3
"""Replay the trusted H3/96 Kbuild object command, then exercise the actual RX routines."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import shlex
import subprocess as sp


HERE = Path(__file__).resolve().parent
REL = 'drivers/net/ethernet/marvell/mv643xx_eth'
REF = '8686333b897d10e6ce4a6503f9dad0fc454e607c0fff950aa093466bda5b342a'
OBJ = '79f6b2c8f1a6ebfa4f5f5271e4883ca299e98e55cad23974e5f7a053e36fb292'


def digest(data):
    return sha256(data).hexdigest()


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def kbuild(obj, src):
    # Same command as ASYM-01 copybreak/build.py, excluding its .d output.
    raw = (obj / REL).with_name('.mv643xx_eth.o.cmd').read_text().splitlines()[0]
    flags = shlex.split(raw.split(' := ')[1])
    require(flags[-4:-1] == ['-c', '-o', REL + '.o'] and flags[-1].endswith('/' + REL + '.c'),
            'Kbuild arguments')
    old = flags[-1].removesuffix('/' + REL + '.c')
    return [a.replace(old, str(src)) for a in flags[:-4] if not a.startswith('-Wp,-MMD,')]


def derive(folder, name, previous):
    dest = folder / (REL + '.c')
    dest.parent.mkdir(parents=True)
    data = previous.read_bytes()
    if name != 'ref':
        patch = HERE / ('cb128-' + name + '.patch')
        command = ['patch', '-s', '--fuzz=0', '--batch', '-o', '-']
        dest.write_bytes(sp.check_output(command + [previous, patch], cwd=folder))
        require(sp.check_output(command + ['-R', dest, patch], cwd=folder) == data, 'rollback')
    else:
        dest.write_bytes(data)
    return dest


def compile_one(args, obj, folder, driver):
    target = folder / 'mv643xx_eth.o'
    sp.run(args + ['-fmacro-prefix-map=' + str(folder) + '/=', '-c', '-o', target, driver],
           cwd=obj, check=True)
    tool = args[0].removesuffix('gcc')
    asm = sp.check_output([tool + 'objdump', '-dr', target], text=True)
    (folder / 'disasm.txt').write_text(asm)
    sizes = sp.check_output([tool + 'size', target], text=True).splitlines()[1].split()[:3]
    return dict(source=digest(driver.read_bytes()), object=digest(target.read_bytes()),
                size_bytes=dict(zip(('text', 'data', 'bss'), map(int, sizes)))), asm


def fixture(driver, folder, name):
    """Compile unmodified RX functions against a deterministic host adapter."""
    source = driver.read_text()
    parts = []
    for field in ('BUFFER_OWNED_BY_DMA', 'RX_ENABLE_INTERRUPT', 'ERROR_SUMMARY',
                  'RX_FIRST_DESC', 'RX_LAST_DESC', 'LAYER_4_CHECKSUM_OK'):
        parts.append(re.search(r'^#define ' + field + r'\s+.*$', source, re.M)[0])
    functions = ['rxq_process', 'rxq_refill', 'rxq_deinit', 'mv643xx_eth_refill_turn']
    if name != 'ref':
        functions.insert(0, 'cb128_copy')
    for function in functions:
        start = re.search(r'^static [^\n]+ ' + function + r'\(', source, re.M).start()
        parts.append(source[start:source.index('\n}', start) + 2])
    (folder / 'rx.inc').write_text('\n'.join(parts) + '\n')
    flags = ['cc', '-std=gnu11', '-O2', '-fno-strict-aliasing', '-Wall', '-Wextra', '-Werror',
             '-Wno-unused-function', '-fsanitize=undefined', '-fno-sanitize-recover=all',
             '-DREFERENCE=' + str(int(name == 'ref')), '-DPREFIX=' + str(int(name == 'prefix'))]
    sp.run(flags + ['-I', folder, HERE / 'fixture.c', '-o', 'fixture'], cwd=folder, check=True)
    result = json.loads(sp.check_output(['./fixture'], cwd=folder))
    if name == 'prefix':
        result['negative_controls'] = mutations(folder, flags)
    return result


def mutations(folder, flags):
    """Only alter private copies of the host fixture, never the driver under test."""
    src = (folder / 'rx.inc').read_text()
    controls = [
        ('fcs-read', r'len -= 2;', 'len -= 1;', 'cursor <= count-4'),
        ('short-cpu', r'ALIGN\(byte_cnt, 32\)', 'ALIGN(byte_cnt, 32)-32', 'len == (PREFIX ?'),
        ('short-device', r'(dma_sync_single_for_device\(dev, addr,\s+)rx_desc->buf_size',
         r'\g<1>128', 'cursor == count-4 && len == rx->size'),
        ('short-unmap', r'(parent, desc->buf_ptr,\s+)desc->buf_size',
         r'\g<1>128', 's->size == len'),
        ('parked-lost', r'rxq->rx_desc_count \+= rxq->rx_parked;', '', 'stopped && !q.rx_desc_count'),
        ('missing-barrier', r'wmb\(\);(\s+rx_desc->cmd_sts = BUFFER_OWNED_BY_DMA)',
         r'\1', 'barriers == done*2'),
    ]
    checked = []
    for key, pattern, substitution, veto in controls:
        case = folder / key
        case.mkdir()
        changed, count = re.subn(pattern, substitution, src, count=1)
        require(count == 1, key)
        (case / 'rx.inc').write_text(changed)
        sp.run(flags + ['-I', case, HERE / 'fixture.c', '-o', 'negative'], cwd=case, check=True)
        run = sp.run(['./negative'], cwd=case, text=True, capture_output=True, timeout=10)
        require(run.returncode == 2 and run.stderr.startswith('VETO ') and veto in run.stderr,
                (key, run.returncode, run.stderr))
        checked.append(key)
    return checked


def section_bytes(tool, binary, symbol):
    """Locate a symbol by the ELF symbol and section tables, not a byte search."""
    rows = sp.check_output([tool + 'nm', '-S', binary], text=True).splitlines()
    addr, length, kind, _ = next(r.split() for r in rows if r.endswith(' ' + symbol))
    sections = sp.check_output([tool + 'objdump', '-h', binary], text=True).splitlines()
    section = next(r.split() for r in sections if ' .text ' in r)
    start, size = int(addr, 16), int(length, 16)
    pos = start - int(section[3], 16) + int(section[5], 16)
    require(kind in ('T', 't') and start % 4 == 0 and size == 116, 'unexpected ARM helper')
    return binary.read_bytes()[pos:pos+size]


def arm_copy(cc, folder, asm, qemu):
    tool = cc.removesuffix('gcc')
    code = section_bytes(tool, folder / 'mv643xx_eth.o', 'cb128_copy')
    body = asm.split('<cb128_copy>:\n', 1)[1].split('\n\n', 1)[0]
    require('R_ARM_' not in body and 'pld' not in body and 'bl\t' not in body, 'unexpected helper')
    reads = re.findall(r'^[ \t]*([a-f0-9]+):\s+\w+\s+(ldr[hb]?)\s', body, re.M)
    require(reads == [('1cc', 'ldrh'), ('1e4', 'ldr'), ('224', 'ldrb')], 'copy reads')
    (folder / 'copy.bin').write_bytes(code)
    (folder / 'copy.S').write_text(
        '.text\n.arm\n.balign 4\n.global cb128_copy\n.type cb128_copy,%function\n'
        'cb128_copy:\n.incbin "copy.bin"\n.size cb128_copy,.-cb128_copy\n')
    sp.run([cc, '-O2', '-marm', '-march=armv5te', '-static', '-Wl,-z,noexecstack', '-Wall', '-Wextra',
            '-Werror', HERE / 'arm-copy.c', 'copy.S', '-o', 'arm'], check=True, cwd=folder)
    require(section_bytes(tool, folder / 'arm', 'cb128_copy') == code, 'helper changed at link')
    cases = int(sp.check_output([qemu, '-cpu', 'arm926', './arm'], cwd=folder))
    require(cases == 109 * 129, 'ARM cases')
    calls = {}
    for symbol in ('__dma_sync_single_for_cpu', 'cb128_copy', '__dma_sync_single_for_device'):
        site, = re.findall(r'^\s*([0-9a-f]+):\s+\w+\s+bl\s+[0-9a-f]+ <' + symbol + '>', asm, re.M)
        calls[symbol] = site
    require(list(calls.values()) == sorted(calls.values(), key=lambda x: int(x, 16)), 'helper order')
    return dict(cases=cases, helper_sha256=digest(code), loads=reads, call_sites=calls)


def check(report):
    """Check the published differential without the build tree."""
    for file in ('cb128-full.patch', 'cb128-prefix.patch', 'fixture.c', 'arm-copy.c', 'replay.py'):
        require(report['inputs'][file] == digest((HERE / file).read_bytes()), file)
    require(report['ref']['object'] == OBJ and report['ref']['source'] == REF, 'reference identity')
    ref, full, prefix = [report[name]['host'].copy() for name in ('ref', 'full', 'prefix')]
    for row in (ref, full, prefix):
        require(row['maps'] == row['unmaps'] and row['teardowns'] > 0, 'unbalanced maps')
        for field in ('frame_bytes', 'processed', 'dropped', 'wraps', 'fifo_sequences', 'teardowns'):
            require(row[field] == ref[field] and ref[field] > 0, field)
    require(ref['copied'] == 0 and full['copied'] > 0, 'copy coverage')
    require(full['device_sync_bytes'] == full['copied'] * 1536 == full['cpu_sync_bytes'], 'full sync')
    require(32*full['copied'] <= prefix['cpu_sync_bytes'] <= 128*full['copied'], 'prefix sync')
    require(len(set(prefix.pop('negative_controls'))) == 6, 'control count')
    require(prefix.pop('cpu_sync_bytes') < full.pop('cpu_sync_bytes') and prefix == full, 'differential')
    for name in ('full', 'prefix'):
        arm = report[name]['arm']
        require(arm['cases'] == 109*129 and arm['helper_sha256'] ==
                '3087c214b5e4d720ab7b5f8acda1b33cfe173cc442b616a101d59681d1fd080e', 'ARM copy')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('driver', 'src', 'obj', 'qemu_arm', 'out'):
        parser.add_argument(name, type=lambda s: Path(s).resolve())
    opts = parser.parse_args()
    require(digest(opts.driver.read_bytes()) == REF and digest((opts.obj / (REL + '.o')).read_bytes()) == OBJ,
            'H3 source or reference object')
    opts.out.mkdir(mode=0o700)
    args = kbuild(opts.obj, opts.src)
    report = {}
    driver = opts.driver
    for name in ('ref', 'full', 'prefix'):
        folder = opts.out / name
        driver = derive(folder, name, driver)
        row, asm = compile_one(args, opts.obj, folder, driver)
        if name == 'ref':
            require(row['object'] == OBJ, 'rebuilt H3 object differs')
        row['host'] = fixture(driver, folder, name)
        if name != 'ref':
            row['arm'] = arm_copy(args[0], folder, asm, opts.qemu_arm)
        report[name] = row
    report['inputs'] = {file: digest((HERE / file).read_bytes()) for file in (
        'cb128-full.patch', 'cb128-prefix.patch', 'fixture.c', 'arm-copy.c', 'replay.py')}
    check(report)
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == '__main__':
    import sys
    if sys.argv[1:] == ['--verify']:
        check(json.loads((HERE / 'result.json').read_text()))
        print('PASS published CB128 inputs and differential')
    else:
        main()
