"""Generate disposable GROW512 guests using the previous RA launcher."""
import os
from pathlib import Path
import subprocess
import sys

here = Path(__file__).resolve().parent
ra = here.parents[1] / "ra"
temp = Path(os.environ["TMPDIR"]).resolve()
if temp.parent != Path("/dev/shm") or temp.stat().st_mode & 0o077:
    raise ValueError("private scratch required")
base = (ra / "fixture.c").read_text()
s = base.replace('static void state(unsigned mode){', 'static void state_silent(unsigned mode){')
s = s.replace('    printf("RA mode=', '}\nstatic void state(unsigned mode){\n    state_silent(mode);\n    printf("RA mode=')
s = s.replace('cmd(3,fd)==-1', 'cmd(4,fd)==-1').replace('cmd(1,fd)==8);\n            kill','cmd(3,fd)==8);\n            kill')
needle = 'if(!strcmp(argv[1],"guard")){'
assert s.count(needle) == 1
s = s.replace(needle, (here / "cases.inc").read_text() + ' else ' + needle)
for kind in ['local','nfs']:
    kit = temp / kind
    subprocess.run([sys.executable,'-B',ra/'nfs.py',ra.parents[1],kit],check=True)
    (kit/'fixture.c').write_text(s)
    if kind == 'local':
        shell = (ra/'guest.sh').read_text().replace('guard grow gap cap','guard grow stop16 jump return eof')
    else:
        shell = (kit/'guest.sh').read_text()
    restore = 'echo "$old" > "$ra"'
    assert shell.count(restore) == 1
    shell = shell.replace(restore, restore + '\ntest "$(cat "$ra")" = "$old"\necho "RA-RESTORED $old"')
    (kit/'guest.sh').write_text(shell)
# Keep the boundary probes separate so their truncations cannot affect the
# 40 MiB cases. The same disposable inode is shortened before each arm.
import shutil
kit = temp/'boundary'
shutil.copytree(temp/'local', kit)
(kit/'fixture.c').write_text(base.replace(needle,(here/'boundary.inc').read_text() + ' else ' + needle))
(kit/'guest.sh').write_text((kit/'guest.sh').read_text().replace('guard grow stop16 jump return eof','equal short'))
