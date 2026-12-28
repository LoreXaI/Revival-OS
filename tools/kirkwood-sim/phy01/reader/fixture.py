"""Private host-only synthetic test fixture. No arbitrary path or production call."""
import hashlib
import os
from pathlib import Path
import struct

BLOCK=131072
DOSE=128<<20


def fixture(work):
    path=work/'fixture.bin'
    buf=bytearray(struct.pack('<32768I',*((i*2654435761^0xa5a5a5a5)&0xffffffff for i in range(BLOCK//4))))
    sha=hashlib.sha256()
    with path.open('xb') as f:
        for i in range(DOSE//BLOCK):
            struct.pack_into('<III',buf,0,1,i,0)
            if f.write(buf)!=BLOCK:
                raise RuntimeError('write')
            sha.update(buf)
        f.flush()
        os.fsync(f.fileno())
    return path,sha.hexdigest()
