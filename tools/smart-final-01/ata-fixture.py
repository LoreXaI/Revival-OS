"""Generate an ARM926-only extension of OPT-04 SAT replies, outside the p1."""
from hashlib import sha256
import os
from pathlib import Path
import shutil
import subprocess as sp
import sys
import tempfile

HERE = Path(__file__).resolve().parent
REV = '57502cc2a34a9f1dad0ee3502554d20d5699aa83'


def archived(name, pin):
    raw = sp.check_output(['git', 'show', REV+':tools/opt-04/startup/'+name], cwd=HERE)
    if sha256(raw).hexdigest() != pin:
        raise ValueError(name)
    return raw.decode('ascii')


def prepare(extra):
    cc = os.environ['CC']
    extra = extra.resolve(strict=True)
    with tempfile.TemporaryDirectory() as tmp:
        reply = Path(tmp)/'reply.c'
        reply.write_text(archived('reply.c', '752690d3e76f0c26496e1094efa519f42354286283b1a55ff30ec8fa969cd928'))
        hdr = archived('smart-data.h', 'e4b341bd830eaefc1f5c75d223ee333a15c1fd07710bdfbbcb7c8eb0857c60b6')
        hdr = hdr.replace('    if (!io->dxferp', '''
    if (c[14]==0xb0 && c[4]==0xd4 && c[8]==2 && !io->dxfer_len) return DATA;
    if (!io->dxferp''').replace('p[363]=0xf7;', '''
        p[363]=(getenv("RUNNING") ? 0xf7 : 0); p[373]=30;''').replace(
            '    } else _exit(123);', '''
        if (c[8]==6 && getenv("DONE")) { p[2]=2; p[4]=42; p[508]=1; }
    } else _exit(123);''')
        (Path(tmp)/'smart-data.h').write_text(hdr)
        so = Path(tmp)/'ata-reply.so'
        sp.run([cc, '-Wall', '-Werror', '-shared', '-fPIC', '-DSMART_DATA', reply, '-o', so], check=True)
        for src in (so, HERE/'ata-guest.sh'):
            with src.open('rb') as f, (extra/src.name).open('xb') as g:
                shutil.copyfileobj(f, g)


if __name__ == '__main__':
    prepare(Path(sys.argv[1]))
