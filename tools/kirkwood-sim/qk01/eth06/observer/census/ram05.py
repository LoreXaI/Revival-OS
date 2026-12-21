"""Cross-check observer closure, hardware windows and optional descriptive residuals."""
from pathlib import Path
import hashlib,json
def need(test):
    if not test: raise ValueError('inconsistent observation')
def replay(base):
    def load(name):return json.loads((base/(name+'.json')).read_bytes())
    def h(name):return hashlib.sha256((base/(name+'.json')).read_bytes()).hexdigest()
    a=load('ram05')
    b=load('binding')
    p=load('plan')
    f=load('forecast')
    c=load('closure')
    r=c['stock']
    parity=c['preflight']
    need(a['sha256']['binding']==h('binding') and h('forecast')==b['forecast_sha256']==a['sha256']['forecast'])
    need(h('plan')==b['plan_sha256']==a['sha256']['plan'] and b['qualification_sha256']==a['sha256']['qualification']==parity['manifest'])
    need(p['context']=={'nfs':'solo','dashboard':False,'disk':'spinning','pressure':False})
    need(f['arm']==a['arm']=='0010' and f['scored'] is b['scored'] is p['fit_allowed'] is False and a['score'] is None)
    need(r['manifest']==a['sha256']['manifest'] and r['fd']['baseline']==r['fd']['release'] and r['fd']['same_identities_and_sockets'])
    need(parity['parity']['fd_totals']==[66]*4 and parity['parity']['calls']==['shell-1','helper-1','helper-2','shell-2'])
    need(r['instrument']==parity['instrument']=='c7e19c5876bf20e79473a7b728847261b041c0ff3126ea80290aebec247f6185')
    for test in (r,parity):
        need(test['fit_allowed'] is test['timing_eligible'] is False and test['cleanup']==test['postflight']=='verified')
        need(test['channel_close_ns']<=test['control_ns']['end']<=test['control_ns']['halt']<test['limits_ns']['deadline']==25*10**9)
        for channel,limit in [('health',9),('irq',3)]:
            v=test['coverage'][channel]
            need(v['post_sample'] and v['max_reply_gap_ns']<=v['silence_limit_ns']==limit*10**9)
    samples=a['sink_from_begin_ns']
    begin,end=r['get_ns']
    need(r['rpc_ns'][3][1]<begin<begin+samples[-1]<=end<r['rpc_ns'][4][0])
    need(len(samples)==7 and a['sizes_B']==[8*2**20]*6+[2**20])
    gaps=[j-i for i,j in zip([0]+samples,samples)]
    need(min(gaps)>0)
    t=a['tcp']['nas']
    need(t['total_retrans']>0 and t['bytes_sent']-t['bytes_retrans']==a['tcp']['pc']['bytes_received'])
    values=dict(elapsed_ns=samples[-1],first_ns=samples[0],gap45_ns=gaps[4],max_gap_ns=max(gaps),
        rate_MiB_s=round(49*10**9/samples[-1],8),smb_4s_MiB=sum(n for n,dt in zip(a['sizes_B'],samples) if dt<=4*10**9)//2**20)
    for k,n in values.items():
        v=a['descriptive_only']['central'][k]
        need(v['forecast_p10_p50_p90']==f['forecast']['central'][k])
        need(abs(n-v['forecast_p10_p50_p90'][1]-v['observed_minus_p50'])<1e-7)
    return values
if __name__=='__main__':
    import sys
    print(json.dumps(replay(Path(sys.argv[1])),sort_keys=True))
