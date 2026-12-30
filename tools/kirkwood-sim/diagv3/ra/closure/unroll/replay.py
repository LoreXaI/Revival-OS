"""Interleaved guest only. Reuse the V3 RA fixtures, private consoles and public reducer."""
from hashlib import sha256
from pathlib import Path
import importlib.util
import json
import os
import subprocess as sp
import sys

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
PUBLIC = HERE.parents[5]/'wiki/docs/testing/evidence/diag-v3/v2'
REF = '63ad05528d5e5d73e29b97a51edd4d8f6bfe13fd011c784065de9d5fcb72a057'
KERNEL = "5af02769a0c4d269db175a84bf239f98f48fe49e50760e72be360af667b2b0c4"
BUILD = '2e0afbcf183b37917837760a0361fa99a619726668e870c57cba4b1137c08753'
CASES = {'eio':['eio'], 'local':['conflict','advice','concurrent','pressure','interrupt'],
         'pressure':['pressure']}
sys.path.insert(0,str(BASE))
try:
    spec = importlib.util.spec_from_file_location('reference_ra',BASE/'reduce.py')
    original = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(original)
finally:
    sys.path.pop(0)
check = original.check
original.PINS = {**original.PINS,'zImage':KERNEL}


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def reference():
    file = PUBLIC/'ra.json'
    check(digest(file)==REF,'RA baseline')
    return json.loads(file.read_text())


def activate(shell,order=2):
    check(order in (2,3),'unsupported interleaving')
    before = '/mnt/fixture seed'
    during = '/mnt/fixture "$mode"'
    after = 'echo "$old" > "$ra"'
    check(all(shell.count(x)==1 for x in (before,during,after)),'fixture shell')
    shell = shell.replace(before,before+f'''
order=/sys/module/readahead/parameters/v3_order
test -w "$order"
grep -qx 0 "$order"
echo {order} > "$order"
grep -qx {order} "$order"
echo ORDER-ARMED-{order}''')
    shell = shell.replace(during,f'''grep -qx {order} "$order"
    echo "ORDER-{order}-$mode"
    /mnt/fixture "$mode"
    grep -qx {order} "$order"''')
    return shell.replace(after,'''echo 0 > "$order"
grep -qx 0 "$order"
echo ORDER-RESTORED-0
'''+after)


def prepare(kind,kit,order=2):
    check(kind in CASES,'kind')
    old = reference()['runs'][kind]
    sp.run([sys.executable,'-B',BASE/'prepare.py',kind,kit],check=True)
    check(all(digest(kit/name)==h for name,h in old['sources'].items()),'generated kit')
    shell = kit/'guest.sh'
    shell.write_text(activate(shell.read_text(),order))


def run(kind,base,root,images,qemu,kernel,cc,*,order=2):
    os.umask(0o077)
    expected=original.PINS
    files=[root/'kernel/hr-softirq-01/guest.py',images/'rootfs.ext4',images/'versatile-pb.dtb',
           qemu,cc,kernel]
    check([digest(p) for p in files]==list(expected.values()),'guest inputs')
    check(digest(root/'buildroot/full-system/test-raid-startup-qemu.py')==
          'dfa01ceae7b6d029a4fcf40c203aa4a9cac9684d7658730c9fab2b138bc04a38','startup')
    kit=Path(os.environ['TMPDIR'])/base.name
    prepare(kind,kit,order)
    check(not base.exists(),'destination')
    with base.with_suffix('.log').open('xb') as log:
        sp.run([sys.executable,'-B',kit/'guest.py',root,images,qemu,kernel,cc,base],
               stdout=log,stderr=sp.STDOUT,check=True)
    out=base/'kit'
    out.mkdir()
    for name in ('fixture.c','guest.py','guest.sh'):
        (out/name).write_bytes((kit/name).read_bytes())


def check_order(lines,kind,order=2):
    check(order in (2,3),'unsupported order')
    expected=[f'ORDER-ARMED-{order}']
    for case in CASES[kind]:
        expected.extend([f'ORDER-{order}-'+case,'OK '+case])
    expected.extend(['ORDER-RESTORED-0','PASS-RA'])
    actual=[s for s in lines if s.startswith(('ORDER-','OK ')) or s=='PASS-RA']
    check(actual==expected,'order or return')


def reduce(folder,order=2):
    ref=reference()
    check(digest(folder/'build.json')==BUILD,'guest recipe')
    recipe=json.loads((folder/'build.json').read_text())
    check(recipe['kernel']==KERNEL,'guest image')
    runs={}
    for kind in CASES:
        base=folder/kind
        row=original.one(base,kind)
        check_order((base/'console').read_text(errors='replace').splitlines(),kind,order)
        old=ref['runs'][kind]
        check(old['fixture_sha256']==row['fixture_sha256'],'binary changed')
        check(all(old['sources'][n]==row['sources'][n] for n in ('guest.py','fixture.c')),'sources')
        row['order_readback']=[0,order,0]
        runs[kind]=row
    # All local controls remain those of closure. No new NFS observation.
    check_local(runs,order)
    return dict(schema=1,source=ref['source'],physical=False,fit_allowed=False,
                pins=original.PINS,build_sha256=BUILD,guest_build=recipe,
                reference_sha256=REF,ram_mib=128,file_mib=40,
                members=2,md_metadata='1.0',page_bytes=4096,order=order,runs=runs)


def check_local(runs,order=2):
    check(order in (2,3),'unsupported order')
    check(set(runs)==set(CASES),'closure cases')
    original.NFS=()
    original.validate(runs)
    for kind,row in runs.items():
        check(row['order_readback']==[0,order,0],'order')
        check(row['states'][0]['mode']==0,'initial state')
        check(all(s['conflicts']==0 for s in row['states']),'unexpected conflict')
        check(row['states'][-1]['mode']==(0 if kind=='eio' else 1),'final observed mode')
    check(runs['eio']['states'][2]['hits']>0,'EIO control')
    check(runs['pressure']['pressure']['grants']>0,'pressure control')
    check(runs['local']['dual']['rounds']==18,'reader progress')


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('--plug',action='store_true',help='use interleaving with shared block plug')
    commands=parser.add_subparsers(dest='command',required=True)
    guest=commands.add_parser('run')
    guest.add_argument('kind',choices=CASES)
    guest.add_argument('paths',nargs=6,type=Path)
    commands.add_parser('reduce').add_argument('folder',type=Path)
    args=parser.parse_args()
    order=3 if args.plug else 2
    if args.command=='run':
        run(args.kind,*args.paths,order=order)
    else:
        print(json.dumps(reduce(args.folder,order),indent=2,sort_keys=True))
