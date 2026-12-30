"""One private offline layer, with all original image checks retained."""
import hashlib, json, os, sys, tempfile
from pathlib import Path
from subprocess import run
from shutil import copyfile
os.umask(0o077)
def pin(f,h):
    if hashlib.sha256(f.read_bytes()).hexdigest()!=h: raise ValueError(f.name)
def change(s,x,y):
    if s.count(x)!=1: raise ValueError(x)
    return s.replace(x,y)
source,tools,kit,base,out=map(lambda x:Path(x).resolve(),sys.argv[1:])
lua=source/'buildroot/thermal-autonomy/lcd/a125-monitor.lua'
name='/usr/libexec/revival/chassis/a125-monitor.lua'
pin(lua,'59241cc19b19e2993da7dfe26bb9260525909c0dd97004911fc0d3f15cd034e3')
pin(tools/'compose.py','d9f96717b62cb9a97c4ddb87e50529b37e6096bbd0a3de6a96fbfb2d175eb4c6')
pin(tools/'g13.py','6a5e372f51bcc4e4e4cbf3967a86881019f6c333c946a3c2fe454be53c9c1acc')
img='162452671d958dcd62f2b15339bd646cca65e8cfecdc972cdab7282e5abb8ac3'
meta='9522a18ddbcdd9c7db129a3b0de953f3abd8f9fa66e861a0940ee74e35d7efa4'
pin(base/'p1.json',meta)
pin(base/'candidate.ext4',img)
s=(tools/'compose.py').read_text()
s=change(s,'def compose(',f'EXPECTED_BBL=FILES\nFILES=[{name!r}]\nINPUT={img!r}\nMANIFEST={meta!r}\ndef compose(')
s=change(s,'len(old["changed_files"])==4','old["changed_files"]==EXPECTED_BBL')
s=change(s,'variant="RAID1-BBL-01"','variant="RAID1-BBL-01-LCD-preview"')
with tempfile.TemporaryDirectory() as temp:
    root=Path(temp)
    (root/'compose.py').write_text(s)
    copyfile(tools/'g13.py',root/'g13.py')
    for d in ['ref','new']:
        (root/d/name[1:]).parent.mkdir(parents=True)
    ref=root/'ref'/name[1:]
    run(['debugfs','-R',f'dump {name} {ref}',base/'candidate.ext4'],check=True)
    pin(ref,'ea344440d3d8c7dcb5e02343a0783447cfbd1a1aa8a3f3ace2b323f014db7895')
    copyfile(lua,root/'new'/name[1:])
    run([sys.executable,'-EBs',root/'compose.py',base,kit,root/'ref',root/'new',out],check=True)
    m=json.loads((out/'p1.json').read_text())
    if m['changed_files']!=[name] or m['entries']!=1625 or m['signed_for_device']!=False: raise ValueError('inventory')
