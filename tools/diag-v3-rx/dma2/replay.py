#!/usr/bin/env python3
"""Build a single offline H3 object and exercise its driver source with the DMA host adapter."""
import argparse
import json
from pathlib import Path
import re
import runpy
import subprocess as sp

HERE = Path(__file__).resolve().parent
BASE = HERE.parent / 'dma'
dma = runpy.run_path(str(BASE / 'replay.py'))
digest = dma['digest']
require = dma['require']
rel = dma['REL']
patch = HERE / 'cb128-runtime.patch'


def extract(source, functions):
    chunks = []
    for name in functions:
        start = re.search(r'^static [^\n]+ ' + name + r'\([^;]*?\)\n\{', source, re.M).start()
        chunks.append(source[start:source.index('\n}', start) + 2])
    return '\n'.join(chunks) + '\n'


def adapter(source, out):
    # Reuse the unmodified corpus and all DMA checks from the static pair.
    text = (BASE / 'fixture.c').read_text()
    for before, after in (
        ('struct net_device {', 'struct net_device { unsigned mtu;'),
        ('struct net_device *dev;\n    int work_rx', 'struct net_device *dev;\n    struct tx_queue *txq; int txq_count;\n    int work_rx'),
        ('{.dev.parent = &parent}', '{.dev.parent = &parent, .mtu = ETH_DATA_LEN}'),
        ('#define rmb() (++read_barrier)', '#define rmb() descriptor_ready()'),
        ('observe(_p,sizeof(*_p));', 'if ((const void *)_p != &net.mtu) observe(_p,sizeof(*_p));'),
        ('int main(void)', 'static void corpus(void)'),
    ):
        require(text.count(before) == 1, before)
        text = text.replace(before, after)
    (out / 'base.inc').write_text(text)
    constants = ('BUFFER_OWNED_BY_DMA', 'RX_ENABLE_INTERRUPT', 'ERROR_SUMMARY',
                 'RX_FIRST_DESC', 'RX_LAST_DESC', 'LAYER_4_CHECKSUM_OK')
    defines = [re.search(r'^#define ' + value + r'\s+.*$', source, re.M)[0] for value in constants]
    funcs = ('cb128_copy', 'rxq_process', 'rxq_refill', 'rxq_deinit', 'mv643xx_eth_refill_turn')
    api = source[source.index('extern unsigned int revival_cb_mode'):source.index('/* DIAG only, H3/96.')]
    (out / 'rx.inc').write_text('\n'.join(defines) + '\n' + api + extract(source, funcs))
    controls = ('handle_link_event', 'tx_timeout_task', 'mv643xx_eth_change_mtu', 'mv643xx_eth_shutdown')
    (out / 'controls.inc').write_text(extract(source, controls))
    # Verify the real lifecycle edges which stay outside the mock.
    edges = {
        'mv643xx_eth_stop': ('napi_disable(', 'del_timer_sync(', 'free_irq(', 'port_reset(', 'rxq_deinit('),
        'port_reset': ('rxq_disable(', 'txq_disable('),
        'port_start': ('rxq->rx_curr_desc', 'RXQ_CURRENT_DESC_PTR(', 'rxq_enable('),
        'mv643xx_eth_open': ('rxq_init(', 'rxq_refill(', 'port_start('),
        'rxq_init': ('rxq->rx_desc_count = 0;', 'rxq->rx_parked = 0;', 'rxq->rx_curr_desc = 0;'),
        'rxq_deinit': ('rxq_disable(', 'rxq->rx_desc_count += rxq->rx_parked;', 'dma_unmap_single('),
    }
    for func, tokens in edges.items():
        body = extract(source, [func])
        pos = [body.index(token) for token in tokens]
        require(pos == sorted(pos), func)


