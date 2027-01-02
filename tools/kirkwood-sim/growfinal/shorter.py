# SPDX-License-Identifier: GPL-3.0-or-later
"""One intermediate contrast, decided before the run. Protect the historical 1 MiB prefix."""
import json
from pathlib import Path
import sys
from unittest.mock import patch
from . import native, useful, variants
from .previews import run
from .variants import sub, guest, phase


def threshold(s, steps):
    """E256 text, steps of 32 pages each, including the unmodified reference."""
    if type(steps) is not int or not 8 <= steps <= 128:
        raise ValueError('threshold steps')
    pages = steps * 32
    s=sub(s,'credit < 4096',f'credit < {pages}')
    s=sub(s,'credit == 4096',f'credit == {pages}')
    s=sub(s,'grow_pages, 4128',f'grow_pages, {pages+32}')
    s=sub(s,'credit == 4128',f'credit == {pages+32}')
    return sub(s,'Require 128 full gaps',f'Require {steps} full gaps')


def one(s):
    return threshold(s,8)


def guest_source(src,long,steps=8):
    if long:
        useful.probe(src,'E256')
    else:
        native.test_kernel(src,'E256')
    f=src/'mm/readahead.c'
    s=threshold(f.read_text(),steps)
    marker=steps*32+32
    f.write_text(sub(s,'index > 4128 && index < 4300',f'index > {marker} && index < {marker+112}'))


if __name__=='__main__':
    cmd,r,o=sys.argv[1:]
    root,folder=Path(r),Path(o)
    if cmd=='build':
        target=root/'out/lab-results/grow512-191/build/target2'
        original=(target/'src/mm/readahead.c').read_text()
        with patch.multiple(phase,OLD=original,NEW=one(variants.early(original))):
            obj=phase.build(target,folder/'short-object')
        print(json.dumps(obj,sort_keys=True,indent=2))
        for long in (False,True):
            with patch.object(guest.build,'patch',lambda s:guest_source(s,long)):
                guest.build.build(root,(folder/'scope' if long else folder)/'M1')
    elif cmd=='run':
        run(root,folder,folder,'M1')
        useful.run(root,folder/'scope/M1')
    else:
        raise ValueError(cmd)
