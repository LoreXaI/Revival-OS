"""Offline negative control: exercise the stock worker decision, never a writer."""
from pathlib import Path
import hashlib, json, os, subprocess as sp, sys, tempfile

def sha(buf):
    return hashlib.sha256(buf).hexdigest()

def require(ok, label):
    if not ok:
        raise ValueError(label)

root=Path(__file__).resolve().parents[2]/'buildroot/full-system/direct-rootfs1'
worker=(root/'maintenance-worker').read_bytes()
state=(root/'maintenance-state').read_bytes()
require(sha(worker)=='59c0f7b707ebec2d36490afff9ecabbf76f79711eacb6d62ceffe41069163622','worker')
require(sha(state)=='651d0e5d6fed22374be2dec33cadf5359d76a5ae6b6b01c8aeb06f560d982c9f','state')
require(b'/sbin/revival-usb-maintenance install && return 0' in state,'dispatcher')
# Only the final branch of the pinned shell script. All writes are confined
# to a new regular file, without mount, writer, block device or sudo.
logic=worker.decode()[worker.index(b'if stage_image "$action"'):]
src,joint,safe=map(Path,sys.argv[1:])
for img in (src,joint,safe):
    require(img.is_file() and not img.is_symlink() and img.stat().st_size==128<<20,'input')
h3=src.read_bytes()
require(sha(h3)=='bfbc1f3f0bfc10fc9ff207bb485934a61af4394a116b252335ed2ffcb13caebe','baseline')
for img in (joint,safe):
    require(sha(img.read_bytes())==json.loads((img.parent/'p1.json').read_text())['p1'],'p1')
with tempfile.TemporaryDirectory() as work:
    p=Path(work)
    (p/'p1').write_bytes(h3)
    # Force a failed install after the first changed region of the image.
    (p/'delta').write_bytes(joint.read_bytes()[:8<<20])
    (p/'original').write_bytes(h3)
    result=sp.run(['sh','-eu'],input='''
action=install
stage_image() { :; }
write_image() {
    if [ "$1" = install ]; then
        dd if=delta of=p1 bs=1M conv=notrunc 2>/dev/null
        cp p1 torn
        return 1
    fi
    cp original p1
}
record_trial() { exit 3; }
record_rollback() { echo rolled-back; }
'''+logic,cwd=p,env={'PATH':'/usr/bin:/bin'},capture_output=True,text=True)
    require(result.returncode==0 and result.stdout.endswith('rolled-back\n'),'rollback failed')
    partial=sha((p/'torn').read_bytes())
    restored=sha((p/'p1').read_bytes())
    allowed={sha(f.read_bytes()) for f in (joint,safe)}
    require(len(allowed)==2 and restored==sha(h3) and partial!=restored and
            not {partial,restored}.intersection(allowed),'unprotected inverse')
    print(json.dumps(dict(worker=sha(worker),state=sha(state),rc=result.returncode,partial=partial,
                          restored=restored,admitted_at_half=False,scope='mock, host regular file'),indent=2))
