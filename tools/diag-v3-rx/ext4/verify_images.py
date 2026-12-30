"""Re-audit the private simulated disks in a newly allocated scratch directory."""
from pathlib import Path
import json
from datetime import datetime
from zoneinfo import ZoneInfo
import struct
import re
import hashlib
import shutil
import subprocess as sp
import tarfile
import tempfile
import audit
from run import TMP, DEST, M, require, sha


def unpack(kind, parent):
    dest=parent/kind
    dest.mkdir()
    source=DEST/kind/'images.tar.zst'
    baseline=json.loads((DEST/kind/'audit/members.json').read_text())
    names={f'{kind}/{stem}{i}':baseline[str(i)][field]['member_sha256']
           for stem,field in [('member','journal_only'),('copy-replay','kernel')] for i in [0,1]}
    with sp.Popen(['zstd','-qdc',source],stdout=sp.PIPE) as z:
        with tarfile.open(fileobj=z.stdout,mode='r|') as archive:
            for entry in archive:
                require(entry.name in names and entry.isfile() and entry.size==68*M,'unexpected disk')
                target=dest/Path(entry.name).name
                with archive.extractfile(entry) as src, target.open('xb') as f:
                    shutil.copyfileobj(src,f)
                require(sha(target)==names.pop(entry.name),'image content')
        require(not z.stdout.read().strip(b'\x00') and z.wait(timeout=10)==0 and not names,'archive')
    return baseline


def check_replayed_bytes(parent,kind,index,expected):
    # journal_only sets s_wtime to the host clock. Normalize only the time
    # and its superblock checksum in RAM for comparison to the initial run.
    source=parent/kind/('member'+index)
    header=(DEST/kind/f'audit/{index}-crash-after-header.log').read_text()
    stamp=re.search(r'^Last write time:\s+(.+)$',header,re.M)[1]
    when=datetime.strptime(stamp,'%a %b %d %H:%M:%S %Y')
    epoch=int(when.replace(tzinfo=ZoneInfo('Europe/Rome')).timestamp())
    checksum=int(re.search(r'^Checksum:\s+(0x[0-9a-f]+)$',header,re.M)[1],16)
    with tempfile.TemporaryDirectory(dir=parent) as scratch:
        image=Path(scratch)/'journal.img'
        with source.open('rb') as f:
            f.seek(M)
            image.write_bytes(f.read(130944*512))
        sp.run(['e2fsck','-p','-E','journal_only',image],check=True,capture_output=True,timeout=30)
        data=bytearray(image.read_bytes())
        struct.pack_into('<I',data,1024+48,epoch)
        struct.pack_into('<I',data,1024+1020,checksum)
        require(hashlib.sha256(data).hexdigest()==expected,'normalized journal replay')


def main():
    require(TMP.parent==Path('/dev/shm') and not TMP.stat().st_mode & 0o077 and
            shutil.disk_usage(TMP).free>1<<30,'private tmpfs')
    expected=audit.pattern()
    with tempfile.TemporaryDirectory(dir=TMP) as t:
        audit.TMP=Path(t)
        for k in ('g1','c1'):
            baseline=unpack(k,audit.TMP)
            logs=audit.TMP/k/'recheck'
            logs.mkdir()
            with tempfile.TemporaryDirectory(dir=audit.TMP) as tmp:
                actual=audit.audit(Path(tmp),logs,k,expected)
            for i in ('0','1'):
                expected_sha=baseline[i]['journal_only'].pop('image_sha256')
                actual[i]['journal_only'].pop('image_sha256')
                check_replayed_bytes(audit.TMP,k,i,expected_sha)
            require(actual==baseline,'member audit changed')
            print('PASS image archive and repeated readback',k)


if __name__=='__main__':
    main()
