"""Audit the identically rebuilt offline kit, including its legacy image header."""
from pathlib import Path
import hashlib
import json
import sys
import zlib


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check(ok, label):
    if not ok:
        raise ValueError(label)


def report(base, supplied, replica):
    def tree(folder):
        return {str(f.relative_to(folder)):sha(f) for f in folder.rglob("*") if f.is_file()}
    check(tree(supplied)==tree(replica), "independent replay")
    source = sha(base/"diag.json")
    target = sha(supplied/"diag.json")
    check(source=="bdd81c717287266fc8c6c30c7bb8c2d60c318fdb435aed14a3873d8ee0437201","source")
    check(target=="377a61ca5cb926fc5e712fa9f07065fe8caa5df3d1050d1aefd8b98e2cd54271","target")
    data = json.loads((supplied/"diag.json").read_bytes())
    check(data["input_manifest_sha256"]==source and data["profile"]=="v3-tx","profile")
    check(tree(base/"return")==tree(supplied/"return"),"H3")
    old, new = [(root/"forward/revival-direct.uImage").read_bytes()
                for root in (base,supplied)]
    check(sha(base/"forward/RootFS1-stock.bin")==sha(supplied/"forward/RootFS1-stock.bin")
          ==data["rootfs"],"RootFS1")
    check(old[:4]==new[:4] and old[8:32]==new[8:32] and old[64:]==new[64:], "payload")
    check(zlib.crc32(new[:4]+bytes(4)+new[8:64])==int.from_bytes(new[4:8],"big")
          and zlib.crc32(new[64:])==int.from_bytes(new[24:28],"big"),"crc")
    check(new[32:64].rstrip(bytes(1))==b"Revival 1.91 DIAG v3-TX","label")
    return dict(source=source,receipt=target,files=tree(replica),
                payload_sha256=hashlib.sha256(new[64:]).hexdigest(),
                forward=data["forward"],rollback=data["rollback"],installed=False)


if __name__=="__main__":
    print(json.dumps(report(*map(Path,sys.argv[1:])),indent=2,sort_keys=True))
