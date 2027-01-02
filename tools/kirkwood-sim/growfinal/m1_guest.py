# SPDX-License-Identifier: GPL-3.0-or-later
"""Only the open questions from GROW-FINAL-02. No physical devices."""
import json
from pathlib import Path
import re
import sys
from unittest.mock import patch

from . import md, native_md, previews, suite
from .native_results import digest, require, stat, event, MOD, P1
from .variants import sub

MODES = ('E256','M1')
# KiB for single prefixes. 1/2 = intermediate-length visits to disjoint
# regions, new fd / same fd with seeks. 3 = repeatedly reopen the warm prefix.
CUTS = (1152,1156,1280,1536,1664,1668,1792,1,2,3)


def run(root,build,dest):
    ladder = sub(previews.PREVIEWS,
                 'kib>2 ? 1 : 16, bytes=kib>2 ? kib*1024 : 256*1024',
                 'kib>3 ? 1 : 8, bytes=kib>3 ? kib*1024 : 1536*1024')
    ladder = sub(ladder,'kib==1 ? j*2*M : kib==2 ? (j*7%16)*2*M',
                 'kib==1 ? j*4*M : kib==2 ? (j*7%8)*4*M')
    ladder = sub(ladder,'if (kib==1)', 'if (kib==1 || kib==3)')
    src = sub(suite.probe(),'int main(int argc,char **argv)',ladder+'\nint main(int argc,char **argv)')
    src = sub(src,'if (!strcmp(argv[1],"edge"))','if (!strcmp(argv[1],"brief")) rc=preview(atoi(argv[2]));\n\telse if (!strcmp(argv[1],"edge"))')
    doses = suite.DOSES.split('for kind in local')[0] + ''.join(f'dose brief {i}\n' for i in CUTS)
    with patch.object(suite,'probe',lambda:src), patch.object(suite,'DOSES',doses), patch.object(suite,'NET',''):
        suite.run(root,build,dest)


def reduce(folder,source):
    t = folder/'trial'
    meta = json.loads((t/'start.json').read_text())
    require(meta['boot']['kernel'] == source['boot']['kernel'] and meta['kit']['raid1.ko'] == MOD
            and meta['boot']['root_md'] == P1,'pins')
    require(json.loads((t/'end.json').read_text()) == {k:digest(t/k) for k in ('console','start.json')},'closure')
    s = (t/'console').read_bytes().decode().replace('\r','')
    for key in ('RA-RESTORED','PASS-READ03','VERIFIED LDMIA-U services raid1 2 1.0',
                'FINISH rc=0','System halted instead'):
        require(key in s,key)
    require(not re.search('BUG:|WARNING: CPU:|Kernel panic|Oops:|Call [Tt]race:|FAILED',s),'guest')
    blocks = re.findall(r'^GF brief (\d+)\n(.*?)^DONE brief \1$',s,re.M|re.S)
    require(tuple(int(k) for k,_ in blocks)==CUTS,'order')
    rows = {}
    for k,b in blocks:
        n = int(k)
        kib = n if n>3 else 8*1536
        require(re.findall('^DATA-OK (.*)$',b,re.M)==[str(kib*1024)],k)
        c = stat(b)
        events = [event(x) for x in re.findall('^EV (.*)$',b,re.M)]
        require(len(events)==int(re.search('TRACE ([0-9]+)',b)[1])<4096,'lost')
        rows[k] = dict(counts=c,ios=c[1]+c[4],KiB=kib,delta_KiB=(c[3]+c[6])/2-kib,
                       grants=[x.index for x in events if x.kind=='G'])
    return dict(rows=rows,boot=meta['boot'],inputs={k:digest(folder/k) for k in
                ('guest.py','services.sh','probe.c','trial/console','trial/end.json')})


def report(dest):
    e = Path(__file__).resolve().parents[3]/'wiki/docs/testing/evidence/grow-final-02/v1'
    source = json.loads((e/'brief.json').read_text())['modes']
    # M1 and NE both reach the same 128-page grid before the MD trace interval.
    fault = md.reduce(dest/'md/M1','M1',lambda _,events:native_md.geometry('NE',events))
    require(fault['build']['sources']['mm/readahead.c']==source['M1']['kernel']['readahead.c'],'MD source')
    return dict(md=fault,brief={m:reduce(dest/m,source[m]) for m in MODES})


if __name__=='__main__':
    cmd,r,f,n,x = sys.argv[1:]
    root,old,new,out = map(Path,(r,f,n,x))
    if cmd=='md':
        md.boot(root,new,out/'md','M1')
    elif cmd=='cut':
        for m in MODES:
            run(root,(old if m=='E256' else new)/m,out/m)
    elif cmd=='report':
        print(json.dumps(report(out),indent=2,sort_keys=True))
    else:
        raise ValueError(cmd)
