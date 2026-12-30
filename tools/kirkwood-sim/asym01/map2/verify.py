"""Audit the patch against a pinned H3/96 source, without modifying that tree."""
from pathlib import Path
import hashlib
import subprocess
import sys
import tempfile

here = Path(__file__).resolve().parent
driver = Path(sys.argv[1]).resolve()
sha = lambda b: hashlib.sha256(b).hexdigest()
base = driver.read_bytes()
pins = (here / 'arm.txt').read_text().splitlines()


def check(ok,what):
    if not ok:
        raise ValueError(what)


check('REF '+sha(base)==pins[0],'source')
with tempfile.TemporaryDirectory() as work:
    args = ['patch','--batch','--fuzz=0','-s','-o','-']
    patch = here / 'h3-map2.patch'
    data = subprocess.check_output(args+['--forward',str(driver),str(patch)],cwd=work)
    check('MAP2 '+sha(data)==pins[1],'MAP2 source')
    dest = Path(work)/'driver.c'
    dest.write_bytes(data)
    check(subprocess.check_output(args+['-R',str(dest),str(patch)],cwd=work)==base,'rollback')

text = data.decode()
for begin,end in [('static int mv643xx_eth_poll(', 'static void port_start('),
                  ('static int txq_submit_tso(', 'static void txq_kick('),
                  ('static int txq_reclaim(', 'static void tx_set_rate('),
                  ('static int txq_init(', 'static int mv643xx_eth_collect_events('),
                  ('static void port_reset(', 'static int mv643xx_eth_shared_probe(')]:
    def section(s):
        i = s.index(begin)
        return s[i:s.index(end,i)]
    check(section(text)==section(base.decode()),begin)
check(text.count('tx_hw_index(mp, txq->index)')==8,'MMIO')
check(text.count('tx_hw_index(mp, 0)')==2,'IRQ')
check(text.count('tx_irq_mask(mp)')==2,'EXT')
check(text.count('INT_TX_END_0 << tx_hw_index(mp, i)')==1,'END mask')
print('Source, unchanged blocks and reverse patch PASS')