def compile_host(out):
    sp.run(['cc', '-std=gnu11', '-O2', '-fno-strict-aliasing', '-Wall', '-Wextra', '-Werror',
            '-Wno-unused-parameter', '-Wno-unused-but-set-variable', '-Wno-unused-variable',
            '-fsanitize=undefined', '-fno-sanitize-recover=all', '-I', out, HERE / 'fixture.c',
            '-o', 'fixture'], cwd=out, check=True)


def negatives(out):
    """Run isolated mutations of the host include, never of the actual patch."""
    source = (out / 'rx.inc').read_text()
    controls = [
        ('mode-per-frame', 'rmb();', 'rmb(); if (cb) (void)revival_cb_mode(mp->dev);', 'nmode == before_select+1'),
        ('lost-parked-on-disarm', 'if (rxq->rx_skb[rx])', 'if (mode && rxq->rx_skb[rx])', '!slots[q.rx_used_desc]'),
        ('invalid-mode', 'if (cb > 2)', 'if (cb > 3)', 'expected_copy && read_barrier'),
        ('invalid-mtu', '== ETH_DATA_LEN', '>= 1492', 'dev->mtu == ETH_DATA_LEN'),
        ('late-counter-mode', 'revival_cb_count(mp->dev, cb,', 'revival_cb_count(mp->dev, mode,', 'm == latch'),
        ('wrong-length', 'cb == 2 ? ALIGN', 'cb == 1 ? ALIGN', 'len == (PREFIX ?'),
        ('parked-teardown', 'rxq->rx_parked = 0;', '', 'stopped && !q.rx_desc_count'),
        ('underreported', 'eligible++;', '', 'copies <= candidates'),
    ]
    tested = []
    for case, before, after, veto in controls:
        require(source.count(before) == 1, case)
        folder = out / case
        folder.mkdir()
        for filename in ('base.inc', 'controls.inc'):
            (folder / filename).write_bytes((out / filename).read_bytes())
        (folder / 'rx.inc').write_text(source.replace(before, after))
        compile_host(folder)
        proc = sp.run(['./fixture', '3'], cwd=folder, capture_output=True, timeout=10, text=True)
        require(proc.returncode == 2 and proc.stderr.startswith('VETO ') and veto in proc.stderr,
                (case, proc.returncode, proc.stderr))
        tested.append(case)
    return tested


def check_adapter(source, out, baseline):
    adapter(source, out)
    compile_host(out)
    results = {}
    for mode, name in enumerate(('ref', 'full', 'prefix')):
        lines = sp.check_output(['./fixture', str(mode)], cwd=out, text=True).splitlines()
        host, counts = map(json.loads, lines)
        expected = baseline[name]['host'].copy()
        expected.pop('negative_controls', None)
        require(host == expected, (name, host, expected))
        results[name] = dict(corpus='equal', counters=counts)
    results['transitions'] = json.loads(sp.check_output(['./fixture', '3'], cwd=out))
    results['negative_controls'] = negatives(out)
    return results


def gate_source():
    source = (HERE / '../rx2/gate.inc').read_text()
    # The file arm for shmem/ext4 is excluded; this adapter handles netdev only.
    sections = (
        ('unsigned int revival_cb_mode(struct net_device *dev)\n{', 'EXPORT_SYMBOL_GPL(revival_rx_vector)'),
        ('static int rx_open(', 'static bool rx_file_ok('),
        ('static ssize_t rx_arm(', 'static const struct proc_ops rx_ops'),
        ('static int __init rx_init(', 'late_initcall(rx_init)'),
    )
    return '\n'.join(source[source.index(start):source.index(end)] for start,end in sections)


def check_gate(out):
    gate = gate_source()
    (out / 'gate.inc').write_text(gate)
    sp.run(['cc', '-std=gnu11', '-O2', '-Wall', '-Wextra', '-Werror', '-Wno-unused-parameter', '-Wno-sign-compare',
            '-fsanitize=undefined', '-fno-sanitize-recover=all', '-I', out, HERE / 'gate.c',
            '-o', 'gate'], cwd=out, check=True)
    stats = json.loads(sp.check_output(['./gate'], cwd=out))
    stats['extracted_sha256'] = digest(gate.encode())
    return stats


