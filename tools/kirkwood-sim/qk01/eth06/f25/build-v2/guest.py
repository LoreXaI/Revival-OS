"""Cross-check objects using a separate VersatilePB kernel's Kbuild flags."""
import json
import os
from pathlib import Path
import tempfile
import subprocess as sp
from objects import DRIVER, TCP, SOURCE, compile_one, sha, require

def table(elf):
    raw = sp.check_output(['readelf','-Ws',elf],text=True)
    return [f for f in map(str.split,raw.splitlines()) if len(f)==8 and f[4] in ('GLOBAL','WEAK')]

def probe(w,variant):
    g=Path(os.environ['GUEST_BUILD'])
    tree=(g/'source').resolve()
    cfg=sha(g/'.config')
    require(cfg=='c82dcd8fd52d650f8eb76ac4983be655223807f7e7714dc85fb6577b3c46953d','guest config')
    require(sha(tree/TCP)==SOURCE[TCP],'TCP source')
    ctrl=compile_one(w,g,tree,tree/TCP,TCP,False)
    require(ctrl['object_sha256']==sha(g/TCP.with_suffix('.o'))=='27000aa6f68f550cdf01a38426a593d3f95b807ebb66e28299416eef3c6c9854','guest TCP differed')
    donor=Path('drivers/net/ethernet/realtek/8139cp.c')
    src=Path(os.environ['H3']).with_name('T0.c')
    require(sha(src)==SOURCE[DRIVER],'driver')
    built={}
    for rel,path in [(TCP,tree/TCP),(DRIVER,src)]:
        if variant:
            path=Path(os.environ['F25_DIR'])/('T0.c' if rel==DRIVER else 'tcp_output.c')
            require(sha(path)==os.environ['F25_ETH_SHA' if rel==DRIVER else 'F25_TCP_SHA'],'variant source')
        info=compile_one(w,g,tree,path,rel,variant,donor if rel==DRIVER else None)
        built[rel.name]=info
    sym=[r for rel in (DRIVER,TCP) for r in table(w/rel.with_suffix('.o'))]
    undef={r[7] for r in sym if r[6]=='UND' and r[4]=='GLOBAL'}
    own={r[7] for r in sym if r[6]!='UND'}
    kernel={r[7] for r in table(g/'vmlinux') if r[6]!='UND'}
    return dict(schema='guest-f25-objects-v1',f25=variant,guest_config_sha256=cfg,objects=built,
                stock_tcp=ctrl, imports=len(undef-own),missing=sorted(undef-own-kernel),
                guest_kernel_sha256=sha(g/'vmlinux'),guest_relinked=False,physical=False,
                driver_selected_in_guest_config=False,booted=False,fit_allowed=False)
if __name__ == '__main__':
    with tempfile.TemporaryDirectory(dir=Path.cwd()) as temp:
        print(json.dumps(probe(Path(temp),bool(os.environ.get('F25_DIR'))),indent=2,sort_keys=True))
