#!/usr/bin/env python3
"""Exercise the production archive reader with synthetic, host-owned fixtures."""
import argparse
import json
import os
from pathlib import Path
import subprocess as sp
import tempfile

from check import SMALL, UUID, check, sha, stage, member

LAYOUT = Path(__file__).resolve().parents[3] / "buildroot/full-system/storage-layout"


def harness(folder, jansson):
    # Take the production consumers from this checkout. Only replace uid/gid
    # zero by this unprivileged user in this temporary translation unit.
    src = (LAYOUT/"storage-layout.c").read_text()
    test = src[:src.index('#include "../storage-bbl.h"')] + "\n#define LIMIT 8192\n"
    for name in ("field", "equals", "lower_hex", "strict_string", "digest", "uint_value",
                 "owned_file", "uuid_text", "load_record"):
        start = src.rindex("\nstatic ", 0, src.index(name + "("))
        stop = src.index("\n}",start) + 2
        test += src[start:stop] + "\n"
    test = test.replace("st.st_uid==0 && st.st_gid==0", "st.st_uid==getuid() && st.st_gid==getgid()")
    test += '''#include "storage-bbl-archive.h"
int main(void) {
    int fd=open(".", O_RDONLY|O_DIRECTORY|O_CLOEXEC);
    json_auto_t *idx=load_record(fd,"index");
    bool ok=bbl_archive_ok(fd,idx);
    close(fd);
    return ok ? 0 : 1;
}
'''
    (folder/"test.c").write_text(test)
    binary = folder/"test"
    sp.run(["cc","-O2","-std=c11","-Wall","-Wextra","-Werror","-I",jansson/"include","-I",LAYOUT,
            folder/"test.c",jansson/"lib/libjansson.a","-lcrypto","-o",binary],check=True)
    return binary


def verify(tmp,fixture,jansson):
    exe=harness(tmp,jansson)
    paths=[tmp/f"member{i}" for i in range(2)]
    for i,path in enumerate(paths):
        stage(path,SMALL,member(i))
    _,token,uuid=sp.check_output([fixture,"save",*paths,tmp],text=True).split()
    boot="7734fa81-8555-1234-a023-8955507ef501"
    fs="d5a92a02-c4a9-407a-b30b-9fe5cd75da03"
    check(uuid==UUID,"uuid")
    services=f"{uuid} {fs} {boot} sdb 12 sdc 13\nrw\nsmb-rw\nnfs-ro\nrtorrent\namule\nsftp\nmedia\n".encode()
    idx=dict(mode="enable-bbl",array_uuid=uuid,filesystem_uuid=fs,boot=boot,
             id="2"*32,mdadm="4.3",a="3"*64,b="4"*64,token=token,services_sha256=sha(services))
    seq=0
    def invoke(permit):
        nonlocal seq
        seq+=1
        check(sp.run([exe],cwd=tmp).returncode==(0 if permit else 1),f"archive case {seq}")
    def write(data):
        (tmp/"services").write_bytes(data)
        for name in ("intent","index"):
            (tmp/name).write_text(json.dumps(dict(idx,services_sha256=sha(data))))
    write(services)
    invoke(True)
    for name in ("intent","index","role0.bin","role1.bin","manifest","services"):
        f=tmp/name
        raw=f.read_bytes()
        f.write_bytes(raw[:-1])
        invoke(False)
        f.write_bytes(raw[:-1]+bytes([raw[-1]^3]))
        invoke(False)
        f.write_bytes(raw)
        f.chmod(0o644)
        invoke(False)
        f.chmod(0o600)
    for fault in (b"smb-ro\n", b"unrecognised\n", b"rw\n", b"\x00\n", b"\n"):
        write(services+fault)
        invoke(False)
    write(services.splitlines()[0]+b"\n")
    invoke(True)
    first,second,manifest=(tmp/x for x in ("role0.bin","role1.bin","manifest"))
    a,b=first.read_bytes(), second.read_bytes()
    first.write_bytes(b)
    second.write_bytes(a)
    manifest.write_text(manifest.read_text().replace(sha(a),"SWAP").replace(sha(b),sha(a)).replace("SWAP",sha(b)))
    invoke(False)
    print(f"PASS {seq} archive cases")


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("fixture",type=Path)
    cli.add_argument("jansson",type=Path)
    args=cli.parse_args()
    os.umask(0o077)
    with tempfile.TemporaryDirectory() as root:
        verify(Path(root),args.fixture.resolve(),args.jansson.resolve())
