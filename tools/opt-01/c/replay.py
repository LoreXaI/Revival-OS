"""One local entry point. The verification reads files only, no guest or NAS."""
import argparse, hashlib, json, subprocess, sys
from pathlib import Path
root=Path(__file__).resolve().parent
def verify(d):
    for line in (d/'SHA256SUMS').read_text().splitlines():
        h,name=line.split('  ',1)
        if hashlib.sha256((d/name).read_bytes()).hexdigest()!=h:raise ValueError(name)
def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--profile',choices=('all','s1','smb','media','raid'),default='all')
    profile=parser.parse_args().profile
    verify(root)
    ctx=json.loads((root/'context.json').read_text())
    if len(ctx['nfs_r3'])!=14 or any(v['max_block_size']!=65536 or v['threads']!=2 for v in ctx['nfs_r3']):
        raise ValueError('NFS historical')
    ram=ctx['ram_96']
    for i,j in [(0,1),(3,2)]:
        if not (ram[i]['peak_reads']==ram[j]['peak_reads']==1 and ram[i]['max_gap_ns']<ram[j]['max_gap_ns'] and ram[i]['MiB_s']<ram[j]['MiB_s']):
            raise ValueError('RAM historical')
    for name in ['s1','smb','media','raid']:
        if profile not in ('all',name): continue
        d=root/name
        verify(d)
        result=subprocess.run([sys.executable,'-B','replay.py'],cwd=d,stdout=subprocess.PIPE,check=True)
        if name=='smb':
            if result.stdout!=(d/'report.json').read_bytes():raise ValueError('SMB drift')
            print('SMB PASS 9 GET + PUT, rates and COPY/BUF')
        else:
            print(result.stdout.decode().strip())
if __name__=='__main__':main()
