"""Score frozen outcomes, reconstruct all 92 milestones from the public trace."""
from hashlib import sha256
import json
from pathlib import Path
from statistics import mean

from . import control, continuity, freeze, network
from .guest.reduce_guest import replay

HERE = Path(__file__).parent
PUBLIC = network.ROOT.parent/'sim07'/'v1'
PINS = dict(guest='d538f676199856bde9a6b6f00ef165332613ae9d7dbe9c6d221093f7f4f08471',
            continuity='29b7e9b5593dd631b7bbd7ba32787d9640b8673109290d92360f6f60e63e7481',
            smb='3e93a1c912d4bb8385aaed0a3b2d098bb8e78ad8426662f2f75d341b020bb932')


def frozen(name):
    raw = (HERE / (name+'-freeze.json')).read_bytes()
    if sha256(raw).hexdigest() != PINS[name]:
        raise ValueError('changed forecast')
    module = dict(guest=control, continuity=continuity, smb=freeze)[name]
    if module.forecast() != json.loads(raw):
        raise ValueError('forecast drift')
    return json.loads(raw)


def inside(value, limits):
    return limits[0] <= value <= limits[1]


def guest(name, folder=PUBLIC):
    spec = frozen(name)
    data = replay(json.loads((folder/(spec['id']+'.json')).read_bytes()))
    if data['freeze_sha256'] != PINS[name] or data['session'] != spec['id']:
        raise ValueError('wrong session')
    rows = data['windows']
    tests = spec['tests']
    def ratio(key):
        a,b = (mean(r[key] for r in rows if r['arm'] == arm) for arm in 'AB')
        return b/a
    d, g = ratio('elapsed_ns'), ratio('max_gap_ns')
    verdicts = dict(duration=inside(d,tests['duration_B_over_A_ratio']))
    if name == 'continuity':
        verdicts['max_gap'] = g >= tests['max_gap_B_over_A_min']
    result = []
    for r in rows:
        arm = r['arm']
        exp = spec['expected'][arm]
        n = r['pauses']
        status = dict(cpu=inside(r['server']['cpu_ns']/1000,tests['server_cpu_us_range']))
        if arm == 'A':
            status['pauses'] = n <= tests['pauses_A_max']
        elif name == 'guest':
            status['pauses'] = n >= tests['pauses_B_min']
            status['credits'] = inside(r['work_completed'],tests['credits_B_range'])
        else:
            status['pauses'] = inside(n,tests['pauses_B_range'])
        result.append(dict(arm=arm, index=r['index'], duration_ns=r['elapsed_ns'],
                           forecast_minus_observed_ns=1000*exp['duration_us']-r['elapsed_ns'],
                           retx=r['retrans_before_close'], server_cpu_ns=r['server']['cpu_ns'],
                           max_gap_ns=r['max_gap_ns'], pauses=n, credits=r['work_completed'],
                           wait_ns=sum(r['wait_intervals_ns']), tests=status))
    return dict(id=spec['id'], duration_ratio=d, max_gap_ratio=g, windows=result, tests=verdicts,
                passed=all(verdicts.values()) and all(all(x['tests'].values()) for x in result))


def relative(expected, observed):
    if observed <= 0:
        raise ValueError('nonpositive duration')
    return (expected-observed)/observed


def compare(rows):
    spec = frozen('smb')
    rules = spec['rules']
    result = []
    if [r['cap_B'] for r in rows] != [cap*network.MIB for cap in (8,1,1,8)]:
        raise ValueError('order')
    for r in rows:
        cap = r['cap_B']//network.MIB
        expected = spec['predictions'][str(cap)]
        ts = r['delivery_ns']
        if (len(ts)!=((49+cap-1)//cap) or r['peak_reads'] != 1 or ts[0]<=0 or ts[-1]>r['app_ns']
                or any(x>=y for x,y in zip(ts,ts[1:])) or r['fit_allowed'] is not False):
            raise ValueError('unmatched geometry')
        marks = {str(n): ts[n//cap-1] for n in (16,24,32,40,48)}
        left, right = marks['32']-marks['16'], marks['48']-marks['32']
        gaps = [b-a for a,b in zip([0]+ts,ts)]
        pauses = sum(v>=500000000 for v in gaps)
        if pauses != r['count_ge_500ms'] or max(gaps)!=r['max_gap_ns']:
            raise ValueError('delivery definition')
        timing = relative(expected['duration_us']*1000,r['app_ns'])
        errors = [relative(pred*1000,obs) for pred,obs in zip(expected['intervals_us'],(left,right),strict=True)]
        drift = expected['delta_us']*1000-(right-left)
        verdict = dict(duration=abs(timing)<=rules['max_relative_duration_error'],
                       intervals=all(abs(v)<=rules['max_relative_interval_error'] for v in errors),
                       delta=abs(drift)<=rules['equal_volume_delta_error_us']*1000)
        result.append(dict(id=r['id'].removeprefix('eth06-f6-92-d-'),read_mib=cap,thresholds_ns=marks,intervals_ns=[left,right],
                           final_minus_initial_ns=right-left, delta_error_ns=drift, duration_error=timing,
                           interval_errors=errors, tests=verdict, time_pass=all(verdict.values()),
                           gap_error_ns=expected['max_gap_us']*1000-max(gaps),
                           pauses=pauses,band_pass=inside(pauses,rules['pauses_ge500ms'][str(cap)])))
    pairs=[]
    for a,b in ((0,1),(3,2)):
        ratio=rows[a]['app_ns']/rows[b]['app_ns']
        passed=ratio>=rules['min_rate_ratio_1_over_8'] and result[a]['band_pass'] and result[b]['band_pass']
        pairs.append(dict(ratio_1_over_8=ratio, directional=passed,
                          quantitative=passed and result[a]['time_pass'] and result[b]['time_pass'],
                          sign_correct=(ratio-1)*(spec['predictions']['1']['MiB_s']-spec['predictions']['8']['MiB_s'])>0))
    return dict(windows=result,pairs=pairs)


def report(folder=PUBLIC):
    historical = compare(network._read('live-92-v1/physical')['admitted'])
    plan = (folder/'retro92-plan.json').read_bytes()
    if sha256(plan).hexdigest() != frozen('smb')['historical_plan_sha256']:
        raise ValueError('wrong plan')
    raw = (folder/'retro92-results.json').read_bytes()
    b = json.loads(raw)
    if (sha256(raw).hexdigest() != '03fda5b5c57ef7551575f4f249930499f0d9cac9a499fc64c562b3ca5d84ce18'
        or b['plan_sha256'] != frozen('smb')['historical_plan_sha256'] or not b['not_for_fit']):
        raise ValueError('unrecognized physical review')
    for x,y in zip(historical['windows'],b['results'],strict=True):
        if any(x[k]!=v for k,v in y.items()):
            raise ValueError('public trace and replay of private receipts disagree')
    return dict(schema='sim07-score-v1', predictions=PINS, fit_allowed=False,
                independent_guest=[guest(n,folder) for n in ('guest','continuity')],
                retrospective_only_92=historical)


if __name__ == '__main__':
    print(json.dumps(report(), indent=2, sort_keys=True))
