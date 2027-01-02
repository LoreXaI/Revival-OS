# SPDX-License-Identifier: GPL-3.0-or-later
import json
from pathlib import Path
from subprocess import run
from tempfile import TemporaryDirectory
import unittest

from .pair import HELPER
from .review import EVIDENCE, review


class TestAdmission(unittest.TestCase):
    def test_receipt(self):
        p=EVIDENCE/'align-01b/v1'
        result=review(json.loads((p/'capture.json').read_text()))
        self.assertEqual(result,json.loads((p/'analysis.json').read_text()))

    def test_pair(self):
        # Exercise the actual helper. Index and offset have ARM widths.
        pre=r'''
#include <assert.h>
#include <stdint.h>
typedef uint32_t pgoff_t;
typedef uint64_t u64;
#define PAGE_SHIFT 12
#define READ_ONCE(v) (v)
#define noinline __attribute__((noinline))
struct file_ra_state {
    unsigned grow_pages, size, ra_pages, start, async_size;
    int64_t prev_pos;
};
'''
        main=r'''
#define CHECK(k,index,req,start,async,prev,c) \
    grow_pair(&(struct file_ra_state){c,32,32,start,async,((int64_t)prev)<<12},index,req,k)
int main(void) {
    for (unsigned c=32;c<4096;c+=32) {
        unsigned s=CHECK('S',2560,16,2528,32,2528,c);
        assert(s==c+1);
        unsigned a=CHECK('A',2591,1,2560,1,2576,s);
        assert(a==c+2 && CHECK('X',2528,16,2592,32,2592,a)==c);
        unsigned x=CHECK('X',2528,16,2560,1,2528,s);
        assert(x==c+3 && CHECK('A',2591,1,2560,1,2576,x)==c);
        assert(!CHECK('S',2560,32,2528,32,2528,c));
        assert(!CHECK('S',2592,16,2528,32,2528,c));
        assert(!CHECK('S',2560,16,2528,32,2528,s));
        assert(!CHECK('A',2592,16,2592,32,2592,a));
        assert(!CHECK('X',2528,16,2592,32,2576,a));
    }
    assert(!CHECK('S',2560,16,2528,32,2528,0));
    assert(!CHECK('S',2560,16,2528,32,2528,4096));
    assert(!CHECK('S',2560,16,2528,32,2528,4128));
    return 0;
}
'''
        with TemporaryDirectory() as tmp:
            binary=Path(tmp)/'test'
            run(['cc','-x','c','-std=c11','-Wall','-Werror','-o',binary,'-'],
                input=pre+HELPER+main,text=True,check=True)
            run([binary],check=True)
