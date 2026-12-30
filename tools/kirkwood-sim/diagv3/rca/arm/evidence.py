"""Private offline extraction. Read only the hashed grr build, historical launch recipe and configs."""
import hashlib
import json
from pathlib import Path
import re
import shlex
import subprocess as sp
import sys

import os
HERE = Path(os.environ["D3"])/"rca-asm"
LAB = HERE.parents[2]
SYM = Path('drivers/scsi/sym53c8xx_2')
REF = '11f62d77d875f4bd9d5f309120771cd2bef9480f'
WINDOWS = (
    (0xc0344668, 0xc03446a0),   # sym_prepare_nego
    (0xc0346790, 0xc0346804),   # DSPS, SDID and SIR dispatch
    (0xc0346b04, 0xc0346b38),   # status
    (0xc0347108, 0xc03471b0),   # autosense path
)
CONFIG = ('ARCH_VERSATILE','MACH_KIRKWOOD','VMSPLIT_3G','PAGE_OFFSET',
          'SCSI_SYM53C8XX_2','SCSI_SYM53C8XX_DMA_ADDRESSING_MODE','MD_RAID1','SATA_MV')
FILES = {
    SYM/'sym_hipd.c': (1354,1408,1409,1414,2895,3030,3066,3067,3071,3110,3126,4371,4482,4485,5773),
    SYM/'sym_hipd.h': (242,356,363,364,379,433,610,855,1198),
    SYM/'sym_glue.c': (813,895,1313),
    SYM/'sym_malloc.c': (344,362),
    SYM/'sym_defs.h': (110,212,769,775),
    Path('drivers/scsi/scsi_scan.c'): (494,495,500),
    Path('drivers/scsi/scsi_transport_spi.c'): (1582,),
    Path('include/scsi/scsi_transport_spi.h'): (38,39,82),
}

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def extract(root):
    obj = root/'grr/obj'
    src = root/'guest/src'
    vmlinux = obj/'vmlinux'
    cmd = obj/SYM/'.sym_hipd.o.cmd'
    cross = shlex.split(cmd.read_text().splitlines()[0].split(' := ',1)[1])[0].removesuffix('gcc')
    paths = {'vmlinux':vmlinux,'zImage':obj/'arch/arm/boot/zImage','driver':obj/SYM/'sym_hipd.o',
             'guest_base_driver':root/'guest/obj'/SYM/'sym_hipd.o','grr.log':root/'grr.log',
             'objdump':Path(cross+'objdump'),'nm':Path(cross+'nm')}
    hashes = {k:sha(p) for k,p in paths.items()}
    for key in ('vmlinux','zImage'):
        if hashes[key] not in paths['grr.log'].read_text():
            raise ValueError('grr.log mismatch')
    configs = {}
    for key,path in [('grr',obj),('target',root/'target/obj'),('napi96',LAB/'eth-06/a/napi96/a/obj')]:
        conf = path/'.config'
        lines = conf.read_text().splitlines()
        configs[key] = dict(sha256=sha(conf),settings=[s for s in lines if any(
            s.startswith('CONFIG_'+k+'=') or s == '# CONFIG_'+k+' is not set' for k in CONFIG)])
    driver_sources = {}
    for fn,refs in FILES.items():
        lines=(src/fn).read_text().splitlines()
        driver_sources[str(fn)]=dict(sha256=sha(src/fn),lines={i:lines[i-1].strip() for i in refs})
    symbols = [s for s in sp.check_output([cross+'nm','-S',vmlinux],text=True).splitlines()
               if re.search(r' (sym_prepare_nego\.constprop\.0|sym_interrupt)$',s)]
    code=[]
    for a,b in WINDOWS:
        body = sp.check_output([cross+'objdump','-d',f'--start-address={a}',f'--stop-address={b}',vmlinux],text=True)
        code.extend(s for s in body.splitlines() if re.match(r'^c[0-9a-f]{7}:',s))
    fixture = sp.check_output(['git','-C',LAB.parent.parent,'show',REF+':tools/raid1-opt-01/guest/run.py'])
    return dict(sha256=hashes,configs=configs,source=driver_sources,symbols=symbols,arm=code,
                fixture=dict(commit=REF,sha256=hashlib.sha256(fixture).hexdigest(),
                             lines=fixture.decode().splitlines()[90:106]))

if __name__ == '__main__':
    print(json.dumps(extract(Path(sys.argv[1])),indent=2,sort_keys=True))
