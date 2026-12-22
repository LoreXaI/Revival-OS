# SPDX-License-Identifier: GPL-3.0-or-later
"""Use the published web census fixture. Never launch NAS services on the host."""
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import shutil
import subprocess as sp
import sys

E=os.environ
HERE=Path(__file__).resolve().parent
sys.path.insert(0,E['WEB_LAB'])
import bench

WATCH=HERE.parents[1]/'buildroot/package/revival-lan-observer/web-watch.c'
CHANGES = 'stop trial swap rename lost listener addr carrier flood'.split()
ORDER = ['base','mixed','full','events','events','full','mixed','base','long','elong']
ORDER += ['live-poll','live-event']
ORDER += [mode+'-'+change for change in CHANGES for mode in ('poll','event')]


def prepare(out):
    bench.build(out)
    root=out/'root'
    lib=Path(E['LIB_ROOT'])
    for item in ('lib/libatomic.so.1','usr/lib/libcrypto.so.3'):
        shutil.copy(lib/item,root/item)
    flags=[E['ARMCC'],'-std=c11','-O2','-Wall','-Wextra','-Werror','-s']
    sp.run(flags+['-static', HERE/'meter.c','-o',root/'meter'],check=True)
    for name in ('watch','events'):
      for count in ('8','64',''):
        sp.run(flags+(['-DWEB_WATCH_EVENTS'] if name=='events' else [])+['-I'+inc for inc in E['SSL_INCLUDES'].split(':')]+
               (['-DWEB_WATCH_ROUNDS='+count] if count else [])+
               [WATCH,root/'usr/lib/libcrypto.so.3','-o',root/(name+count)],check=True)
    init=(root/'init').read_text()
    common=init[init.index('set_policy()'):init.index('set_policy base')]+init[init.index('snapshot()'):init.index('echo QK_WEB_READY')]
    (root/'common').write_text(common.replace('</proc/1/stat','</proc/$$/stat'))
    (root/'init').write_text(init[:init.index('child=$$')]+
        'for v in '+' '.join(ORDER)+'; do echo "START $v"; /meter "$v"; done\necho WEB_DONE\n/bin/busybox reboot -f\n')
    (root/'body').write_text((HERE/'suite.sh').read_text().replace('@ADDR@',str(ipaddress.IPv4Address(0x0a000002))))
    (out/'trial.ext4').unlink()
    sp.run(['mkfs.ext4','-q','-d',root,out/'trial.ext4','48M'],check=True)
    return {str(p.relative_to(root)):bench.sha(p) for p in sorted(root.rglob('*')) if p.is_file() and not p.is_symlink()}


def boot(out):
    with (out/'console').open('xb') as f:
        sp.run([E['QSYS'],'-M','versatilepb','-cpu','arm926','-m','256','-smp','1','-nic','none',
                '-netdev','hubport,id=internal,hubid=0','-device','rtl8139,netdev=internal,romfile=',
                '-display','none','-monitor','none','-serial','stdio','-snapshot','-no-reboot',
                '-icount','shift=3,sleep=off','-rtc','clock=vm,base=2026-01-01T00:00:00',
                '-kernel',E['ZI'],'-dtb',E['DTB'],'-drive',f'if=scsi,file={out}/trial.ext4,format=raw',
                '-append','console=ttyAMA0 root=/dev/sda rootwait rw init=/init panic=-1 qk_web=1'],
               stdout=f,stderr=sp.STDOUT,check=True,timeout=240)
    text=(out/'console').read_text()
    return text


def run(out):
    out.mkdir(mode=0o700)
    files=prepare(out)
    text=boot(out)
    cycles=[s.split()[1:] for s in text.splitlines() if s.startswith('CYCLE ')]
    costs=[s.split()[1:] for s in text.splitlines() if s.startswith('COST ')]
    if not ('WEB_DONE' in text and 'Kernel panic' not in text and
            [r[0] for r in costs]==[r[0] for r in cycles]==ORDER):
        raise ValueError('incomplete run')
    results=[]
    metrics = iter([list(map(int,x.split()[1:])) for x in text.splitlines() if x.startswith("METRIC ")])
    reactions = {name:int(round((float(end)-float(start))*1000)) for name,start,end in
                 (line.split()[1:] for line in text.splitlines() if line.startswith("REACT "))}
    if set(reactions)!=set(ORDER[12:]): raise ValueError('reaction census')
    for (name,tasks,ticks),(_,u,s,m,v,i) in zip(cycles,costs):
        n={'base':8,'mixed':8,'full':8,'long':64,'events':8,'elong':64}.get(name)
        if n and int(tasks)!={'base':288,'mixed':192,'full':1,'long':1,'events':1,'elong':1}[name]:
            raise ValueError('unexpected global process delta')
        results.append(dict(name=name,cycles=n,processes=int(tasks),inner_ticks=int(ticks),
            wrapper_user_us=int(u),wrapper_system_us=int(s),maxrss_KiB=int(m),voluntary=int(v),preemptions=int(i),
            reaction_ms=reactions.get(name)))
        if name in ('events','elong'):
            t,e,l = next(metrics)
            if (t,l)!=(n,0): raise ValueError('event mode fell back')
            results[-1].update(timer=t,notifications=e,losses=l)
    if list(metrics): raise ValueError('unexpected measurements')
    live = [s.split()[1:] for s in text.splitlines() if s.startswith('LIVE ')]
    if [r[0] for r in live]!=['live-poll','live-event']: raise ValueError('live cases')
    steady = [dict(mode=name,seconds=round(float(b)-float(a),3),tasks=int(count),cpu_ticks=int(cpu),
                   rss_kib=int(rss), voluntary=int(vol),involuntary=int(preempt),fds=int(fds))
              for name,a,b,count,cpu,rss,vol,preempt,fds in live]
    if any(v['tasks']!=0 or v['voluntary']<30 for v in steady): raise ValueError('unexpected activity')
    return dict(steady=steady,order=ORDER,results=results,files=files,console=bench.sha(out/'console'),
                source=bench.sha(WATCH),qemu=bench.sha(E['QSYS']),fit_allowed=False)


if __name__=='__main__':
    print(json.dumps(run(Path(sys.argv[1]).resolve()),sort_keys=True,indent=2))
