"""Prediction for a single new ARM926 loopback boot, before opening any output."""
import json
from .engine import Engine


def trial(contended, quantum=2000):
    e = Engine(quantum)
    sinks, progress = [], []

    def request():
        e.launch('server', iter([('task', 80_000)]), sink)

    def sink():
        sinks.append(e.now)
        if len(sinks) == 16:
            e.stop()
        else:
            request()

    def background():
        e.launch('worker', iter([('task', 20_000)]), credit)

    def credit():
        progress.append(e.now)
        background()

    request()
    if contended:
        background()
    cpu = e.run()
    return dict(duration_us=e.now, pauses_ge130ms=sum(b-a >= 130000 for a,b in zip([0]+sinks,sinks)),
                sink_us=sinks, completed_credits=len(progress), cpu_us=cpu['server','task'])


def forecast():
    return dict(id='sim07-arm926-b01', order='ABBA', group='one boot, no fit',
                domain='Loopback QD1 16 x 64 KiB. Server CPU 80 ms/request. B adds equal-priority CPU work per 20 ms.',
                expected={k: trial(k == 'B') for k in 'AB'},
                tests={'duration_B_over_A_ratio':[1.6,2.4], 'pauses_A_max':2, 'pauses_B_min':12,
                       'credits_B_range':[48,80], 'server_cpu_us_range':[1200000,1500000]},
                scoring='All per window except ratio of arm mean durations. Intervals include first. Inclusive bounds. '
                        'Allow 20% dilation vs ideal sharing and three scheduling ticks around threshold. '
                        'Semantic check only. No timing transfer to physical hardware.')


if __name__ == '__main__':
    print(json.dumps(forecast(), sort_keys=True, indent=2))
