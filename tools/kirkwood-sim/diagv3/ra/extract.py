"""Public aggregate only. No raw console, filenames, guest identifiers or endpoints."""
import json
from hashlib import sha256
from pathlib import Path
import re
import sys


def reduce(base):
    log = base.with_suffix('.log').read_bytes()
    text = (base/'console').read_bytes()
    if b'PASS-RA\r' not in text or b'System halted instead' not in text:
        raise ValueError('incomplete')
    lines = text.decode(errors='replace').splitlines()
    report = [x for x in lines if re.fullmatch(r'RA mode=\d+ hits=\d+ grant=\d+ first=\d+ breaks=\d+ conflicts=\d+ other=\d+|RESIDENT after_MiB=\d+ pages=\d+|OK (guard|grow|gap|cap|nfs)|PASS-RA',x)]
    pins = dict(re.findall(rb'^(launcher|rootfs.ext4|versatile-pb.dtb|qemu-system-arm|arm-linux-gcc|zImage|fixture) ([0-9a-f]{64})$',log,re.M))
    if len(pins)!=7:
        raise ValueError('pins')
    nfs = {}
    if 'OK nfs' in report:
        mount, = [x for x in lines if ' /tmp/nfs-read nfs ro,' in x]
        rpc, = [x for x in lines if x.strip().startswith('READ:')]
        if 'vers=3,rsize=262144,' not in mount or 'proto=tcp,' not in mount:
            raise ValueError('NFSv3 N256')
        nfs = dict(nfs_version=3,rsize=262144,transport='tcp',payload_MiB=40,
                   mountstats_read=list(map(int,rpc.split()[1:])),
                   filecache={k:[int(x.split(':')[1]) for x in lines if x.startswith(k+':')]
                              for k in ('cache hits','acquisitions','allocations','releases')})
    return dict(**nfs,pins={k.decode():v.decode() for k,v in pins.items()},log=sha256(log).hexdigest(),
                console=sha256(text).hexdigest(),lines=report,source='ARM926 QEMU',fit_allowed=False)


if __name__=='__main__':
    print(json.dumps(reduce(Path(sys.argv[1])),indent=2,sort_keys=True))
