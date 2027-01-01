"""Boundary check of the actual pressure conjunct in the ordinary patch."""
from pathlib import Path
import subprocess as sp
import tempfile
import hashlib

patch=(Path(__file__).resolve().parents[3]/'kernel/grow512-191/grow512.patch').read_bytes()
if hashlib.sha256(patch).hexdigest()!='08ccdc9a5d92f95678966b2bb2cf433a0e9936edf4267929c474e54f24cb6616':
    raise ValueError('different kernel patch')
body='\n'.join(l[1:] for l in patch.decode().splitlines() if l.startswith('+'))
i=body.index('(nr_free_pages()')
j=body.index('NR_WRITEBACK)))',i)+len('NR_WRITEBACK))')
code="""#include <assert.h>
#include <stdio.h>
#define nr_free_pages() free_pages
#define READ_ONCE(v) (v)
#define global_node_page_state(v) (v)
#define totalram_pages() ram
int main(void){
    unsigned totalreserve_pages=500, ram=65536, trials=0;
    for(unsigned NR_FILE_DIRTY=0; NR_FILE_DIRTY<=512; NR_FILE_DIRTY+=512)
    for(unsigned NR_WRITEBACK=0; NR_WRITEBACK<=256; NR_WRITEBACK+=256)
    for(unsigned free_pages=755; free_pages<758; free_pages++)
    for(unsigned index=0;index<3;index++) {
        unsigned NR_INACTIVE_FILE=2047+index+NR_FILE_DIRTY+NR_WRITEBACK;
        int denied="""+body[i:j]+""";
        assert(denied==(free_pages==755 && index==0));
        trials++;
    }
    printf("PASS pressure boundaries %u\\n",trials);
}
"""
with tempfile.TemporaryDirectory() as work:
    exe = Path(work)/'check'
    sp.run(['cc','-xc','-Wall','-Werror','-o',exe,'-'],input=code.encode(),check=True)
    sp.run([exe],check=True)
