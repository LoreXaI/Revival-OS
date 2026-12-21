# SPDX-License-Identifier: GPL-3.0-or-later
"""Deterministic interleavings on normal files only. Run with full-system directory."""
from pathlib import Path
import tempfile
import hashlib
import subprocess
import sys

here = Path(__file__).resolve().parent
base = Path(sys.argv[1])


def source(file, pin):
    raw = (base/file).read_bytes()
    if hashlib.sha256(raw).hexdigest() != pin:
        raise ValueError(file)
    return raw.decode()


events = source("storage-events/revival-storage-events",
                "881fbf0bce59e4a153d8f9262c21f2f22b04435da61eab9385f136f30adb0a10")
topology = source("storage-policy/storage-topology.sh",
                  "70437b8831879d7c023b4252a6779f4a5fffd4db6a31c77c5784cbe220eb5cea")
topology = topology.replace(" -b ", " -f ")  # same substitution as test-storage-events.py
def chunk(start, end):
    return "".join(events.splitlines(True)[start-1:end])


def put(path,text):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(text+"\n")


def setup(root):
    sysdir = root/"sys"
    for i, name in enumerate(("sda","sdb","sdc")):
        disk = sysdir/"devices"/"platform"/("ata"+str(i+1))/"host0"/"block"/name
        put(disk/"diskseq",str(i+77))
        put(disk/"queue"/"rotational","1")
        put(disk/"device"/"iotmo_cnt",str(i+3))
        part = disk/(name+"3")
        put(part/"partition","3")
        put(root/"dev"/name,"")
        (sysdir/"block").mkdir(exist_ok=True)
        (sysdir/"block"/name).symlink_to(disk)
        if i<2:
            role=sysdir/"array"/"md"/("rd"+str(i))
            put(role/"state","in_sync")
            (role/"block").symlink_to(part)


header = r"""set -eu
export LC_ALL=C
sys=$PWD/sys dev=$PWD/dev
array=$sys/array
exec 8>sample.lock 9>raid.lock
flock -xn 8
flock -xn 9
if flock -xn raid.lock true; then exit 70; fi
if flock -xn sample.lock true; then exit 71; fi
changed_counter() { printf '%s:%s:%s\n' "$1" "$2" "$3"; }
p=$array/md/rd0
q=$array/md/rd1
a=$sys/block/sda
b=$sys/block/sdb
c=$sys/block/sdc
"""
cached = r"""        if [ "$role" = 0 ]; then disk=$member0; sequence=$sequence0
        else disk=$member1; sequence=$sequence1; fi
        [ -n "$disk" ] || continue
        name=${disk##*/}
"""
alternative = """    case "${disk##*/}" in
        sd[a-z]|sd[a-z][a-z]|sd[a-z][a-z][a-z]) ;;
        *) return 1 ;;
    esac
"""
cases = {
    "stable":(":",":"),
    "fault":(":",'echo faulty > "$p/state"'),
    "replace":(":",'echo 150 > "$a/diskseq"; echo 19 > "$a/device/iotmo_cnt"'),
    "redirect":(":",'ln -sfn "$c/sdc3" "$p/block"'),
    "alias":(":",'ln -sfn "$(readlink -f "$c")" "$a"'),
    "partition":(":",'echo 2 > "$a/sda3/partition"'),
    "media":(":",'echo 0 > "$a/queue/rotational"'),
    "node":(":",'rm "$dev/sda"; ln -s "$dev/sdb" "$dev/sda"'),
    "recover":('echo faulty > "$p/state"','echo in_sync > "$p/state"'),
    "dedup":('ln -sfn "$a/sda3" "$q/block"','ln -sfn "$b/sdb3" "$q/block"'),
    "lost_role":(":",'rm "$p/block"'),
    "bad_seq":(":",'echo unknown > "$a/diskseq"'),
}


def observe(before,after,mode):
    with tempfile.TemporaryDirectory(dir=here) as work:
        setup(Path(work))
        top=topology
        if mode=="case":
            original=topology.splitlines(True)[94]
            assert "grep -Eq" in original
            top=topology.replace(original,alternative)
        body=chunk(285,295)
        if mode=="cached":
            body=body.replace(chunk(286,289),cached)
        script="\n".join((header,top,chunk(156,167),before,chunk(248,259),after,body))
        return subprocess.check_output((sys.argv[2:] or ["/bin/sh"])+["-c",script],cwd=work,text=True,
                                       timeout=4).strip().replace("\n",",")


print("case\treference\tcached\tcase_name")
for key,(before,after) in cases.items():
    ref,reuse,opt=(observe(before,after,m) for m in ("ref","cached","case"))
    assert ref==opt and (ref==reuse)==(key=="stable"), key
    print(key,ref,reuse,opt,sep="\t")
