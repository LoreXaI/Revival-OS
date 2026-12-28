"""Finite two-service workloads for checking lead time, not host training data."""
from itertools import product
from sim07.model import Case, COST, DISK, Engine, MIB, PROFILE, stages

# Steps last one second. Offered demand is known only in the synthetic sender.
SCHEDULES = {
    'rx': (8,8,8,12,16,20,24,28,32,36,40,44,32,20,8,8),
    'nfs': (8,8,8,16,24,32,36,40,44,48,52,56,48,32,16,8),
}
NAMES = ('busy80','busy_slope','delivery','budget','blind')


def sequence(service, variant, jump):
    caps = SCHEDULES[service]
    if jump:
        caps = (8,)*5 + (max(caps),)*3 + (8,)*3 + (max(caps),)*2 + (8,)*3
    c = Case('smb1',rival=service,variant=variant)
    e = Engine()
    rows = []
    at = [0]
    received = 0
    prev = 0
    queue = 0
    sending = False
    second = 1000000

    def send(primary):
        nonlocal queue, sending
        if not primary:
            if not queue or sending:
                return
            queue -= 1
            sending = True
        name,port = ('smb1','GE0') if primary else (service,'GE1')
        size = PROFILE[name][0]
        net = COST(name,size,port,variant=variant)
        def done():
            nonlocal received, sending
            if primary:
                at.append(e.now)
            else:
                received += 1
                sending = False
            send(primary)
        e.launch(name,stages(c,net,DISK('ram')['read'],size,0,0),done)

    def offer():
        nonlocal queue
        queue += 1
        send(False)

    def measure():
        nonlocal prev
        idle = e.clock.totals['idle']//1000
        total = received
        start = e.now-second
        gaps = [b-a for a,b in zip(at,at[1:]) if b>start]
        rows.append(dict(busy_pct=round(100-(idle-sum(r['idle_us'] for r in rows))/10000),
                         idle_us=idle-sum(r['idle_us'] for r in rows),
                         delivered_blocks=total-prev, backlog_blocks=queue+int(sending),
                         max_gap_us=max([e.now-at[-1]]+gaps)))
        prev=total

    for i,rate in enumerate(caps):
        # Capture before releasing the next second of offered batches.
        e.later((i+1)*second,'snapshot',measure)
        for j in range(rate*16):
            e.later(i*second+round(j*second/(rate*16)),'offer',offer)
    def background():
        e.launch('system', iter([('task',9000)]), lambda:None)
        e.later(100000,'background',background)
    background()
    send(True)
    e.later(len(caps)*second,'end',e.stop)
    e.run()
    if any(sum(r['delivered_blocks'] for r in rows[:i])+row['backlog_blocks']!=sum(caps[:i])*16
           for i,row in enumerate(rows,1)):
        raise ValueError('lost demand')
    return dict(service=service,variant=variant,jump=jump,caps=list(caps),rows=rows)


def evaluate(traces):
    counts = {name:dict(tp=0,fp=0,tn=0,fn=0) for name in NAMES}
    for t in traces:
        rows, caps=t['rows'],t['caps']
        reference=max(r['max_gap_us'] for r in rows[:3])
        def short(i, factor):
            return rows[i]['delivered_blocks'] < factor*caps[i]*16
        for i in range(2,len(rows)-1):
            # Score only onset, excluding any already overloaded second and backlog drain.
            if short(i,.9) or rows[i]['backlog_blocks']>caps[i]*16*.1:
                continue
            busy=rows[i]['busy_pct']
            flags=dict(busy80=busy>=80,
                       busy_slope=busy>=70 and busy-rows[i-1]['busy_pct']>=3,
                       delivery=rows[i]['max_gap_us']>=reference*1.10,
                       budget=short(i,.98), blind=False)
            event=short(i+1,.90)
            for name,flag in flags.items():
                counts[name][('t' if flag==event else 'f')+('p' if flag else 'n')]+=1
    return counts


def report():
    traces=[sequence(*args) for args in product(('rx','nfs'), ('low','base','high'), (False,True))]
    return dict(schema='sim07b-lead-v1', fit=False, source='synthetic, GE0 QD1 RAM + GE1',
                block_B=65536, sample_us=1000000, traces=traces,
                tests={name:evaluate([t for t in traces if t['jump']==jump])
                       for name,jump in [('ramp',False),('step',True)]})
