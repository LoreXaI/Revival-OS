# SPDX-License-Identifier: GPL-3.0-or-later
"""Extract the proposed change verbatim and test its budget contract in C."""
from pathlib import Path
import subprocess as sp
import tempfile
code='\n'.join(l[1:] for l in Path('HTTP-ALIGN.patch').read_text().splitlines() if l.startswith('+') and not l.startswith('+++'))
src=r'''
#include <assert.h>
#include <stdio.h>
#define NETWORK_WRITE_USE_LINUX_SENDFILE
#define MAX_WRITE_LIMIT (256*1024)
#define B MAX_WRITE_LIMIT
#define buffer_clen(x) (x)
typedef long long off_t_test;
#define off_t off_t_test
typedef struct chunk {
    struct chunk *next;
    enum { MEM_CHUNK, FILE_CHUNK } type;
    off_t mem, offset;
    struct {off_t length;int is_temp;} file;
} chunk;
typedef struct {chunk *first,*last;} queue;
static off_t selected(queue *cq,off_t max_bytes) {
''' + code + r'''
    return max_bytes;
}
int main(void) {
    chunk f={.type=FILE_CHUNK,.file={4*B,0}},h={.type=MEM_CHUNK,.next=&f,.mem=253};
    queue q={&h,&f};
    assert(selected(&q,B)==B-4096+253);
    for(int k=0;k<B;k++) assert(selected(&q,k)==k);
    const int headers[]={0,1,234,253,4095,4096,9000};
    for(unsigned a=0;a<sizeof(headers)/sizeof(*headers);a++) {
        h.mem=headers[a];
        for(int r=0;r<B;r++){
            off_t len=f.file.length=(off_t)B*65536+r;
            off_t used=selected(&q,B);
            assert(used<=B && used>h.mem);
            if(used<B) assert((used-h.mem)%4096==0);
            assert((len+h.mem-1)/B==(len+h.mem-used+B-1)/B);
        }
    }
    h.mem=253; f.file.length=4*B-1; assert(selected(&q,B)==B);
    f.file.length=4*B; f.file.is_temp=1; assert(selected(&q,B)==B);
    f.file.is_temp=0; f.offset=123; assert(selected(&q,B)==B);
    f.offset=0; h.offset=1; assert(selected(&q,B)==B);
    h.offset=0; q.last=&h; assert(selected(&q,B)==B);
    q.first=&f; q.last=&f; assert(selected(&q,B)==B);
    q.first=NULL; assert(selected(&q,B)==B);
    puts("PASS 262144 reduced budgets, 7 x 262144 tails at 16 GiB, exclusions");
}
'''
with tempfile.TemporaryDirectory(dir='.') as tmp:
    exe=Path(tmp)/'budget'
    sp.run(['cc','-O2','-Wall','-Werror','-xc','-','-o',exe],input=src,text=True,check=True)
    sp.run([exe],check=True)
