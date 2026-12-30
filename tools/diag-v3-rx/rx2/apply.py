"""Compose only on private copies after RX-EXT4."""
import sys
from pathlib import Path
src = Path(sys.argv[1])
def change(path, changes):
    f = src/path
    s = f.read_text()
    for a,b,*last in changes:
        if last:
            a = s[s.index(a):s.index(last[0],s.index(a))]
        assert s.count(a) == 1, (f,a)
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
    ('if (rx && rx->mode <= 2', '', 'if (ext && ext->spare'),
    ('if (rx && !ext && rx->mode >= 3', 'if (rx && !ext && !rx->held &&\n\t\t    ', 'bytes == PAGE_SIZE && !offset_in_page(pos))\n\t\t\tstatus = shmem_rx_begin'),
    ('if (rx && rx->mode >= 3 && rx->held ==', 'if (rx && rx->held ==')])
change('fs/nfsd/vfs.c', [
    ('static unsigned int rxpage;\nmodule_param(rxpage, uint, 0600);',''),
    ('unsigned int mode = READ_ONCE(rxpage);',
     'unsigned int mode = shmem_mapping(file->f_mapping) ? 3 : 5;'),
    ('if (!mode || mode > 5 ||','if ('),
    ('shmem_rx_register(o);',''),
    ('if (mode == 5) {','if (!shmem_rx_register(o))\n\t\treturn vfs_iter_write(file, iter, pos, flags);\n\tif (mode == 5) {'),
    ('atomic_inc(&rxpage_noslot);','shmem_rx_withdraw(o);\n\t\t\tatomic_inc(&rxpage_noslot);')])
change('net/sunrpc/svcsock.c', [
    ('/* ARM926 guest only.', '#include <linux/revival_rxpage.h>\n\n', '/* Layout filter'),
    ('mode = READ_ONCE(rx_align);','mode = revival_rx_vector() ? 2 : 0;')])
cfg=src.parent/'obj/.config'
if cfg.exists():
    import subprocess
    assert 'CONFIG_MV643XX_ETH=y' in cfg.read_text()
    subprocess.run(['patch','-p1','--batch','--forward','--fuzz=0',
                    '-i',Path(__file__).resolve().parents[1]/'dma2/cb128-runtime.patch'],cwd=src,check=True)
