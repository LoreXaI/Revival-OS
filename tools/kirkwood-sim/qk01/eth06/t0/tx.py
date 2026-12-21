from pathlib import Path
import tempfile,subprocess,sys
from hashlib import sha256
E=Path('historic/docs/evidence/v1.91-rc1/tools/ethernet').resolve()
pre=(E/'c1/credit.c').read_text().split('static struct sk_buff mock_skb')[0]
pre=pre.replace('struct net_device {','struct net_device { int ifindex;').replace('int ip_summed, protocol;', 'int ip_summed, protocol, len;')
root=Path(sys.argv[1]).resolve()
tso=(root/'net/core/tso.c').read_text()
hdr=(root/'include/net/tso.h').read_text()
def run(tmp,path,enabled):
    s=Path(path).read_text()
    def sub(a,b):
        i=s.index(a); return s[i:s.index(b,i)]
    (tmp/'types.h').write_text(sub('#define IS_TSO_HEADER', '/* global ****')+sub('struct rx_queue {','/* port register accessors'))
    (tmp/'device.h').write_text('typedef unsigned long long u64;\n'+pre)
    (tmp/'extra.h').write_text(Path('t0.inc').read_text() if path=='T0.c' else '')
    (tmp/'tso.h').write_text(hdr[hdr.index('#define TSO_HEADER_SIZE'):hdr.index('#endif')]+tso[tso.index('void tso_build_hdr'):])
    (tmp/'submit.h').write_text(sub('static inline unsigned int has_tiny','static int skb_tx_csum')+sub('static inline int\ntxq_put_data_tso','/* tx napi')+sub('static int txq_reclaim(', '/* tx rate control'))
    cc=['cc','-std=gnu11','-O1','-no-pie','-fsanitize=address,undefined','-fno-sanitize-recover=all','-Wall','-Werror','-Wno-unused-function','-Wno-unused-variable','-I',tmp]
    if enabled: cc.append('-DCONFIG_MV643XX_ETH_T0')
    subprocess.run([*cc,'tx.c','-o',tmp/'run'],check=True)
    return subprocess.check_output([tmp/'run'])
with tempfile.TemporaryDirectory(dir='.') as tmp:
    tmp=Path(tmp).resolve()
    ref=run(tmp,'H3.c',False)
    for mode in [False,True]: assert run(tmp,'T0.c',mode)==ref
    print(ref.decode(),end='')
    print('TX',len(ref.splitlines()),sha256(ref).hexdigest())
