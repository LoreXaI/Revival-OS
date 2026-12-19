#!/usr/bin/env python3
"""Offline host test of the actual C0 ethtool callbacks, with mock legacy stats."""
from pathlib import Path
import tempfile, subprocess, re
from test_overlay import section, STUBS
from overlay import FIELDS, HASHES

assert len(FIELDS) == len(set(FIELDS)) == 28
assert all(len('c0_' + f) < 32 for f in FIELDS)

for v in HASHES:
    src = Path(v, 'mv643xx_eth.c').read_text()
    types = section(src,'struct mv643xx_c0_irq {','\n#endif')
    names = section(src,'static const char mv643xx_c0_names','\nstatic_assert')
    get = section(src,'static void mv643xx_c0_get_stats','\n#endif')
    table = section(src,'struct mv643xx_eth_stats {','\n};\n\nstatic int\n')+'\n};\n'
    s, m, p = [re.findall(r'^\s*'+kind+r'\((\w+)\),', table,re.M) for kind in ('SSTAT','MIBSTAT','POLLSTAT')]
    assert len(s)+len(m)==40
    assert not p
    fns = section(src, 'static void mv643xx_eth_get_strings(', '\nstatic const struct ethtool_ops')
    pre = r"""
#include <errno.h>
#include <stddef.h>
#include <stdio.h>
#define ETH_SS_STATS 99
#define sizeof_field(T,m) sizeof(((T*)0)->m)
struct ethtool_stats {int x;};
struct net_device_stats {u32 """+','.join(s)+""";};
struct mib_counters {u64 """+','.join(m)+""";};
struct net_device {struct mv643xx_eth_private *mp; struct net_device_stats stats;};
struct mv643xx_eth_private {
    struct net_device *dev;
    struct mv643xx_c0_stats c0_stats;
    unsigned c0_lock, poll_lock, mib_reads;
    struct mib_counters mib_counters;
    struct {u64 """+','.join(p or ['unused'])+""";} poll_stats;
};
#define netdev_priv(dev) ((dev)->mp)
#define mv643xx_eth_get_stats(dev) ((void)(dev))
#define mib_counters_update(mp) ((mp)->mib_reads++)
"""
    body = r"""
int main(void){
   struct mv643xx_eth_private mp={0};
   struct net_device dev={.mp=&mp};
   mp.dev=&dev;
   int n=mv643xx_eth_get_sset_count(&dev,ETH_SS_STATS);
   assert(mv643xx_eth_get_sset_count(&dev,0)==-EOPNOTSUPP);
   int base=ARRAY_SIZE(mv643xx_eth_stats);
   assert(n==base+ARRAY_SIZE(mv643xx_c0_names));
   unsigned char strings[n+2][ETH_GSTRING_LEN];
   memset(strings,0x55,sizeof strings);
   uint64_t stats[n+2];
   memset(stats,0x55,sizeof stats);
   mv643xx_eth_get_strings(&dev,0,strings[1]);
   assert(strings[1][0]==0x55);
   mv643xx_eth_get_strings(&dev,ETH_SS_STATS,strings[1]);
   dev.stats.rx_packets=123;
   mp.mib_counters.rx_overrun=(1ULL<<34)+20;
   """+''.join(f'mp.c0_stats.{f}=(1ULL<<40)+{i};\n' for i,f in enumerate(FIELDS))+r"""
   mv643xx_eth_get_ethtool_stats(&dev,NULL,stats+1);
   assert(!mp.c0_lock && !mp.poll_lock && mp.mib_reads==1);
   assert(stats[1]==123 && stats[40]==(1ULL<<34)+20);
   assert(stats[0]==0x5555555555555555ULL && stats[n+1]==stats[0]);
   for(int i=0;i<ETH_GSTRING_LEN;i++)assert(strings[0][i]==0x55&&strings[n+1][i]==0x55);
   for(int i=0;i<base;i++)assert(!memcmp(strings[i+1],mv643xx_eth_stats[i].stat_string,ETH_GSTRING_LEN));
   """+''.join(f'assert(!strcmp((char*)strings[base+1+{i}],"c0_{f}")); assert(stats[base+1+{i}]==(1ULL<<40)+{i});\n' for i,f in enumerate(FIELDS))+r"""
   printf("legacy %d, total %d\n",base,n);
}
"""
    with tempfile.TemporaryDirectory() as work:
        source=Path(work)/'test.c'
        source.write_text(STUBS+types+pre+names+get+table+fns+body)
        print(v, "ethtool", flush=True)
        subprocess.run(["cc", "-std=gnu11", "-DCONFIG_MV643XX_ETH_IRQ_DIAG=1",
                        "-fsanitize=undefined", "-fno-sanitize-recover=all",
                        source, "-o", source.with_suffix("")], check=True)
        subprocess.run([source.with_suffix("")], check=True)
