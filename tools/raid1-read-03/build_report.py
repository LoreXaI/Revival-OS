"""Public subset. No firmware, host paths or persistent identifiers."""
import json
from hashlib import sha256
from pathlib import Path
import sys

def report(pair, keeper, series):
    d=json.loads((pair/'kit/diag.json').read_bytes())
    b={k:d[k] for k in ('artifacts','baseline','before_rootfs_free_B','compared_modules',
        'config','device_authorized','disarmed','dtb','endpoint','forward','image_B','label',
        'modules_digest','p1','p1_manifest','prefix_free_B','profile','resident_B','return_notes',
        'return_p1','rollback','rootfs','rootfs_identical','signed_for_device','symvers','uImage','usb_write')}
    b['controller']=sha256((keeper/'hold').read_bytes()).hexdigest()
    b['series']={p.name:sha256(p.read_bytes()).hexdigest() for p in sorted(series.iterdir())
                 if p.suffix in ('.patch','.o')}
    return b

if __name__=='__main__':
    print(json.dumps(report(*map(Path,sys.argv[1:])),indent=2,sort_keys=True))
