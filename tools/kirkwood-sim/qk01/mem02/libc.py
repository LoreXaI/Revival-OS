# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare the implementation used by the static probe to the candidate ELF."""
import argparse
from hashlib import sha256
from pathlib import Path
import subprocess

from ram.study import check


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def elf_memcpy(path):
    raw = path.read_bytes()
    check(raw[:6] == b"\x7fELF\x01\x01" and raw[18:20] == b"\x28\x00", "expected ARM32 LE")
    symbols = subprocess.check_output(["readelf","-Ws",path],text=True).splitlines()
    matched = {(int(f[1],16),int(f[2])) for f in map(str.split,symbols)
               if len(f)>=8 and f[3]=="FUNC" and f[6]!="UND" and f[7].split("@")[0]=="memcpy"}
    check(len(matched)==1, "unique memcpy")
    va,size = matched.pop()
    segments = subprocess.check_output(["readelf","-Wl",path],text=True).splitlines()
    for f in map(str.split,segments):
        if not f or f[0]!="LOAD" or "E" not in f:
            continue
        off,base,total = [int(f[i],16) for i in (1,2,4)]
        if base<=va and va+size<=base+total:
            body=raw[off+va-base:off+va-base+size]
            check(len(body)==size>0,"truncated body")
            return body
    raise ValueError("unmapped memcpy")


if __name__ == "__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("unstripped",type=Path)
    cli.add_argument("library",type=Path)
    cli.add_argument("module",type=Path)
    args=cli.parse_args()
    check(digest(args.library)=="e30f3a0e7476f722a283f638ecdbf8d40d1e822db6651d0bc8e1e10f30522a25","r5 libc")
    check(digest(args.module)=="8e979efb867a6430eae6d8446d8d56a198b241b48f587e336779e18721b49bbb","r5 S1")
    sym=subprocess.check_output(["readelf","-Ws",args.module],text=True)
    check("UND memcpy@GLIBC_2.4" in sym,"missing import")
    code=elf_memcpy(args.unstripped)
    check(code==elf_memcpy(args.library),"different code")
    print(len(code),sha256(code).hexdigest())
