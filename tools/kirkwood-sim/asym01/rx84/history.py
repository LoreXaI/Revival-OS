"""Cross-check physical ETH-06 windows. No fit or hardware access."""
from pathlib import Path
import json
import hashlib

ROOT = Path(__file__).resolve().parents[4]/'wiki/docs/testing/evidence/eth06'
PINS = {
 'turn84-v1/plateau-84a':'8c4850469e741d21153e5bb8f485e41840cfc709a7f7664f181730ec1e6bf065',
 'f5-84-v1/core':'bb0307bafe2fde8dd63c594e2230582e5854e852a7dcc54598dd1403abc3ba69',
 'f6-86-v1/cross':'abb873ba89909dc0614daf91c00768015a982aa0c49bb9bab9b171fecb2e45d5',
}


def read(name, pin):
    raw = (ROOT/(name+'.json')).read_bytes()
    if hashlib.sha256(raw).hexdigest()!=pin:
        raise ValueError(name)
    return json.loads(raw)


def main():
    a,b,c = [read(k,v) for k,v in PINS.items()]
    out = dict(pins=PINS, programs=a['programs'], fit_allowed=False)
    for role in ('rx','tx'):
        f = c['physical_84a']['windows'][role+'_dual']
        g = b['free_84a'][role]
        rows = [r for r in a['rows'] if r['id'] in f['ids']]
        dose = sum(r['size_B'] for r in rows) // 2**20
        ns = max(r['time'][2] for r in rows)-min(r['time'][1] for r in rows)
        cpu = sum(r[role]['cpu_ns'] for r in rows)
        segs = sum(r[role]['tcp'][f['segment_counter']] for r in rows)
        if not (dose==512 and len(rows)==2 and ns==f['body_ns']
                and cpu==f['endpoint_cpu_ns'] and segs==f['segments']
                and abs(dose*1e9/ns-g['actual_MiB_s'])<1e-8):
            raise ValueError(role)
        out[role] = dict(body_ns=ns, MiB_s=dose*1e9/ns, dose_MiB=dose, segments=segs,
                         process_ns=cpu, retrans=f['sender_retrans'], estimates=g['estimates'],
                         windows={r['port']:dict(ticks=r['nas_ticks'], span_ns=r['tick_span_ns'],
                            time_ns=r['time']) for r in rows},
                         ns_for_one_point_per_segment=ns*.01/segs)
    t = out['rx']['windows']['ge1']['ticks']
    if t!=[195,0,230,0,0,0,311,0]:
        raise ValueError(t)
    out['user_ceiling'] = dict(user_pct=100*t[0]/sum(t), ticks_ms_MiB=[i*10/512 for i in t],
        excess_ns_if_added=out['rx']['process_ns']+(t[6]-sum(t))*10000000,
        ideal_MiB_s_if_all_user_removed=51200/(sum(t)-t[0]),
        ms_MiB_needed_for_90=sum(t)*10/512-1000/90,
        equivalent_user_fraction_for_90=(sum(t)-51200/90)/t[0],
        comparisons=8192, logical_read_MiB=1024, ns_check_for_one_point=out['rx']['body_ns']*.01/8192)
    out['tx']['ns_ack_one_point_if_segments_per_ack'] = {
        k:out['tx']['ns_for_one_point_per_segment']*k for k in (2,16)}
    print(json.dumps(out, indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
