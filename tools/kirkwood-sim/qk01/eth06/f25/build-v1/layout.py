"""Measure ARM structure layout from symbol sizes in a separate probe object."""
import json
from pathlib import Path
import tempfile
import os
import subprocess as sp
from objects import DRIVER, SOURCE, compile_one, sha, require

def layout(root):
    source = Path(os.environ['H3']).with_name('T0.c')
    require(sha(source) == SOURCE[DRIVER], 'source')
    extra = {}
    for typ, fields in {'t0_sample':'id entry request result write tail pair reads budget tx rx refill failed links accepted reason cause irq0 irq1 locks residual returned', 't0_cause':'main_ns ext_ns raw masked ext', 't0_bank':'target skip used seen lost total slots', 't0_totals':''}.items():
        extra[typ+'_size'] = 'sizeof(struct '+typ+')'
        for field in fields.split():
            extra[typ+'_'+field] = 'offsetof(struct '+typ+', '+field+')'
    probe = root/'layout.c'
    probe.write_text(source.read_text()+'\n'+''.join(
        'static const unsigned char probe_'+name+'[('+expr+') + 1] __used = {};\n'
        for name, expr in extra.items()))
    compile_one(root,Path(os.environ['BUILD']),Path(os.environ['TREE']),probe,DRIVER,False)
    symbols = sp.check_output(['readelf','-Ws',root/DRIVER.with_suffix('.o')],text=True)
    offsets = {r[7][6:]:int(r[2])-1 for r in map(str.split,symbols.splitlines()) if len(r)==8 and r[7].startswith('probe_')}
    require(set(offsets)==set(extra), 'offsets')
    require(offsets['t0_bank_size']*2==95536, 'size')
    return dict(source_sha256=sha(source), bytes=offsets, layout_probe_only=True)

if __name__ == '__main__':
    with tempfile.TemporaryDirectory(dir=Path.cwd()) as temp:
        print(json.dumps(layout(Path(temp)),sort_keys=True,indent=2))
