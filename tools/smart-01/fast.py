"""Generate two independent, non-installed deltas against H3 and compare their parsers."""
import difflib
import itertools
from pathlib import Path
import subprocess as sp
import sys

root=Path(__file__).resolve().parents[2]


def prepare(out):
    for name,file in [('power','buildroot/full-system/storage-policy/storage-smart.sh'),
                      ('pic','buildroot/thermal-autonomy/stable/thermal-checkpoint.sh')]:
        base=sp.check_output(['git','show','0e5b5064:'+file],cwd=root,text=True)
        if name=='power':
            anchor='    local status=$1 output=$2\n'
            fast="""    # Recognize the canonical final line. Keep the original parser for
    # additional diagnostics, alternate formatting and all uncertain states.
    local lf='
'
    case "$status:${output##*"$lf"}" in
        '0:Device is in ACTIVE or IDLE mode'|'0:Device is in ACTIVE_NV_UP mode'|\\
        '0:Device is in IDLE mode'|'0:Device is in IDLE_'[ABC]' mode')
            printf spinning; return 0 ;;
        '90:Device is in STANDBY mode, exit(90)'|'90:Device is in STANDBY_Y mode, exit(90)')
            printf standby; return 0 ;;
    esac
"""
            changed=base.replace(anchor,anchor+fast)
            def extract(text):
                return text[text.index('storage_smart_power()'):text.index('# Only unique')]
        else:
            anchor='    if observed=$(printf'
            # Leave handling and failure paths byte-identical by keeping one if.
            changed=base.replace(anchor,'''    if { [ "$result" = 'REVIVAL_PIC_EVENT read=sampled indicator=unchanged fan=normal power=0' ] ||
         [ "$result" = 'REVIVAL_PIC_EVENT read=sampled indicator=unchanged fan=unknown power=0' ]; } &&
        observed=$result || observed=$(printf''')
            def extract(text):
                start=text.index('    if ',text.index('    # PIC sample and its age'))
                return 'parse() {\n    local observed result=$1\n'+text[start:text.index('        case "$observed" in',start)]+'        printf "%s" "$observed"\n    else return 1; fi\n}\n'
        if (root/file).read_text() not in (base, changed):
            raise ValueError('rebase '+file)
        assert base.count(anchor)==1 and changed!=base
        (out/(name+'.patch')).write_text(''.join(difflib.unified_diff(base.splitlines(True),changed.splitlines(True),'a/'+file,'b/'+file)))
        for flag, text in [('ref',base),('fast',changed)]:
            sp.run(['busybox','sh','-n'],input=text,text=True,check=True)
            (out/(name+'-'+flag)).write_text(extract(text))


def tests(out):
    for name in ('power','pic'):
        paths=[out/(name+'-'+mode) for mode in ('ref','fast')]
        if name=='power':
            data=[(str(rc),prefix+'Device is in '+msg+suffix)
                  for rc in (0,90,91,2)
                  for prefix in ('','header\n','prefix ')
                  for suffix in ('','\nmore','!','\r')
                  for msg in ['ACTIVE or IDLE mode','ACTIVE_NV_UP mode','ACTIVE_NV_DOWN mode','IDLE mode',
                              'IDLE_A mode','IDLE_B mode','IDLE_C mode','IDLE_D mode','SLEEP mode, exit(90)',
                              'STANDBY mode, exit(90)','STANDBY_Y mode, exit(90)']]
            fn='storage_smart_power'
        else:
            data=[(f'REVIVAL_PIC_EVENT read={r} indicator={i} fan={f} power={n}',) for r,i,f,n in itertools.product(
                ('sampled','failed','invalid'),('unchanged','failed','submitted'),('normal','fault','unknown'),
                ('0','1','23','0\nother','-','00'))]
            fn='parse'
        for args in data:
            def run(path):
                return sp.run(['busybox','sh','-ec','. "$0"; '+fn+' "$@"',path,*args],capture_output=True,timeout=3)
            a,b=map(run,paths)
            assert a.returncode==b.returncode and a.stdout==b.stdout and not a.stderr+b.stderr,(a,b)
        print('PASS',name,len(data),'pairwise parser cases')


if __name__=='__main__':
    dest=Path(sys.argv[1])
    dest.mkdir()
    prepare(dest)
    tests(dest)
