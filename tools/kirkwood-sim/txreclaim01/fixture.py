"""Run extracted H3 bodies with mocked MMIO, queue and ownership."""
from pathlib import Path
import subprocess
import json
import sys
import shlex
from arm import SERIES, require, digest

HERE=Path(__file__).resolve().parent


def render(name, source):
    def part(a,b):
        i=source.index(a)
        return source[i:source.index(b,i)]
    def func(signature):
        i=source.index(signature)
        return source[i:source.index('\n}',i)+2]
    defines=['TXQ_COMMAND','INT_CAUSE','INT_CAUSE_EXT','INT_EXT','INT_EXT_TX',
             'INT_TX_END','INT_TX_END_0','INT_RX','INT_RX_0','INT_EXT_LINK_PHY',
             'TXQ_CURRENT_DESC_PTR(q)','BUFFER_OWNED_BY_DMA','ERROR_SUMMARY',
             'TX_ENABLE_INTERRUPT','TX_LAST_DESC','DESC_DMA_MAP_PAGE']
    rows=[s for s in source.splitlines() if s.startswith('#define ') and s.split()[1] in defines]
    require(len(rows)==len(defines),'defines')
    return '\n'.join(rows+[f"#define PROBE {int('rx' in name)}",f"#define JOINT {int('joint' in name)}",
             '#include <stdint.h>','typedef uint16_t u16;typedef uint32_t u32;',
             part('struct tx_desc {','#else').split('#elif defined(__LITTLE_ENDIAN)')[1],
             (HERE/'start.inc').read_text()]+[func(x) for x in [
             'static void txq_enable(', 'static void txq_maybe_wake(', 'static void txq_kick(',
             'static int txq_reclaim(', 'static int mv643xx_eth_refill_turn(',
             'static int mv643xx_eth_collect_events(', 'static int mv643xx_eth_poll(']]
             +[(HERE/'end.inc').read_text()])


def run(root,cc):
    report={'columns':['trials','read_command','read_pointer','enable','locks'],'runs':{}}
    for name in SERIES:
        p=root/name
        f=p/'fixture.c'
        f.write_text(render(name,(p/'input.c').read_text()))
        results=[]
        for compiler,runner in [('gcc',[]),(cc,['qemu-arm','-cpu','arm926'])]:
            exe=p/('native' if not runner else 'arm')
            subprocess.run([compiler,'-std=gnu11','-O2','-Wall','-Wextra','-Werror','-static',
                            f.name,'-o',exe.name],check=True,cwd=p)
            results.append(list(map(int,subprocess.check_output(runner+[str(exe)]).split())))
        require(results[0]==results[1],name)
        report['runs'][name]=dict(counts=results[0],source=digest(f),arm=digest(exe))
    print(json.dumps(report,indent=2,sort_keys=True))


if __name__=='__main__':
    run(Path(sys.argv[1]).resolve(),sys.argv[2])
