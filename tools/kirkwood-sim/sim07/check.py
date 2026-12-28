"""Score per boot. Distinguish the ext4 transfer control from the tmpfs specification."""
from hashlib import sha256
import json
from pathlib import Path
from statistics import mean

from .guest.b03.reduce import calculate
from .guest.b04.reduce import calculate as ram_calculate
from .model import Case, simulate

PIN = '09a398a392a2214be7c13557b4080b2c420f2e44ada34fa854f1970869897f07'


RAM_PIN = 'ce86c61f7935f701dc7275a533ebad6ab24d6c43aa47a52fc8fbe00f9ddc2569'


def frozen(ram=False):
    if ram:
        raw = Path(__file__).with_name('ram-freeze.json').read_bytes()
        spec = json.loads(raw)
        before = frozen()
        if sha256(raw).hexdigest() != RAM_PIN or any(
                spec[k] != v for k,v in before.items() if k != 'session'):
            raise ValueError('changed terms for explicit tmpfs')
        return spec
    raw = Path(__file__).with_name('check-freeze.json').read_bytes()
    if sha256(raw).hexdigest() != PIN:
        raise ValueError('check forecast changed')
    spec = json.loads(raw)
    for name, row in spec['prediction'].items():
        cap, phase = name.split('-')
        disk = 'ram' if phase == 'idle' else 'ram-raid1-check'
        s = simulate(Case('smb'+cap, disk=disk))['primary']
        if row != [s[k] for k in ('MiB_s','max_gap_us','pauses_ge500ms')]:
            raise ValueError('model drift for '+name)
    return spec


def split_time(row):
    """Descriptive only. All endpoints are on the same client monotonic clock."""
    prep = outstanding = receive = previous = 0
    for sent, received, sink in row['rows']:
        prep += sent-previous
        outstanding += received-sent
        receive += sink-received
        previous = sink
    if prep+outstanding+receive+row['tail_ns'] != row['duration_ns']:
        raise ValueError('client clock imbalance')
    return dict(to_submit=prep, submit_to_recv=outstanding, recv_to_sink=receive, tail=row['tail_ns'])


def report(folder, ram=False):
    spec = frozen(ram)
    pin = RAM_PIN if ram else PIN
    data = json.loads((folder/(spec['session']+'.json')).read_bytes())
    plan = data['source']['plan']
    rows = (ram_calculate if ram else calculate)(data['source'])
    schema = 'sim07-arm926-smb-ram-v1' if ram else 'sim07-arm926-smb-v1'
    names = [str(x['read_MiB'])+'-'+x['md'] for x in rows]
    if (data['schema'] != schema or data['fit'] is not False or
            data['windows'] != rows or plan['session'] != spec['session'] or
            plan['freeze_sha256'] != pin or names != spec['order']):
        raise ValueError('wrong SMB release')
    rates = [49e9/r['duration_ns'] for r in rows]
    tests = {}
    for phase in ('idle','check'):
        a,b = [names.index(k+'-'+phase) for k in ('8','1')]
        ratio = rates[b]/rates[a]
        flags = dict(rate=ratio >= .90, gap=2*rows[b]['max_gap_ns'] < rows[a]['max_gap_ns'],
                     small=rows[b]['pauses_ge_500ms']==0, large=4<=rows[a]['pauses_ge_500ms']<=6)
        tests[phase] = dict(tests=flags, rate_1_over_8=ratio, passed=all(flags.values()))
    shifts = {}
    for cap in ('1','8'):
        idle = [rate for name,rate in zip(names,rates) if name==cap+'-idle']
        concurrent = rates[names.index(cap+'-check')]
        predicted = spec['prediction'][cap+'-check'][0]/spec['prediction'][cap+'-idle'][0]
        observed = concurrent/mean(idle)
        spread = max(idle)-min(idle) if len(idle)>1 else None
        resolved = spread is None or spread < abs(mean(idle)-concurrent)
        shifts[cap] = dict(check_over_idle=observed, forecast=predicted,
                           error=predicted-observed, within_005=abs(predicted-observed)<=.05,
                           idle_spread_MiB_s=spread, slowdown=observed<1 if resolved else None)
    return dict(session=spec['session'], fit=False, freeze_sha256=pin, MiB_s=rates,
                scope='tmpfs' if ram else 'ext4 RAID1, outside RAM protocol, descriptive only',
                continuity=tests, interference=shifts,
                descriptive_client_ns=[split_time(r) for r in rows])
