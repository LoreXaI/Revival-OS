#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""QK-01 isolated input. Read from a named regular file, change only a new copy."""
import json,sys,shutil,hashlib,subprocess as sp
from pathlib import Path
src,idle,tools,kernel,folder=map(lambda p:Path(p).resolve(),sys.argv[1:6])
def sha(b): return hashlib.sha256(b).hexdigest()
def get(path):
    return sp.check_output(['debugfs','-R','cat '+path, image],stderr=sp.DEVNULL)
def sub(s,old,new):
    assert s.count(old)==1
    return s.replace(old,new)
if not __debug__ or not src.is_file(): raise ValueError('input')
folder.mkdir(mode=0o700)
image=folder/'base.ext4'
shutil.copyfile(src,image)
pin=sha(image.read_bytes())
assert pin=='f84e7320300dc3f706383d9da3c0f14327514caa1ff747437447821bc6e63794'
init=(idle/'init.sh').read_text().split('cat >/run/smb.conf')[0]+Path('cases.sh').read_text()
init=init.replace("ip link set lo up","true")
extras="".join(l for l in (idle/"extras.sh").read_text().splitlines(keepends=True) if not l.startswith(("ip ", "hostname ")) and ">/run/interface" not in l)
smart=(tools/'smart-fixture.sh').read_text()
smart=sub(smart,'if [ "$#" = 1 ]; then',Path('power.sh').read_text()+'if [ "$#" = 1 ]; then')
state='/usr/sbin/revival-state'
topo='/usr/lib/revival/storage-topology.sh'
health='/usr/sbin/revival-storage-health'
ev='/usr/libexec/revival/storage-protection'
fan='/usr/libexec/revival/thermal/fan-sensors.sh'
pins={k:sha(get(k)) for k in (health,fan,ev,topo,state)}
assert pins[ev]=='376b6dbf1a8ba46b817ad30000f367e89e655bf34fceda67cdfc3a998af4a39c'
payload={'/qk-init':init.encode(),'/qk-extras':extras.encode(),
         '/qk.ko':(kernel.parent/'module/meter.ko').read_bytes(),
         '/usr/sbin/smartctl':smart.encode(),
         state:get(state).decode().replace('/proc/self/mountinfo','/run/state.mount').encode(),
         topo:get(topo).replace(b'$proc/self/mountinfo',b'/run/md.mount')}
if len(sys.argv)>6:payload[health]=Path(sys.argv[6]).read_bytes()
cmds=[]
for i,(k,data) in enumerate(payload.items()):
    f=f'file{i}'
    (folder/f).write_bytes(data)
    if get(k):cmds.append('rm '+k)
    cmds+=[f'write {f} {k}',f'set_inode_field {k} mode 0100755']
sp.run(['debugfs','-w','-f','-',image],input='\n'.join(cmds)+'\n',text=True,cwd=folder,check=True)
sp.run(['e2fsck','-fn',image],check=True)
assert all(get(k)==data for k,data in payload.items())
assert all(sha(get(k))==v for k,v in pins.items() if k not in payload)
pins.update(p1=pin,kernel=sha((kernel/'arch/arm/boot/zImage').read_bytes()),changes={k:sha(v) for k,v in payload.items()})
(folder/'pins.json').write_text(json.dumps(pins,indent=2,sort_keys=True)+'\n')
