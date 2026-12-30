# SPDX-License-Identifier: GPL-2.0
"""OPT-03. Export/replay the three LCD sessions on the H3 DIAG v2 boot."""
import argparse
import json
from pathlib import Path
import re

import family
import continuity
import physical

check = family.check
digest = physical.digest
ELF = dict(pulse500='b94a71b371d54c0677010cfe4b5493d6f30f98257497743cb86b9e5032a51559',
           reopen300='aa0507823a49b44a53d7735a56c758c866d7a4af8f1f8f46fbef28d64bb9ecb8',
           event='e2731b9f3574f2e6c2c0ed65846bb2aeffb268e14544af76cb65277060360c4c')
LUA = 'ea344440d3d8c7dcb5e02343a0783447cfbd1a1aa8a3f3ace2b323f014db7895'
IDLE = ('native', 'alternate', 'alternate-after')
PHASES = 'ARMED GO READY STOP RECOVERY RECOVERY_RESTORED RESTORED FINAL_OK'.split()


def parse_idle(raw, identity):
    # Preserve the two task reads around context switches, including page RSS.
    lines = raw.decode('ascii').splitlines()
    check(len(lines) == 14 and lines[0] == lines[-1] == 'LCD_IDLE_WORKER '+identity, 'endpoint')
    out = []
    for i, phase in [(1, 'idle-before'), (7, 'idle-after')]:
        tag, name, pid, birth, start, end = lines[i].split()
        check((tag, name) == ('LCD_IDLE', phase) and [pid, birth] == identity.split()[1:3]
              and lines[i+5] == 'LCD_IDLE_END '+phase, 'worker')
        check(all(re.fullmatch(r'[0-9]+\.[0-9]{2}', v) for v in [start, end]), 'uptime precision')
        sample = dict(cs=[int(v.replace('.', '')) for v in [start, end]])
        for label, line in zip(('TICKS_FIRST', 'TICKS_LAST', 'CONTEXT', 'CPU'), lines[i+1:i+5], strict=True):
            tag, *values = line.split()
            check(tag == 'LCD_'+label, 'frame field')
            if label == 'CPU':
                check(values.pop(0) == 'cpu', 'global CPU')
            sample[label.lower()] = list(map(int, values))
        out.append(sample)
    return out


def idle_delta(edges):
    before, after = edges
    a, b = before['cs']
    c, d = after['cs']
    check(0 < a <= b <= c <= d and 750 <= c-b <= 1100, 'idle duration')
    for edge in edges:
        for k, n in [('ticks_first', 5), ('ticks_last', 5), ('context', 3), ('cpu', 10)]:
            check(len(edge[k]) == n and all(type(v) is int and v >= 0 for v in edge[k]), k)
        check(edge['ticks_first'][:4] == edge['ticks_last'][:4], 'tick straddles sample')
    def diff(key, length):
        out = [u-v for u, v in zip(after[key][:length], before[key][:length], strict=True)]
        check(min(out) >= 0, 'regression')
        return out
    u, s, cu, cs = diff('ticks_first', 4)
    vol, invol = diff('context', 2)
    return dict(duration_cs=[c-b, d-a], own_ticks=u+s, children_ticks=cu+cs, total_ticks=u+s+cu+cs,
                voluntary=vol, involuntary=invol, rss_kib=[f['context'][2] for f in edges])


