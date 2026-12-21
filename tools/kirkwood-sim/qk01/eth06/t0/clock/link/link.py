"""ETH-06 F2.1 offline vmlinux equivalence experiment with existing trusted inputs."""
import hashlib, json, os, shlex, shutil, subprocess as sp, tempfile
from pathlib import Path

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def check(test,msg):
    if not test: raise ValueError(msg)

build,tree,h3,fixture,historic,source=[Path(os.environ[k]).resolve() for k in ('BUILD','TREE','H3DIR','FIXTURE','HISTORIC','H3')]
ref={'vmlinux':'ec2f5d6983d8de5e98781f36a6aaf41779b12edddd6b4fb4e45cbab861d3e8f4',
     'System.map':'9d247ebcce43ba848fceca1590e342a5c7457aa019a757ee4c2d3601bb223136',
     'notes':'9ce679ae4df0c0a17b2d8946589cc843e12a625c8c52ed77a16dbae2bb9fd7b7',
     '.config':'e6f1dd0846f208efe38330dc95c6bc0ce3b46c450e68a847b108ae424d547d06',
     'mv643xx_eth.o':'ec2da70490dd3e97508f5230b799f371b9983ebf0ff86177cd1e7cedab1edc49'}
check(all(sha(h3/key)==v for key,v in ref.items()),'H3 references')
check(sha(build/'.config')==ref['.config'],'config')
driver='drivers/net/ethernet/marvell/mv643xx_eth.o'
saved=(build/'.vmlinux.cmd').read_text().splitlines()[0]
script,ld,flags,vflags=shlex.split(saved.split(' := ')[1].split(';')[0])
check(script==str(tree/'scripts/link-vmlinux.sh') and ld.endswith('-ld'),'linker')
prefix=ld[:-2]
members=sp.check_output([prefix+'ar','t','vmlinux.a'],cwd=build,text=True).splitlines()
check(len(members)==941 and members.count(driver)==1,'members')
inputs=members+['vmlinux.a','include/config/auto.conf','init/version-timestamp.o','.vmlinux.export.o',
                'scripts/kallsyms','scripts/sorttable','arch/arm/kernel/vmlinux.lds']
check(all(not Path(s).is_absolute() and '..' not in Path(s).parts for s in inputs),'paths')
check(sum((build/s).stat().st_size for s in inputs)<110*1024**2,'space')
srcroot=historic/'docs/evidence/v1.91-rc1/tools/ethernet/c0'
check(sha(srcroot/'verify_arm.py')=='2c9899a38e0632fbfcadb590d614731c9b0f9abc23971560f304b762d2e752a6','verifier')
import sys
sys.path.insert(0,str(srcroot))
from verify_arm import compiler_command, DRIVER

def run(w):
    for name in set(inputs):
        (w/name).parent.mkdir(exist_ok=True,parents=True)
        shutil.copy(build/name,w/name)
    pins={key:sha(w/key) for key in sorted(set(inputs)-{driver})}
    common=hashlib.sha256(json.dumps(pins,sort_keys=True).encode()).hexdigest()
    includes=[tree/'arch/arm/include',build/'arch/arm/include/generated',tree/'include',build/'include',
              tree/'arch/arm/include/uapi',build/'arch/arm/include/generated/uapi',tree/'include/uapi',build/'include/generated/uapi']
    env=dict(PATH=os.environ['PATH'],LC_ALL='C',TMPDIR=str(w),CONFIG_SHELL='/bin/sh',
        srctree=str(tree),objtree='.',SRCARCH='arm',KBUILD_LDS='arch/arm/kernel/vmlinux.lds',
        NM=prefix+'nm',CC=prefix+'gcc',MAKE='true',LINUXINCLUDE=' '.join('-I'+str(p) for p in includes),
        KBUILD_CPPFLAGS='-D__KERNEL__ -D__ASSEMBLY__',KBUILD_AFLAGS='-march=armv5te -marm -msoft-float')
    out=dict(schema='eth06-link-v1',common_inputs=common,physical=False,fit_allowed=False,members=len(members))
    for mode in ('H3','T0'):
        check(sha(source)=='1898d6741ad3be5a6d1d08d7750cec2e9ea6f0c15a7a70fe94de29a90bcb86dd','H3.c')
        src=w/'copy'/DRIVER
        src.parent.mkdir(exist_ok=True,parents=True)
        if mode=='H3':
            shutil.copyfile(source,src)
        else:
            patch=fixture/'t0-h3-v4.patch'
            check(sha(patch)=='f1014ccdbdb7d92784d1e83ce1725d891086dc237423adc307f36d91ec814237','v4')
            sp.run(['patch','--batch','--fuzz=0','-s',src],cwd=w,stdin=patch.open('rb'),check=True)
            check(sha(src)=='a894b9a0af02c577bdecca4cf29d3d36c6cd40d5f2bb5ce04a9945c308014d6a','patched')
        cmd=compiler_command(build,src,w/driver)
        cmd[1:1]=[f'-fmacro-prefix-map={w}/copy/=','-fstack-usage']+(['-DCONFIG_MV643XX_ETH_T0=1'] if mode=='T0' else [])
        sp.run(cmd,cwd=build,env=env,check=True)
        check(sha(w/driver)==(ref['mv643xx_eth.o'] if mode=='H3' else 'bb64d0aabb9dc147519f5272438950c386a6c66f6dc1f1441e392a1209e89399'),'driver')
        sp.run(['sh',script,ld,flags,vflags],cwd=w,env=env,check=True,stdout=sys.stderr)
        sp.run([prefix+'objcopy','--dump-section','.notes=notes','vmlinux','copy.elf'],cwd=w,check=True)
        info={key:sha(w/key) for key in ('vmlinux','System.map','notes')}
        info.update(file_B=(w/'vmlinux').stat().st_size,driver=sha(w/driver))
        info.update(zip(('text_B','data_B','bss_B'),map(int,sp.check_output([prefix+'size',w/'vmlinux'],text=True).splitlines()[-1].split()[:3])))
        out[mode]=info
        print(mode,info,file=sys.stderr)
        if mode=='H3':
            for key in ('vmlinux','System.map','notes'):
                check((w/key).read_bytes()==(h3/key).read_bytes(),key+' differs')
        check((' t0_banks\n' in (w/'System.map').read_text())==(mode=='T0'),'T0 symbols')
        check(all(sha(w/p)==d for p,d in pins.items()),'common inputs changed')
    return out

with tempfile.TemporaryDirectory(dir=Path.cwd()) as temp:
    print(json.dumps(run(Path(temp)),indent=2))
