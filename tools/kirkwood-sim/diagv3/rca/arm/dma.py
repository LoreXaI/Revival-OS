"""Conditional DMA geometry. No attempt to infer absent physical mappings."""
import hashlib
import json
from pathlib import Path
import sys
from reduce import HERE, G2, expect, replay, read

ARM = 'arch/arm/mm/dma-mapping.c'
SYM = 'drivers/scsi/sym53c8xx_2/'
LINES = {
    ARM: [144,147,185,188,195,219,224,225,344,572,577,578,579,580,582,589],
    SYM+'sym_hipd.c': [1592,1599,1606,4878,4890,5773],
    SYM+'sym_hipd.h': [1198,1199],
    SYM+'sym_malloc.c': [58,59,65,66,79,80,350,362],
}

def extract(root):
    data = {}
    for fn,refs in LINES.items():
        raw=(root/'guest/src'/fn).read_bytes()
        lines=raw.decode().splitlines()
        data[fn]=dict(sha256=hashlib.sha256(raw).hexdigest(),
                      lines={i:lines[i-1].strip() for i in refs})
    raw=(root/'grr/obj/.config').read_bytes()
    data['.config']=dict(sha256=hashlib.sha256(raw).hexdigest(),
                         lines=[s for s in raw.decode().splitlines() if s.startswith(
                            ('CONFIG_CMDLINE=', '# CONFIG_CMA is not set', 'CONFIG_PAGE_SIZE_4KB='))])
    return data

def reduce():
    result = replay()
    ev = json.loads(read(HERE,'evidence.json'))
    layout = json.loads(read(HERE,'layout.json'))['layout_bytes']
    sources = json.loads((HERE/'dma-source.json').read_text())
    for name in LINES:
        if name != ARM:
            expect(sources[name]['sha256']==ev['source'][name]['sha256'],name)
    expect(sources['.config']['sha256']==ev['configs']['grr']['sha256'],'config')
    expect('CONFIG_CMDLINE=""' in sources['.config']['lines'] and
           '# CONFIG_CMA is not set' in sources['.config']['lines'] and
           'coherent_pool' not in ''.join(ev['fixture']['lines']),'pool override')
    expect('SZ_256K' in sources[ARM]['lines']['185'],'pool size')
    controls=[]
    for row in json.loads((G2.parents[1]/'retry.json').read_text()):
        mode=row['mode']
        run={'fault0':'g8','fault1':'g5','transition':'g6'}[mode]
        directory=G2.parent/run/mode
        log=(directory/'console').read_bytes()
        start=(directory/'start.json').read_bytes()
        expect(hashlib.sha256(log).hexdigest()==row['pins']['console'] and
               hashlib.sha256(start).hexdigest()==row['pins']['start.json'] and
               json.loads(start)['boot']['kernel']==ev['sha256']['zImage'],'control')
        bad=b'bad DSA (8c50ff)' in log
        expect(b'RR-RETURN' in log and b'Oops:' not in log and bad == row['bad_dsa'],'end')
        controls.append(dict(run=run,mode=mode,bad_8c50ff=bad,rr_return=True,pins=row['pins']))
    dsa=int(result['md']['earlier_dsa'],16)
    r0=int(result['addresses']['loaded_starget'],16)
    align=1<<(layout['size.sym_ccb']-1).bit_length()
    return dict(controls=controls,ccb_allocation_bytes=align,earlier_dsa_mod_ccb=dsa%align,
                r0_mod_ccb=r0%align,default_arm_pool_bytes=256*1024,
                distance_bytes=abs(dsa-r0),same_default_contiguous_pool_possible=abs(dsa-r0)<256*1024,
                earlier_dsa_known_valid=False,dma_base=None,dma_of_starget=None)

if __name__ == '__main__':
    data=extract(Path(sys.argv[1])) if len(sys.argv)>1 else reduce()
    print(json.dumps(data,sort_keys=True,indent=2))
