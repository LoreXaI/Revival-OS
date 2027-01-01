"""Apply to a disposable H3 or ARM926 tree after RX-ALIGN, RX-PAGE, RX-MISS.

The NFS path uses the restricted tmpfs implementation and the port uses
the exact CB128 runtime patch from RX2. No ext4 donor or TX/RA changes.
"""
import sys
from pathlib import Path
src = Path(sys.argv[1])
if not (src / "include/linux/revival_rxpage.h").is_file():
    raise ValueError("RX-MISS required")
for rel in ("mm/filemap.c", "fs/ext4/inode.c", "include/linux/revival_rxpage.h"):
    if "rxext" in (src / rel).read_text():
        raise ValueError("unexpected ext4 extension in " + rel)


def change(path, changes):
    f = src/path
    s = f.read_text()
    for a,b,*last in changes:
        if last:
            a = s[s.index(a):s.index(last[0],s.index(a))]
        if s.count(a) != 1:
            raise ValueError((f, a))
        s = s.replace(a,b)
    f.write_text(s)

change('include/linux/revival_rxpage.h', [
    ('void shmem_rx_register','bool revival_rx_vector(void);\nbool shmem_rx_register'),
    ('int shmem_rx_page(struct rxpage_offer *, loff_t);','')])
change('mm/shmem.c', [
    ('static LIST_HEAD(rxpage_writes);', Path(__file__).with_name('gate.inc').read_text()+'\n','/* The stack entry'),
    ('#ifdef REVIVAL_RXPAGE\n/*\n * Only an unshared', '', 'static ssize_t shmem_file_read_iter'),
    ('if (!slot)\n\t\treturn NULL;\n\trx->held', 'if (!slot) {\n\t\trx->noslot++;\n\t\treturn NULL;\n\t}\n\trx->held')])
change('mm/filemap.c', [
    ('if (rx && rx->mode <= 2', 'if (rx && !rx->held &&\n\t\t    ', 'bytes == PAGE_SIZE && !offset_in_page(pos))\n\t\t\tstatus = shmem_rx_begin'),
    ('if (rx && rx->mode >= 3 && rx->held ==', 'if (rx && rx->held ==')])
change('fs/nfsd/vfs.c', [
    ('static unsigned int rxpage;\nmodule_param(rxpage, uint, 0600);',''),
    ('unsigned int mode = READ_ONCE(rxpage);',''),
    ('.mode = mode,','.mode = 3,'),
    ('if ((!mode || mode > 4) || !shmem_mapping','if (!shmem_mapping'),
    ('shmem_rx_register(&o);','if (!shmem_rx_register(&o))\n\t\treturn vfs_iter_write(file, iter, pos, flags);')])
change('net/sunrpc/svcsock.c', [
    ('/* ARM926 guest only.', '#include <linux/revival_rxpage.h>\n\n', '/* Layout filter'),
    ('mode = READ_ONCE(rx_align);','mode = revival_rx_vector() ? 2 : 0;')])

cfg=src.parent/'obj/.config'
if cfg.exists():
    import subprocess
    if 'CONFIG_MV643XX_ETH=y' not in cfg.read_text().splitlines():
        raise ValueError('H3 built-in driver required')
    subprocess.run(['patch','-p1','--batch','--forward','--fuzz=0',
                    '-i',Path(__file__).resolve().parents[1]/'dma2/cb128-runtime.patch'],cwd=src,check=True)
