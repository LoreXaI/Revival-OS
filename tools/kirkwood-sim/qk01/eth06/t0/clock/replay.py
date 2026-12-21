"""Controlled test of ETH-T0 v4 clocks. No physical input accepted."""
from pathlib import Path
import hashlib, json, os, runpy, subprocess as sp, tempfile

def pinned(p, sha):
    raw=p.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=sha:
        raise ValueError(p.name)
    return raw.decode()

def simulate(w):
    f,t,h=[Path(os.environ[key]).resolve() for key in ('FIXTURE','TREE','HISTORIC')]
    mm=pinned(t/'drivers/clocksource/mmio.c','a5a27368f490bee7c37e3d3678eed815df798af921900320ee2b3d7b026b3be6')
    pinned(t/'drivers/clocksource/timer-orion.c','7f888676744067cd01c2d1bb2e45dad704ba526e2c5d1941913f527bf1a7fc73')
    (w/'mmio.inc').write_text(mm[mm.index('u64 clocksource_mmio_readl_down'):mm.index('u64 clocksource_mmio_readw_up')])
    legacy=Path('docs/evidence/v1.91-rc1/tools/ethernet/eth-t0/decode.py')
    for src,dst,sha in [
        (f/'decode_h3.py',w/'decode_h3.py','d01b874f06f46f136212e166f92113a438d299ba1f4f0aee86cc765ef91a2ab3'),
        (h/legacy,w/'historic'/legacy,'210682a910e34ddedda9774bd49ba85a28dd9732b8e7cf3bb56de99893e256df'),
        (f/'t0-host.h',w/'t0-host.h','729bfe1926494960c69b387fdb6395bafbfcbb0c0db85d8be6dc29732e1bb0cb')]:
        dst.parent.mkdir(exist_ok=True,parents=True)
        dst.write_text(pinned(src,sha))
    decode=runpy.run_path(str(w/'decode_h3.py'))['capture']
    p=pinned(f/'t0-h3-v4.patch','f1014ccdbdb7d92784d1e83ce1725d891086dc237423adc307f36d91ec814237')
    a='\n'.join(line[1:] for line in p.splitlines() if line.startswith('+'))
    core=a[a.index('struct t0_cause {'):a.index('module_param_cb(')]
    wrapper=a[a.index('static int mv643xx_eth_poll('):].split('#endif')[0]
    zero=a[a.index('if (unlikely(!budget && mp->oom))'):].split('#endif')[0]+'#endif\nreturn 0;\n}'
    # Two synthetic IRQ observations injected before the real OOM/zero path.
    body="""static int t0_poll_body(struct napi_struct *napi,int budget,struct t0_bank *b,struct t0_sample *s){
    struct mv643xx_eth_private *mp=container_of(napi,struct mv643xx_eth_private,napi);
    for(int i=0;i<2;++i){
        t0_irq(mp->dev+i);
        t0_count_cause(mp->dev+i,true,3+i);
    }
    """+zero+"\n abort();\n}\n"
    (w/'t0.inc').write_text('#include <stdlib.h>\n'+core+body+wrapper+'\n')
    flags=['-std=gnu11','-O1','-Wall','-Werror','-Wno-unused-function','-Wno-unused-variable','-I',w,'probe.c','-o']
    sp.run(['gcc','-fno-pie','-no-pie','-fsanitize=address,undefined','-fno-sanitize-recover=all',*flags,w/'host'],check=True)
    sp.run([os.environ['CCARM'],'-static','-march=armv5te','-mfloat-abi=soft',*flags,w/'arm'],check=True)
    raw=sp.check_output([w/'host'])
    assert raw==sp.check_output([os.environ['QEMU'],'-cpu','arm926',w/'arm'])
    out=[]
    rejected=0
    for block in raw.decode().split('CASE ')[1:]:
        hdr,text=block.split('\n',1)
        n,stride,port,wraps=map(int,hdr.split())
        data=decode(text)
        assert data['irq_entries']==n and data['causes']['irq']['exclusive_hist'][3+port]==n
        if n==257 and not port:
            lines=text.splitlines()
            for row,field,new in [(0,6,'0'), (9,9,str(2**64)), (9,-1,'1'), (10,9,'1'), (11,8,'0')]:
                bad=lines[:]
                fields=bad[row].split()
                fields[field]=new
                bad[row]=' '.join(fields)
                try: decode('\n'.join(bad)+'\n')
                except ValueError: rejected+=1
                else: raise AssertionError('malformed bank accepted')
        if port:
            assert data['seen']==data['saved']==data['lost']==0
            continue
        selected=list(range(0,n,stride))
        assert data['seen']==n and data['saved']==min(256,len(selected)) and data['lost']==max(0,len(selected)-256)
        elapsed=2**32-2
        pairs=[]
        for i in range(n):
            if i in selected[:256]:
                r=data['polls'][len(pairs)]
                step=(0,1,2,1,13)[i%5]
                pairs.append(step*5)
                assert [r[k] for k in ('entry_ns','tail_ns','body_return_ns')]==[(elapsed+j)*5 for j in (1,2,3)]
                assert r['clock_pair_delta_ns']==pairs[-1] and r['irq_entries']==[1,1]
                elapsed+=4+step
            elapsed+=2**24
        assert wraps==elapsed//2**32
        out.append(dict(seen=n,stride=stride,saved=data['saved'],lost=data['lost'],skipped=n-len(selected),
                        mock_wraps=wraps,mock_pair_hist={str(k):pairs.count(k) for k in sorted(set(pairs))}))
    assert len(out)==7 and rejected==5
    return dict(schema='eth06-clock-v1',fit_allowed=False,physical=False,assumed_tick_ns=5,
                source='synthetic',rejected=rejected,equal_host_arm=True,sha256=hashlib.sha256(raw).hexdigest(),cases=out)

if __name__=='__main__':
    if not __debug__: raise RuntimeError('Assertions required')
    with tempfile.TemporaryDirectory(dir=Path.cwd()) as temp:
        os.environ['TMPDIR']=temp
        print(json.dumps(simulate(Path(temp)),indent=2))
