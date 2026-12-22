# SPDX-License-Identifier: GPL-3.0-or-later
"""Build a disposable SD1 tree whose extra observation can never admit a sample."""
from pathlib import Path
import shutil
import subprocess
import sys

here = Path(__file__).resolve().parent
policy, dest = sys.argv[1:]
subprocess.run(['sh', here.parent/'standby_diagnostic/prepare.sh', policy, dest], check=True)
health = Path(dest)/'health'
shutil.copyfile(here/'probe.inc', health/'probe.inc')
reader = health/'health_reader.c'
text = reader.read_text()


def insert(anchor, extra):
    global text
    if text.count(anchor) != 1:
        raise ValueError('SD1 fixture drift')
    text = text.replace(anchor, anchor+'\n'+extra)


insert('#include "veto.inc"', '''
#if !defined(HEALTH_FIXTURE) || !defined(STORAGE_BARRIER)
#error Only isolated fixture builds are supported
#endif
static struct {
    char gate[161];
    bool trusted;
    const char *body;
} tap;''')
insert('m.gate=get(fd,"run/revival-storage-protection/gate",160);',
       '    if(m.gate.n) memcpy(tap.gate,m.gate.p,m.gate.n);')
insert('memset(&diag,0,sizeof(diag));', '    memset(&tap,0,sizeof(tap));')
insert('const char *error=sample_body(g,r);', '''
    tap.body=error;
    struct stat attr;
    char data[161];
    ssize_t n=pread(gate,data,sizeof(data),0);
    tap.trusted=n>0 && n<=160 && (size_t)n==strlen(tap.gate)
        && !memcmp(data,tap.gate,(size_t)n) && !fstat(gate,&attr)
        && attr.st_uid==OWNER && attr.st_gid==GROUP && attr.st_nlink==1
        && (attr.st_mode&07777)==0644;''')
insert('    return error;\n}', '#include "probe.inc"')
if text.count("        prev=*s;") != 1:
    raise ValueError("SD1 continuity drift")
text = text.replace('        prev=*s;', '        struct standby_status prior=prev;\n        prev=*s;')
insert('                r.up,r.obs[0],r.obs[1],r.obs[2]);',
       '        if(why && expected==2) probe(g,&prior,&r,why,expected);')
reader.write_text(text)
