"""Reproduce the ETH-06 ARM object checks in disposable, offline space."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess as sp
import sys
import tempfile

def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def run(argv, **kwargs):
    return sp.check_output(argv, text=True, **kwargs)

def check(value, why):
    if not value:
        raise ValueError(why)

def profile(obj, cmd):
    prefix=cmd[0].removesuffix('gcc')
    headers=run([prefix+'readelf','-h',obj])
    check('ARM' in headers and 'Version5 EABI' in headers, 'wrong ABI')
    syms=run([prefix+'nm','-S',obj])
    keep={'mv643xx_eth_xmit','mv643xx_eth_irq','mv643xx_eth_collect_events','mv643xx_eth_netpoll',
          'mv643xx_eth_poll','txq_reclaim','rxq_refill','t0_banks','t0_poll_body','t0_get','t0_set'}
    fields={n:int(s,16) for s,n in re.findall(r'^[0-9a-f]+ ([0-9a-f]+) [tb] (\w+)$',syms,re.M) if n in keep}
    stacks={}
    for line in obj.with_suffix('.su').read_text().splitlines():
        location, amount, kind = line.split('\t')
        symbol=location.split(':')[-1]
        if symbol in keep:
            check(kind=='static','non-static frame')
            stacks[symbol]=int(amount)
    sizes=run([prefix+'size',obj]).splitlines()[-1].split()
    sections={k:int(v) for k,v in re.findall(r'^(\.\S+)\s+(\d+)',run([prefix+'size','-A',obj]),re.M)}
    return dict(sha256=digest(obj),file_B=obj.stat().st_size,
                text_B=int(sizes[0]),data_B=int(sizes[1]),bss_B=int(sizes[2]),
                sections_B=sections,symbol_B=fields,static_frame_B=stacks,
                ktime=' U ktime_get\n' in syms,controller='mv643xx_eth_netpoll' in fields)

def main(w):
    fixture=Path(os.environ['FIXTURE']).resolve()
    src=Path(os.environ['H3']).resolve()
    build=Path(os.environ['BUILD']).resolve()
    hist=Path(os.environ['HISTORIC']).resolve()
    api=hist/'docs/evidence/v1.91-rc1/tools/ethernet/c0'
    check(digest(api/'verify_arm.py')=='2c9899a38e0632fbfcadb590d614731c9b0f9abc23971560f304b762d2e752a6','unexpected replay helper')
    sys.path.insert(0,str(api))
    from verify_arm import compiler_command,track_original_locations,DRIVER,COMMAND
    files={'kernel_config':build/'.config','autoconf':build/'include/generated/autoconf.h',
           'fixture':fixture/'SHA256SUMS','h3':src,'t0_patch':fixture/'t0-h3-v4.patch'}
    pins={'kernel_config':'e6f1dd0846f208efe38330dc95c6bc0ce3b46c450e68a847b108ae424d547d06',
          'autoconf':'942cd756bdc0dc52f2da696a3e74fe5fd8184e777d344487fb0827990bb40a47',
          'fixture':'d19d2a0c55562998196c35818fc13a834b636ee3b3cd182c75a4fbfd2279c362',
          'h3':'1898d6741ad3be5a6d1d08d7750cec2e9ea6f0c15a7a70fe94de29a90bcb86dd',
          't0_patch':'f1014ccdbdb7d92784d1e83ce1725d891086dc237423adc307f36d91ec814237'}
    check(all(digest(f)==pins[k] for k,f in files.items()),'wrong inputs')
    sp.run(['sha256sum','-c','--quiet','SHA256SUMS'],cwd=fixture,check=True)
    env=dict(os.environ,TMPDIR=str(w))
    sp.run(['sh',Path(__file__).with_name('netconf.sh').resolve()],cwd=w,env=env,check=True,stdout=sp.DEVNULL)
    net=w/'netpoll'
    conf=net/'include/generated/autoconf.h'
    added=set(conf.read_text().splitlines())-set(files['autoconf'].read_text().splitlines())
    check(added=={'#define CONFIG_'+x+' 1' for x in ('NETCONSOLE','NETPOLL','NET_POLL_CONTROLLER')},'netpoll additions')
    check(set(files['autoconf'].read_text().splitlines()) <= set(conf.read_text().splitlines()),'netpoll removals')
    pins.update(netpoll_config=digest(net/'.config'),netpoll_autoconf=digest(conf))
    cases={}
    for name in ['original','off','active']:
        (w/name/DRIVER).parent.mkdir(parents=True)
    (w/'original'/DRIVER).write_bytes(src.read_bytes())
    sp.run(['patch','--batch','--fuzz=0','-s','-o',w/'active'/DRIVER,src],stdin=files['t0_patch'].open('rb'),check=True,cwd=w)
    track_original_locations(w/'original'/DRIVER,w/'active'/DRIVER,w/'off'/DRIVER)
    pins['active_source']=digest(w/'active'/DRIVER)
    check(pins['active_source']=='a894b9a0af02c577bdecca4cf29d3d36c6cd40d5f2bb5ce04a9945c308014d6a','patch result')
    for np in [False,True]:
        prefix='netpoll-' if np else ''
        for mode in ('original','off','raw-off','active'):
            case=prefix+mode
            obj=w/(case+'.o')
            source=w/('active' if mode=='raw-off' else mode)/DRIVER
            cmd=compiler_command(build,source,obj)
            flags=['-fstack-usage']+[f'-fmacro-prefix-map={w}/{key}/=' for key in ('original','off','active')]
            if np:
                flags.append('-I'+str(net/'include'))
            if mode=='active':
                flags.append('-DCONFIG_MV643XX_ETH_T0=1')
            cmd[1:1]=flags
            p=sp.run(cmd,cwd=build,env=env,text=True,stderr=sp.PIPE)
            if np and mode=='active':
                check(p.returncode and not obj.exists() and '#error "H3 lab only' in p.stderr,
                      'expected explicit NETPOLL rejection')
                continue
            if p.returncode:
                raise RuntimeError(p.stderr)
            check(not p.stderr,'unexpected compiler diagnostics')
            profile_data=profile(obj,cmd)
            check(profile_data['controller']==np,'controller symbol')
            check(profile_data['ktime']==(mode=='active')==('t0_banks' in profile_data['symbol_B']),'T0 symbols')
            if mode=='off':
                check(obj.read_bytes()==(w/(prefix+'original.o')).read_bytes(),'normalized OFF object mismatch')
            cases[case]=profile_data
    check(cases['original']['sha256']=='ec2da70490dd3e97508f5230b799f371b9983ebf0ff86177cd1e7cedab1edc49',
          'H3 original is not the archived object')
    delta={k:cases['active'][k]-cases['original'][k] for k in ('text_B','data_B','bss_B','file_B')}
    return dict(schema='eth06-arm-v1',fit_allowed=False,physical=False,level='object',
                input_sha256=pins,compiler=run([cmd[0],'--version']).splitlines()[0],
                cases=cases,delta_B=delta,active_netpoll='expected_preprocessor_rejection')

if __name__=='__main__':
    with tempfile.TemporaryDirectory(dir=Path.cwd()) as temp:
        print(json.dumps(main(Path(temp)),sort_keys=True,indent=2))