def export(base, variant, roles):
    name = 'lcd-'+variant+'-01'
    path = base/('hr-softirq-01-'+name)
    ge0 = base/('hr-softirq-01-ge0-'+name)
    pins = {}
    def fetch(leaf):
        raw = (path/leaf).read_bytes()
        pins[leaf] = digest(raw)
        return raw
    def read(leaf):
        return json.loads(fetch(leaf))
    plan, ready, result, post = map(read, ['template.json', 'lease/ready.json', 'lease/result.json', 'return.json'])
    check(ready['variant'] == plan['variant'] == variant and plan['scope_id'] == ready['scope_id']
          and ready['nonce'] == plan['nonce'] and ready['gate_sha256'] == result['gate_sha256'], 'lease binding')
    check(result['complete'] and result['keeper_rc'] == 0 and result['operator_stop'] and result['stop_sent']
          and result['second_idle_complete'] and post['restored'] and post['retired'] and not post['unopened'],
          'incomplete lease')
    for name in ('return', 'retire'):
        status = read(name+'.status.json')
        check(not status['returncode'] and not status['stderr_lines'], 'post status')
    check(fetch('retire.log') == b'LCD_RETIRED\n', 'retirement')
    check(digest(fetch('return.log')) == post['return_sha256'], 'post digest')
    for leaf, pin in post['archive'].items():
        check(leaf in ('hooks.log', 'events', 'intent', 'alt.log', 'alt.pid', 'alternate.ready', 'recovery.intent')
              and digest(fetch('nas-'+leaf)) == pin, 'archive digest')
    _, native, alt, back, again = fetch('nas-hooks.log').decode('ascii').splitlines()
    pid, birth = ready['alternate_pid'], ready['alternate_birth']
    check(back == again and back != native and ' native tty=' in native and ' native tty=' in back
          and back+'\n' == fetch('return.log').decode('ascii'), 'recovery')
    check(alt.startswith(f'LCD_WORKER {pid} {birth} alternate tty='), 'monitor role')
    watches = int(alt.split('watches=')[1])
    stages = [row.split() for row in fetch('nas-events').decode('ascii').splitlines()]
    check([s[0] for s in stages] == PHASES and int(stages[2][1]) == ready['keeper_ms'], 'events')
    frames = {k: parse_idle(fetch('lease/idle-'+k+'.log'), native if k == 'native' else alt) for k in IDLE}
    check(pins['lease/idle-alternate.log'] == ready['alternate_idle_sha256'], 'initial idle')
    post_rx = json.loads((ge0/'independent-post.json').read_bytes())
    check(post_rx['complete'] and post_rx['ge0_ring_restored'] and
          f'lcd_same {pid} {birth}' in post_rx['lines'], 'same worker at GE0 close')
    return dict(inputs=pins, elf=plan['assets']['qcontrol-lcd'], lua_delta=plan['assets'].get('a125-monitor.lua'),
                watches=watches, idle=frames, phases_ms={k: int(v) for k, v, *_ in stages},
                transfer=physical.export(ge0, dict(roles, lcd=pid)))


def aligned(item):
    """Unwrap only the audited RX byte wrap on the 32-bit port, on a copy.

    Both software samples span the transition. The enclosing MIB frames
    have matching hardware byte and packet deltas. Reject any other case.
    """
    mac, cpu = item['mac'], item['cpu']
    if mac[1]['rx_bytes'] >= mac[0]['rx_bytes']:
        return item
    expected = mac[1]['good_octets_received']-mac[0]['good_octets_received']
    packets = mac[1]['good_frames_received']-mac[0]['good_frames_received']
    check(0 < expected < 2**32 and 0 < packets == mac[1]['rx_packets']-mac[0]['rx_packets']
          and all(mac[0][k] == mac[1][k] for k in ('rx_errors', 'rx_discard', 'bad_frames_received')),
          'unmatched receive counters')
    for pair, name in [(mac, 'rx_bytes'), (cpu, 'ge0_rx_bytes')]:
        check(0 <= pair[1][name] < pair[0][name] < 2**32, 'non-paired wrap')
    check(mac[1]['rx_bytes']+2**32-mac[0]['rx_bytes'] == expected and
          abs(cpu[1]['ge0_rx_bytes']+2**32-cpu[0]['ge0_rx_bytes']-expected) < 65536,
          'independent 64-bit MIB')
    return dict(item, mac=[mac[0], dict(mac[1], rx_bytes=mac[1]['rx_bytes']+2**32)],
                cpu=[cpu[0], dict(cpu[1], ge0_rx_bytes=cpu[1]['ge0_rx_bytes']+2**32)])


