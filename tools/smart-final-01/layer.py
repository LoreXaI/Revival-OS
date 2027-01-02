"""Reproduce the unsigned p1 layer on files only, with no mounts."""
import os, sys, json, stat, struct, hashlib, subprocess as sp
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'raid1-bbl-01'))
from compose import sha, require, H3, attributes, verify_tree, debug
BASE='bfbc1f3f0bfc10fc9ff207bb485934a61af4394a116b252335ed2ffcb13caebe'
def layer(lab,stage,output):
    src=lab/'raid1-bbl-02/a/v2/candidate.ext4'
    require(sha(src)==BASE,'p1')
    for f,h in H3.items():
        require(sha(lab/'eth-06/a/napi96'/f)==h,f)
    compose_image(src,stage,output,BASE,dict(h3=H3))


def compose_image(src,stage,output,base,metadata):
    require(src.is_file() and sha(src)==base,'source p1')
    before=verify_tree(src)
    after=before.copy()
    stamp=str(struct.unpack_from('<I',src.read_bytes(),1024+48)[0])
    output.mkdir(mode=0o700)
    image=output/'candidate.ext4'
    with image.open('xb') as f:
        f.write(src.read_bytes())
    batch=[]
    modes={}
    if (stage/'usr/sbin/smartctl').is_file():
        for f in ('/usr/sbin/update-smart-drivedb','/usr/share/smartmontools/drivedb.h'):
            del after[f]
            batch.append('rm '+f)
    for path in sorted(stage.rglob('*')):
        k='/'+str(path.relative_to(stage))
        require(all(c.isalnum() or c in '.-/_' for c in k) and not path.is_symlink(),k)
        if path.is_dir():
            if k in before:
                require(before[k]=='dir',k)
                continue
            batch += ['mkdir '+k,'sif '+k+' mode 040755']
            after[k]='dir'
        else:
            require(path.is_file() and k.startswith(('/usr/','/etc/init.d/')), k)
            mode='0%03o'%stat.S_IMODE(path.stat().st_mode)
            if k in before:
                require(mode==attributes(src,k), (k,mode,attributes(src,k)))
                batch.append("rm "+k)
            modes[k]=mode
            after[k]=sha(path)
            batch+=["write ."+k+" "+k,"sif "+k+" mode 010"+mode]
        for field in ("atime","ctime","mtime","crtime"):
            batch += [f"sif {k} {field} @{stamp}",f"sif {k} {field}_extra 0"]
    p=sp.run(['debugfs','-w','-f','-',image],cwd=stage,input='\n'.join(batch)+'\n',text=True,
             capture_output=True,check=True,env=dict(os.environ,E2FSPROGS_FAKE_TIME=stamp,TZ='UTC',LC_ALL='C'))
    require(len(p.stderr.splitlines())==1,p.stderr)
    sp.run(['e2fsck','-fn',image],check=True,stdout=sp.DEVNULL)
    got=verify_tree(image)
    require(got==after,'tree delta')
    for k,m in modes.items():
        require(attributes(image,k)==m,k)
    delta={k:[before.get(k),got.get(k)] for k in sorted(before.keys()|got.keys()) if before.get(k)!=got.get(k)}
    raw=bytearray(image.read_bytes())
    original=src.read_bytes()
    require(len(raw)==len(original)==128<<20,'size')
    blocks=0
    for i in range(0,len(raw),4096):
        if raw[i:i+4096]!=original[i:i+4096]:
            raw[i:i+4096]=original[i:i+4096]
            blocks+=1
    require(hashlib.sha256(raw).hexdigest()==base and sha(src)==base,'rollback')
    stats=debug(image,'stats').decode()
    free=int(stats.split('Free blocks:')[1].split()[0])
    obj=dict(variant=stage.name,source=base,p1=sha(image),rollback=base,delta=delta,
             changed_blocks=blocks,free_bytes=free*4096,signed_for_device=False,**metadata)
    print(stage.name,obj['p1'],len(delta),obj['free_bytes'])
    (output/'p1.json').write_text(json.dumps(obj,sort_keys=True,indent=2)+'\n')
if __name__=='__main__':
    os.umask(0o077)
    layer(*(Path(p).resolve() for p in sys.argv[1:]))
