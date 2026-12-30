"""Audit each member before MD resync and after guest recovery, using regular files only."""
from array import array
from run import DEST, M, PREFIX, SUFFIX, TMP, sha, save, require
import hashlib, json, os, re, subprocess as sp, sys, tempfile
from pathlib import Path


def pattern():
    words=array('I',(((i*2654435761)&0xffffffff)^0xda20035f
                     for i in range((PREFIX+SUFFIX+3)//4)))
    require(words.itemsize==4,'word size')
    if sys.byteorder!='little':
        words.byteswap()
    return words.tobytes()[:PREFIX+SUFFIX]


def audit(temp, dest, kind, expected):
    def execute(name,*args):
        p=sp.run(args,cwd=temp,stdout=sp.PIPE,stderr=sp.STDOUT,timeout=30,
                 env={**os.environ,'LC_ALL':'C'})
        with (dest/(name+'.log')).open('xb') as f:
            f.write(p.stdout)
        require(not p.returncode,(name,p.returncode))
        return p.stdout.decode(errors='strict')

    def describe(img,stage):
        header=execute(stage+'-header','dumpe2fs','-h',img)
        info=execute(stage+'-stat','debugfs','-R','stat out',img)
        def number(s,key):
            return int(re.search(r'\b'+key+r':\s+(\d+)',s)[1])
        mode=re.search(r'Type:\s+regular\s+Mode:\s+(\d+)',info)
        require(mode and mode[1]=='0600' and number(info,'User')==1000
                and number(info,'Group')==1000, 'file mode and identity')
        return dict(image_sha256=sha(img),needs_recovery='needs_recovery' in header,
                    journal_start=number(header,'Journal start'),size=number(info,'Size'))

    img=temp/'slice.img'
    r={}
    for i in range(2):
        result={}
        for phase,name in (('crash',f'member{i}'),('reboot',f'copy-replay{i}')):
            source=TMP/kind/name
            require(source.is_file() and not source.is_symlink() and source.stat().st_size==68*M,'member')
            full_sha=sha(source)
            if phase=='crash':
                require(full_sha==json.loads((DEST/kind/'end.json').read_text())['original_members'][i],'original')
            # Metadata 1.0, partition starts at sector 2048 and data_offset is
            # zero, both checked against this particular guest kit.
            with source.open('rb') as f:
                f.seek(M)
                img.write_bytes(f.read(130944*512))
            stage=f'{i}-{phase}'
            if phase=='crash':
                before=describe(img,stage+'-before')
                require(before['needs_recovery'] and before['journal_start']>0,'unreplayed journal')
                result['before']=before
                replay=execute(stage+'-replay','e2fsck','-p','-E','journal_only',img)
                require('recovering journal' in replay,'replay proof')
            summary=describe(img,stage+'-after')
            require(not summary['needs_recovery'] and summary['journal_start']==0,'recovery pending')
            fsck=execute(stage+'-check','e2fsck','-fn',img)
            require('Pass 5:' in fsck,'incomplete check')
            discrepancies=[k for k in ('Free blocks count wrong','Free inodes count wrong') if k in fsck]
            if phase=='reboot':
                require(not discrepancies and 'Fix?' not in fsck,'unclean kernel replay')
            out=temp/'out'
            execute(stage+'-out','debugfs','-R','dump out out',img)
            data=out.read_bytes()
            out.unlink()
            require(summary['size']==len(data) and PREFIX<=len(data)<=len(expected)
                    and expected[:len(data)]==data,'file bytes')
            execute(stage+'-payload','debugfs','-R','dump payload payload',img)
            payload=temp/'payload'
            require(sha(payload)==json.loads((DEST/kind/'start.json').read_text())['kit']['payload'],'other file')
            payload.unlink()
            require(full_sha==sha(source),'source changed')
            summary.update(member_sha256=full_sha,fsck_rc=0,fsck_discrepancies=discrepancies,
                           data_sha256=hashlib.sha256(data).hexdigest(),
                           prefix_sha256=hashlib.sha256(data[:PREFIX]).hexdigest(),payload_match=True)
            result['journal_only' if phase=='crash' else 'kernel']=summary
        r[str(i)]=result
    return r


if __name__=='__main__':
    require(TMP.parent==Path('/dev/shm') and not TMP.stat().st_mode & 0o077,'scratch')
    expected=pattern()
    for kind in ('g1','c1'):
        dest=DEST/kind/'audit'
        dest.mkdir()
        with tempfile.TemporaryDirectory(dir=TMP) as t:
            summary=audit(Path(t),dest,kind,expected)
        save(dest/'members.json',summary)
        save(dest/'manifest.json',{f.name:sha(f) for f in sorted(dest.iterdir())})
        print('PASS', kind,summary['0']['before'],summary['0']['journal_only'],summary['0']['kernel'])
