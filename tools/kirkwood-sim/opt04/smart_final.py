# SPDX-License-Identifier: GPL-2.0
"""SMART-FINAL-01. Read-only replay of archived signals, fixture costs and workload envelopes."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess

from . import sched

HERE = Path(__file__).parent
REV = '32ab10b0c83cac16a5feedd59edd013185afb8ad'
SOURCE = 'wiki/docs/testing/evidence/smart-01/unified-v1/'
PINS = {
    'report': 'f8c30a57fe2166bd70deb3beba084da7f4ea1a0002a230ee5d9f9f2fbc512266',
    'profiles': '5dad43f15f3a31d4b296d5c8ecbf4510b4cc20b196f41e0416252a18c3fa9b9c',
    'settling': '64a324fa880d67278a00d07afeb044b8f9ea7a1ff8b24068ccf8155ae4ade728',
    'windows': 'dd6fd6d0258f4b15553aabd4402e1e5490a23c6898c902c953dae18f08833c71',
}
CONSOLE = '571820839ab83cfb4e4a9b9853d8ecfe58b08d60bbb64e6ae3fa4dbb778a06da'
PROFILES = '9fdc706cfe15fcce80d44e2f58afb43bce17c1e158e8f25def8a594c5c421811'


def checked(raw, pin):
    sched.require(sha256(raw).hexdigest() == pin, 'wrong evidence digest')
    return raw


def evidence(name):
    key = REV + ':' + SOURCE + name + '.json'
    raw = subprocess.check_output(['git', 'show', key], cwd=HERE)
    return json.loads(checked(raw, PINS[name]))


def profiles(console=None):
    if console is None:
        raw = (HERE / 'smart_final_profiles.txt').read_bytes()
    else:
        all_lines = checked(console.read_bytes(), CONSOLE).splitlines()
        sched.require(b'FINISH rc=0' in all_lines and
                      b'PASS SMART-FINAL-01 ARM926 profiles and substitutions' in all_lines, 'guest')
        raw = b''.join(line+b'\n' for line in all_lines if line.startswith(b'PROFILE '))
    pairs = {}
    for line in checked(raw, PROFILES).decode('ascii').splitlines():
        _, case, mode, rc, commands, d0, _, built, run, version = line.split()
        record = dict(rc=int(rc), cdb=int(commands), d0=int(d0))
        pair = pairs.setdefault(case, record)
        sched.require(mode not in pair and all(pair[k] == v for k, v in record.items()), 'profile parity')
        pair[mode] = dict(compiled=int(built), executed=int(run), version=int(version))
    sched.require(all('builtin' in p and 'trial' in p for p in pairs.values()), 'partial pairs')
    return pairs


def ata(power=0, poll=0, full=0):
    """Successful synthetic SAT16 paths only. Counts by command family, no issue order."""
    sched.require(all(type(v) is int and v >= 0 for v in (power, poll, full)), 'negative count')
    reads = poll + full
    return dict(E5=power+reads, EC=reads, D0=reads, D1=reads, DA=reads,
                D5_error=full, D5_selftest=full)


def member(power, *, host=False, test=None, raid=False, age=0, uncertain=False):
    sched.require(test in (None, 'short', 'long'), 'test')
    active = None if uncertain else test is not None
    status = sched.classify(power=power, power_age_s=age, host=host, internal=active, raid=raid)
    return dict(power_sample=power, host_quiet=None if host is None else not host,
                selftest=test, power_age_s=age, **status)


def scenarios():
    """One synthetic pair of observations. No assumption about steady polling or additional grants."""
    spinning, standby = member('spinning'), member('standby')
    cases = dict(standby_both=[standby, standby], ordinary=[member('spinning', host=True), spinning],
                 quiet_both=[spinning, spinning], check=[member('spinning', raid=True)] * 2,
                 expired=[member('spinning', age=76), standby],
                 timeout=[member('unknown', uncertain=True), standby],
                 checksum=[member('spinning', uncertain=True), standby],
                 device_change=[member(None, host=None, uncertain=True), standby])
    for role in (0, 1):
        for label, working in [('one', spinning), ('short', member('spinning', test='short')),
                               ('long', member('spinning', test='long')),
                               ('overlap', member('spinning', test='long', host=True, raid=True))]:
            other = standby if label != 'overlap' else member('spinning', raid=True)
            cases[f'{label}_{role}'] = [other, working] if role else [working, other]
    return cases


def windows(data):
    # The 210 s Health renewal threshold differs from the 120 s reuse TTL.
    # Preserve the measured phase envelopes, never sum independently chosen extrema.
    rows = {}
    for label, row in data.items():
        fields = ('passive', 'polls', 'renewed')
        path = None
        if all(row[k][0] == row[k][1] for k in fields):
            path = ata(*(row[k][0] for k in fields))
            sched.require([sum(path.values())]*2 == row['total'] and [path['D0']]*2 == row['d0'],
                          'command budget')
        rows[label] = dict(row, success_path=path)
    return rows


def cost_ms(cost):
    n, ticks, tasks, elapsed = map(sum, zip(*cost['raw'], strict=True))
    sched.require(n > 0 and round(ticks * 10 / n, 3) == cost['cpu_ms']
                  and round(elapsed / n, 3) == cost['elapsed_ms'] and tasks/n == cost['tasks'], 'cost')
    return dict(cpu_ms=cost['cpu_ms'], tasks=cost['tasks'], elapsed_ms=cost['elapsed_ms'])


CPU_CONSOLE = '0dd8479d3e6c8a0aea22cec0ebc5d37c1d6fee3268571f2c0b13dd19947bc536'
CPU_EXTRACT = '073acc8d09dce604e1be90664ffbb8787dd6c308b35ad23e7b3fc812d4166591'


def paired_cpu(console=None):
    if console is None:
        raw = (HERE / 'smart_final_cpu.txt').read_bytes()
    else:
        lines = checked(console.read_bytes(), CPU_CONSOLE).splitlines()
        sched.require(b'FINISH rc=0' in lines, 'unfinished guest')
        raw = b''.join(line+b'\n' for line in lines if line.startswith(b'CPU '))
    groups = {'builtin': [], 'installed': []}
    order = ['builtin', 'installed', 'installed', 'builtin']
    for name, row in zip(order, checked(raw, CPU_EXTRACT).decode('ascii').splitlines(), strict=True):
        prefix, mode, n, ticks, tasks, start, end = row.split()
        sched.require(prefix == 'CPU' and mode == name and n == tasks == '8', 'invalid CPU pair')
        groups[name].append([int(n), int(ticks), int(tasks), round((float(end)-float(start))*1000)])
    result = {}
    for mode, rows in groups.items():
        n, ticks, tasks, elapsed = map(sum, zip(*rows, strict=True))
        result[mode] = dict(raw=rows, cpu_ms=ticks*10/n, tasks=tasks/n, elapsed_ms=elapsed/n)
    return result


def replay(console=None, cpu_console=None):
    source = evidence('report')
    final = source['final']
    traces = {line.split()[1]: list(map(int, line.split()[2:])) for line in final['observations']
              if line.startswith('TRACE ')}
    for operation, path in [('protected', ata(power=1)), ('share', ata(poll=1)), ('full', ata(full=1))]:
        sched.require(traces[operation] == [sum(path.values()), path['D0']], 'guest paths')
    settling = evidence('settling')
    thermal = []
    for edge in settling['boundary']:
        disk = edge['thermal']['thermal-disk']
        thermal.append(dict(members=edge['members'], reason=edge['reason'],
                            fan_request=edge['thermal']['thermal-state']['level'],
                            sample_age_at_publication_s=[int(disk['uptime_s']) - int(disk['roles'][r]['sampled_uptime_s'])
                                                         for r in ('0','1')]))
    historical = sched.replay(sched.archived())
    return dict(schema='opt04-smart-final-1',
                sources=dict(commit=REV, path=SOURCE, pins=PINS, sf_console=CONSOLE,
                             sf_extract=PROFILES, physical=sched.PIN,
                             cpu_console=CPU_CONSOLE, cpu_extract=CPU_EXTRACT),
                physical_h3=dict(long=historical['pooled'], transition=thermal,
                                 boundary_counts=settling['boundary_counts'],
                                 boundary_ms={k:10*v for k,v in settling['boundary_ticks'].items()},
                                 thermal_cpu_ms=None, limits=settling['limits']),
                arm926_synthetic=dict(sf_profiles=profiles(console), sf_warm_full=paired_cpu(cpu_console),
                                      earlier_paths={k:{name:cost_ms(c) for name,c in source[k]['costs'].items()}
                                                     for k in ('baseline', 'final')},
                                      earlier_lookups=[{k:cost_ms(v) for k,v in trial['costs'].items()}
                                                       for trial in evidence('profiles')],
                                      limits=source['limits']),
                simulated=dict(health_renewal_s=210, poll_reuse_s=120, thermal_limit_s=300,
                               cases=scenarios(), windows=windows(evidence('windows')),
                               dashboard_extra_ata=0, dashboard_cpu_ms=None,
                               pause=dict(new_starts=0, aborts=0, ongoing='observe_until_terminal'),
                               timeout=dict(reissue_after_uncertain_delivery=False, cdb=None),
                               shutdown=dict(certify_active=False, aborts=0),
                               limits=['success_path_is_a_model_not_an_ATA_trace',
                                       'synthetic_overlap_is_not_permission_to_start',
                                       'no_terminal_log_or_start_in_steady_windows',
                                       'no_addition_of_nested_or_alternative_costs',
                                       'no_calibration_or_Feroceon_speedup']))


if __name__ == '__main__':
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument('--console', type=Path, help='optional original private sf-boot2 console for verification')
    args.add_argument("--cpu-console", type=Path, help="optional original private sf-boot6 console")
    options = args.parse_args()
    print(json.dumps(replay(options.console, options.cpu_console), sort_keys=True, indent=2))
