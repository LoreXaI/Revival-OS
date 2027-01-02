# SPDX-License-Identifier: GPL-3.0-or-later
"""One additional short-access contrast. Keep guest/real network separate."""
from pathlib import Path
from unittest.mock import patch
import sys
from . import suite
from .native import MODES, require, sub

LENGTHS=(4,64,128,132,192,256,384,512,644,1024,2048,8192,16384,16576,16704,17408)
PREVIEWS=r'''
static int preview(unsigned kib)
{
    int f=open("/mnt/payload",O_RDONLY), fd=-1;
    CHECK(f>=0 && read(f,ref,8*M)==8*M && !close(f));
    unsigned repeats=kib>2 ? 1 : 16, bytes=kib>2 ? kib*1024 : 256*1024;
    for (unsigned j=0;j<repeats;j++) {
        if (fd<0) fd=open(BIG,O_RDONLY);
        CHECK(fd>=0);
        unsigned base=kib==1 ? j*2*M : kib==2 ? (j*7%16)*2*M : 0;
        for (unsigned i=0;i<bytes;i+=SLAB)
            CHECK(!tested(fd,base+i,bytes-i<SLAB ? bytes-i : SLAB));
        if (kib==1) {
            CHECK(!close(fd));
            fd=-1;
        }
    }
    if (fd>=0) CHECK(!close(fd));
    printf("DATA-OK %u\n",repeats*bytes);
    return 0;
}
'''

def run(r,base,dest,m):
    src=sub(suite.probe(),'int main(int argc,char **argv)',PREVIEWS+'\nint main(int argc,char **argv)')
    src=sub(src,'if (!strcmp(argv[1],"edge"))','if (!strcmp(argv[1],"brief")) rc=preview(atoi(argv[2]));\n\telse if (!strcmp(argv[1],"edge"))')
    brief='for n in '+' '.join(map(str,(*LENGTHS,1,2)))+'; do dose brief "$n"; done\n'
    doses=suite.DOSES.replace('for kind in local',brief+'for kind in local')
    with patch.object(suite,'probe',lambda:src),patch.object(suite,'DOSES',doses):
        suite.run(r,base/m,dest/m/'brief')

if __name__=='__main__':
    r,b,o,m=sys.argv[1:]
    require(m in MODES,'mode')
    (Path(o)/m).mkdir(exist_ok=True)
    run(Path(r),Path(b),Path(o),m)
