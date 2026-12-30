"""Generate disposable loopback ARM926 variants from OPT-02-PHY."""
import hashlib
from pathlib import Path
import sys
import shutil
here = Path(__file__).resolve().parent
sim = here.parents[1]
folder = Path(sys.argv[1]).resolve()
case = sys.argv[2]
assert case in ('native','trace','region','control','local')
folder.mkdir(mode=0o700)
base = (sim/'opt02phy/ram/guest.py').read_text()
assert hashlib.sha256(base.encode()).hexdigest()=='2f8cdd1fe10ccb1b145d27b8c857cf213ed9b64dbc9cc3b88f1712e50099a39b'
prefix = (sim/'opt02/ra.sh').read_text().split("case '@ORDER@'")[0]
footer = (sim/'opt02/ra.sh').read_text().split('echo "$initial" > "$ra"')[1]
script = prefix+(here/'windows.sh').read_text().replace('@CASE@',case)+'\necho "$initial" > "$ra"'+footer
if case in ('native','trace'):
    script=''.join(line for line in script.splitlines(True) if 'region_decisions' not in line)
if case=='local':
    script=(here/'local.sh').read_text()
    shutil.copyfile(here/'local.c',folder/'local.c')
(folder/'ra.sh').write_text(script)
probe = (sim/'opt02/probe.c').read_text()
(folder/'probe.c').write_text(probe)
marker='    manifest={'
insert='''    source=g.read_text()
    before='    mdadm --create'
    assert source.count(before)==1
    source=source.replace(before, """    for disk in sdb sdc; do
        echo 1 > /sys/block/$disk/queue/rotational
        echo PRE $disk $(cat /sys/block/$disk/queue/read_ahead_kb) $(cat /sys/block/$disk/queue/rotational)
    done
"""+before)
    if (HERE/'local.c').exists():
        subprocess.run([p['cc'],'-O2','-static','-Wall','-Wextra','-Werror',HERE/'local.c','-o',kit/'local'],check=True)
        cmd='chmod 644 "$data/big"'
        assert source.count(cmd)==1
        source=source.replace(cmd,cmd+'; ./local seed 1024 264')
    g.write_text(source)
    if (HERE/'module').is_dir():
        raw=(HERE/'module/raid1.ko').read_bytes()
        assert raw.count(b'6.12.119-opt01')==1
        (kit/'raid1.ko').write_bytes(raw)
        (kit/'bad.ko').write_bytes(raw.replace(b"6.12.119-opt01",b"6.12.119-wrong"))
        (kit/'expected').write_text(b.sha(kit/'raid1.ko')+'  raid1.ko\\n')
        (kit/'note').write_bytes((HERE/'module/note').read_bytes())
'''
if case!='local':
    insert=insert[:insert.index("    if (HERE/'local.c')")] + insert[insert.index("    g.write_text(source)"):]
assert base.count(marker)==1
(folder/'guest.py').write_text(base.replace(marker,insert+marker))
if case!='native':
    source=Path(sys.argv[3])
    shutil.copytree(source,folder/'module')
    (folder/'d16').mkdir()
    shutil.copyfile(source/'zImage',folder/'d16/native')