def hashes():
    return {name: digest((HERE / name).read_bytes()) for name in (
        '../dma/result.json', 'cb128-runtime.patch', 'fixture.c', 'gate.c', 'replay.py')}


def verify(report):
    base = json.loads((BASE / 'result.json').read_text())
    dma['check'](base)
    require(report['helper_sha256'] == base['prefix']['arm']['helper_sha256'], 'helper')
    require(report['size_bytes'] == dict(text=22232, data=270, bss=16), 'object size')
    require(report['inputs'] == hashes(), 'kit mismatch')
    require(report['gate']['extracted_sha256'] == digest(gate_source().encode()), 'changed gate')
    for key, count in (('initialization_cases', 3), ('invalidated', 16), ('drains', 20), ('rejected', 13)):
        require(report['gate'][key] == count, key)
    rows = report['host']
    require(rows['full'] == rows['prefix'] and rows['ref']['counters']['counts'] == 0, 'differential')
    for name in ('ref', 'full', 'prefix'):
        stats = base[name]['host']
        seen = stats['processed'] if name != 'ref' else 0
        expected = dict(seen=seen, counts=seen, copied=stats['copied'],
                        eligible=9316 if seen else 0, selector_calls=32887)
        require(rows[name] == dict(corpus='equal', counters=expected), name)
    t = rows['transitions']
    require(t['mixed'] == 288 and t['lifecycle'] == 6 and t['maps'] == t['unmaps'] == 6659 and
            t['teardowns'] == 299, 'ownership')
    require(len(set(rows['negative_controls'])) == 8, 'negative controls')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('driver', 'src', 'obj', 'out'):
        parser.add_argument(name, type=lambda s: Path(s).resolve())
    opts = parser.parse_args()
    base = json.loads((BASE / 'result.json').read_text())
    dma['check'](base)
    require(digest(opts.driver.read_bytes()) == dma['REF'] and
            digest((opts.obj / (rel + '.o')).read_bytes()) == dma['OBJ'], 'H3 input')
    opts.out.mkdir(mode=0o700)
    driver = opts.out / (rel + '.c')
    driver.parent.mkdir(parents=True)
    command = ['patch', '-s', '--fuzz=0', '--batch', '-o', '-']
    driver.write_bytes(sp.check_output(command + [opts.driver, patch], cwd=opts.out))
    require(sp.check_output(command + ['-R', driver, patch], cwd=opts.out) == opts.driver.read_bytes(), 'rollback')
    args = dma['kbuild'](opts.obj, opts.src)
    report, asm = dma['compile_one'](args, opts.obj, opts.out, driver)
    tool = args[0].removesuffix('gcc')
    helper = dma['section_bytes'](tool, opts.out / 'mv643xx_eth.o', 'cb128_copy')
    report['helper_sha256'] = digest(helper)
    require(digest(helper) == base['prefix']['arm']['helper_sha256'], 'changed ARM copy')
    report['calls'] = {}
    for symbol in ('revival_cb_mode', 'revival_cb_count', '__dma_sync_single_for_cpu',
                   'cb128_copy', '__dma_sync_single_for_device'):
        site, = re.findall(r'^\s*([0-9a-f]+):\s+\w+\s+bl\s+[0-9a-f]+ <' + symbol + '>', asm, re.M)
        report['calls'][symbol] = site
    report['gate'] = check_gate(opts.out)
    report['host'] = check_adapter(driver.read_text(), opts.out, base)
    report['inputs'] = hashes()
    verify(report)
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == '__main__':
    import sys
    if sys.argv[1:] == ['--verify']:
        verify(json.loads((HERE / 'result.json').read_text()))
        print('PASS RX2/CB128 published inputs, gate and differential')
    else:
        main()
