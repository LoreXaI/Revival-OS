"""Counterexample to using average throughput to predict continuity."""
import json
from .engine import Engine


def pattern(bursty):
    e = Engine()
    sinks = []

    def next_response():
        if len(sinks) == 16:
            e.stop()
            return
        delay = (320000 if len(sinks) % 4 == 3 else 0) if bursty else 80000
        e.launch('server', iter([('task', 80000), ('delay', delay)]), sink)

    def sink():
        sinks.append(e.now)
        next_response()

    next_response()
    cpu = e.run()
    gaps = [b-a for a, b in zip([0]+sinks, sinks)]
    return dict(duration_us=e.now, cpu_us=cpu['server','task'], max_us=max(gaps),
                gaps_us=gaps, pauses_ge300ms=sum(d >= 300000 for d in gaps))


def forecast():
    return dict(id='sim07-arm926-b02', order='ABBA', group='new guest boot, one group, no fit',
                expected={k: pattern(k == 'B') for k in 'AB'},
                tests={'duration_B_over_A_ratio':[.9,1.1], 'pauses_A_max':0, 'pauses_B_range':[4,4],
                       'server_cpu_us_range':[1200000,1500000], 'max_gap_B_over_A_min':1.8},
                scoring='All per window except ratios of arm means. Inclusive including first. '
                        'Duration within 10% between arms, pause gap above 1.8 vs ideal 2.5. '
                        'Repeated ARM926 80ms service, 16 x 64KiB QD1 plus 80ms wait per response '
                        'or 320ms at each fourth. Tests timing shape only; chosen after b01, no fit.')


if __name__ == '__main__':
    print(json.dumps(forecast(), sort_keys=True, indent=2))
