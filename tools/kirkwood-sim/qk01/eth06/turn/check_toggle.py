# SPDX-License-Identifier: GPL-3.0-or-later
"""OFF -> ON -> OFF -> rearm on the original sequential ETH-T0 host fixture.

Use the same TREE, HISTORIC and H3 inputs as t0/verify.sh. No target access.
"""
from pathlib import Path
import os
import shutil
import subprocess
import tempfile

base = Path(__file__).resolve().parents[1] / 't0'
# Extend only the test function in an isolated copy. The driver is unchanged.
probe = r"""
    /* A stopped capture accepts further IRQs and polls on both interfaces
       without modifying either frozen page, its IRQ count or the clock. */
    assert(!t0_stride && !t0_pending);
    t0_offset=0;
    char previous[2][PAGE_SIZE];
    int bytes[2];
    for (unsigned i=0; i<2; ++i) {
        t0_port=i;
        bytes[i]=t0_ops.get(previous[i],NULL);
        assert(bytes[i]>0 && bytes[i]<PAGE_SIZE);
    }
    static unsigned char snapshot[sizeof(t0_banks)];
    memcpy(snapshot,t0_banks,sizeof(t0_banks));
    u64 saved_ticks=ticks;
    for (unsigned i=0; i<2; ++i) {
        dev.ifindex=2+i;
        assert(!t0_match(&dev));
        assert(mv643xx_eth_irq(0,&dev)==IRQ_NONE);
        assert(!mv643xx_eth_poll(&p.napi,0));
    }
    assert(saved_ticks==ticks && !memcmp(snapshot,t0_banks,sizeof(t0_banks)));
    for (unsigned i=0; i<2; ++i) {
        t0_port=i;
        assert(t0_ops.get(page,NULL)==bytes[i]);
        assert(!memcmp(previous[i],page,bytes[i]));
    }
    /* Force the pending condition in isolation. No threaded IRQ simulation. */
    t0_pending=1;
    assert(t0_ops.get(page,NULL)==-EBUSY);
    assert(t0_ops.set("1",NULL)==-EBUSY && !t0_stride);
    t0_pending=0;
    assert(!t0_ops.set("1",NULL));
    assert(!t0_port && !t0_offset && t0_period==1);
    for (unsigned i=0; i<2; ++i) {
        struct t0_bank *b=&t0_banks[i];
        assert(!b->seen && !b->used && !b->lost && !b->total.polls);
        dev.ifindex=2+i;
        assert(t0_match(&dev)==b);
        assert(!mv643xx_eth_poll(&p.napi,0));
        assert(b->seen==1 && b->used==1 && b->total.polls==1);
    }
    assert(!t0_ops.set("0",NULL) && !t0_pending && ticks>saved_ticks);
    for (unsigned i=0; i<2; ++i) {
        t0_port=i;
        assert(t0_ops.get(page,NULL)>0);
    }
"""

def main():
    if not __debug__:
        raise RuntimeError('Assertions required')
    with tempfile.TemporaryDirectory() as work:
        root = Path(work) / 't0'
        shutil.copytree(base, root)
        subprocess.run(['sha256sum','-c','--quiet','SHA256SUMS'],cwd=root,check=True)
        host = root / 'host.py'
        text = host.read_text()
        anchor = '    assert(t0_ops.get(page,NULL)==-ERANGE);\n    reset();'
        assert text.count(anchor)==1
        host.write_text(text.replace(anchor,anchor.replace('    reset();',probe+'    reset();')))
        env = dict(os.environ, PYTHONOPTIMIZE='0', PYTHONDONTWRITEBYTECODE='1')
        run = subprocess.run(['sh', 'verify.sh'], cwd=root, env=env, check=True,
                             text=True, stdout=subprocess.PIPE)
        print(run.stdout, end='')
        if '562d8e1af181fd424a957f13e8a917a188fcfa9bad070c6acc485dea223a20e5  mock.txt' not in run.stdout.splitlines():
            raise ValueError('unexpected capture digest')
    print('PASS two frozen banks, pending refusal, rearm and second stop')

if __name__ == '__main__':
    main()
