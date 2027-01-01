"""Compile the accepted-marker path from grow.inc. No kernel or MD writes."""
from pathlib import Path
import subprocess
import tempfile

source = Path(__file__).with_name("grow.inc").read_text()
body = source[source.index("if (!v3_next || idx != v3_next)"):source.index("\nout:\n", source.index("if (!v3_next || idx != v3_next)"))]
assert "v3_breaks" not in body
program = """
#include <assert.h>
#include <stdio.h>
#define PAGE_SHIFT 12
#define V3_GROW512 3
#define atomic_inc(p) (++*(p))
#define i_size_read(inode) (end << PAGE_SHIFT)
typedef long long loff_t;
static unsigned v3_begin, v3_next, v3_grants, v3_first, v3_active;
static int accept(unsigned idx, loff_t end){
    int mode=0;
""" + body + """
    return mode;
}
int main(void){
    for (unsigned gap=0;gap<=1;gap++) {
        v3_next=v3_begin=v3_grants=v3_first=v3_active=0;
        assert(accept(32,10240)==0);
        unsigned first=gap?4192:4128;
        for (unsigned x=gap?96:64;x<first;x+=32) assert(accept(x,10240)==0);
        assert(accept(first,first+160)==3 && v3_first==first);
        assert(v3_next==first+128 && v3_active==1);
        assert(!accept(v3_next,first+128+159));
        assert(v3_grants==1);
        printf("skip64=%u first=%u grants=%u\\n",gap,v3_first,v3_grants);
    }
}
"""
with tempfile.TemporaryDirectory() as d:
    exe = Path(d)/"marker"
    subprocess.run(["cc", "-x", "c", "-Wall", "-Wextra", "-Werror", "-o", exe, "-"], input=program, text=True, check=True)
    subprocess.run([exe], check=True)
