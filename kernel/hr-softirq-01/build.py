#!/usr/bin/env python3
"""Build a diagnostic kernel from the candidate recipe. No flasher."""
from pathlib import Path
import argparse
import hashlib
import os
import subprocess

HERE = Path(__file__).resolve().parent
RECIPE = HERE.parent / 'candidate-191/build.sh'
PIN = 'eb8e19d6ea5b954fbc3770688619ae40a2b1a71084ac1ae8f42ff534d14fe856'
KIRKWOOD = 'e6f1dd0846f208efe38330dc95c6bc0ce3b46c450e68a847b108ae424d547d06'
VERSATILE = 'da0aea5b6e0b6d62968af93788c2bab469319255c1dbda427b79514bf7f0c019'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('linux', 'config', 'output'):
        parser.add_argument(name, type=Path)
    parser.add_argument('--guest', action='store_true')
    a = parser.parse_args()
    src = RECIPE.read_text()
    if hashlib.sha256(src.encode()).hexdigest() != PIN:
        raise ValueError('review changed recipe')
    if a.output.exists() or a.output.is_symlink():
        raise ValueError('fresh output required')
    src = src.replace('cp "$config"', 'bash "$here/../hr-softirq-01/apply.sh" "$root/src"\ncp "$config"')
    if a.guest:
        src = src.replace(KIRKWOOD, VERSATILE)
        src = src[:src.index('opt=(')] + 'kbuild zImage modules\n' + src[src.index('cmp "$config"'):]
    subprocess.run(['bash', '-c', src, str(RECIPE), a.linux, a.config,
                    a.output, 'trial'], check=True)


if __name__ == '__main__':
    os.umask(0o077)
    main()
