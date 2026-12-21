# SPDX-License-Identifier: GPL-3.0-or-later
"""Keep the board driver and its workload identical in both storage arms."""
import os
from pathlib import Path
import subprocess as sp
import sys
import trial
from standby_guest import overlay
from sync_trial import sub, HERE


def compose(base, dest, prepared):
    # compose.py substitutes the private synthetic network in this copy.
    body = (prepared/'drive.c').read_text()
    if '@QK_' in body or trial.read(base/'base.ext4','/qk-run') != (prepared/'run').read_bytes():
        raise ValueError('driver or synthetic network')
    header = (HERE/'baseline_load.c').read_text()
    body = sub(body, 'static int port(', header+'\nstatic int port(')
    body = sub(body, 'mark("open");', 'mark("open");\n    background();')
    exe = dest.with_suffix('.worker')
    if exe.exists():
        raise FileExistsError(exe)
    sp.run([os.environ['CC'],'-static','-Os','-s','-Wall','-Wextra','-Werror',
            '-x','c','-','-o',exe], input=body,text=True,check=True)
    overlay(base, dest, {'/qk-run':exe.read_bytes()})


if __name__ == '__main__':
    compose(*(Path(x).resolve() for x in sys.argv[1:]))