def replay(data, ref):
    check(data['schema'] == 'opt03-lcd-1' and set(data['runs']) == set(ELF)
          and digest(ref) == data['prior_sha256'], 'dataset')
    prior = json.loads(ref)['turns']['ge0-cadence-02']
    check(prior['complete'] and not prior['stderr'], 'prior')
    trees = {'cadence04': family.census(prior['doses'][4])}
    series = {}
    for key in ELF:
        exp = data['runs'][key]
        check(exp['elf'] == ELF[key] and exp['lua_delta'] == (LUA if key == 'event' else None)
              and exp['watches'] == (5 if key == 'event' else 0), 'installed variant')
        times = exp['phases_ms']
        stamps = [times[k] for k in PHASES]
        check(stamps == sorted(stamps) and stamps[-1]-stamps[0] < 210000, 'lease')
        check(set(exp['idle']) == set(IDLE), 'idle windows')
        initial, left, right = (exp['idle'][i] for i in IDLE)
        tx = exp['transfer']
        check(tx['complete'] and not tx['stderr'] and [d['profile'] for d in tx['doses']] ==
              ['ref', 'obs', 'ref'], 'order')
        check(initial[-1]['cs'][1]*10 <= times['ARMED'] and times['READY'] <= left[0]['cs'][0]*10
              and right[-1]['cs'][1]*10 <= times['STOP']+10, 'idle position')
        doses = []
        for raw in tx['doses']:
            rx = raw['rx']
            check(rx['mode'] == 'copy' and rx['mib'] == 256 and raw['control'] == 16, 'geometry')
            check(left[-1]['cs'][1]*10000000 < rx['start_mono_ns']
                  and rx['start_mono_ns']+rx['elapsed_ns'] < right[0]['cs'][0]*10000000, 'exposure')
            sample = aligned(raw)
            item = physical.inspect(sample)
            item['rx_bytes_wrap'] = sample is not raw
            if raw['profile'] == 'obs':
                check('lcd' in item['tasks'] and item['trace']['header']['mask'] == 704, 'OBS profile')
                if key == 'event':
                    trees['event01'] = family.census(raw)
            doses.append(item)
        series[key] = dict(idle={k: idle_delta(exp['idle'][k]) for k in IDLE}, doses=doses,
                           probe=continuity.probe_cost(*(v['stats'] for v in doses)))
    return dict(series=series, trees=trees)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('capture', type=Path)
    cli.add_argument('prior', type=Path)
    cli.add_argument('--private', type=Path)
    cli.add_argument('--roles', type=Path)
    cli.add_argument('--details', action='store_true')
    args = cli.parse_args()
    ref = args.prior.read_bytes()
    if args.private:
        roles = json.loads(args.roles.read_bytes())
        data = dict(schema='opt03-lcd-1', prior_sha256=digest(ref),
                    runs={k: export(args.private, k, roles) for k in ELF})
    else:
        data = json.loads(args.capture.read_bytes())
    report = replay(data, ref)
    if args.private:
        with args.capture.open('x') as out:
            json.dump(data, out, sort_keys=True, separators=(',', ':'), allow_nan=False)
            out.write('\n')
    if args.details:
        print(json.dumps(report, indent=2, allow_nan=False))
        return
    for name, run in report['series'].items():
        m = run['doses'][1]['tasks']['lcd']
        idle = [run['idle'][k] for k in IDLE[1:]]
        print(name, 'voluntary', [i['voluntary'] for i in idle], 'ticks', [i['total_ticks'] for i in idle],
              'pairs with LCD at 310/510 ms', m['pairs_both'], m['pairs_510_both'])
    for name, r in report['trees'].items():
        print(name, len(r['members'])-1, 'children, residual ns',
              {k: t['residual_ns'] for k, t in r['branches'].items()})


if __name__ == '__main__':
    main()
