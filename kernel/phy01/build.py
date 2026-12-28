#!/usr/bin/env python3
"""Reuse the frozen 96 recipe, explicitly insert instrumentation after trial."""
import argparse
import hashlib
from pathlib import Path
import subprocess as sp
import os

here=Path(__file__).resolve().parent
recipe=here.parent/'candidate-191/build.sh'
def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('linux',type=Path)
    parser.add_argument('config',type=Path)
    parser.add_argument('output',type=Path)
    parser.add_argument('--guest',action='store_true')
    parser.add_argument('--control',action='store_true')
    a=parser.parse_args()
    src=recipe.read_text()
    if hashlib.sha256(src.encode()).hexdigest()!='eb8e19d6ea5b954fbc3770688619ae40a2b1a71084ac1ae8f42ff534d14fe856':
        raise ValueError('96 build recipe changed')
    if not a.control:
        src=src.replace('cp "$config"','bash "$here/../phy01/apply.sh" "$root/src"\ncp "$config"')
    if a.guest:
        src=src.replace('e6f1dd0846f208efe38330dc95c6bc0ce3b46c450e68a847b108ae424d547d06','da0aea5b6e0b6d62968af93788c2bab469319255c1dbda427b79514bf7f0c019')
        src=src[:src.index('opt=(')]+"""kbuild zImage
cmp "$config" "$root/obj/.config"
"""+src[src.index('"${CROSS_COMPILE}objcopy"'):]
    if a.output.exists() or a.output.is_symlink():
        raise ValueError('fresh output required')
    sp.run(['bash','-c',src,str(recipe),a.linux,a.config,a.output,'trial'],check=True)

if __name__=='__main__':
    os.umask(0o077)
    main()
