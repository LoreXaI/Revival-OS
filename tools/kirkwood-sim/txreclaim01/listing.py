"""Extract only the command read and adjacent instructions from the lab build."""
from hashlib import sha256
import json
from pathlib import Path
import sys


def extract(root):
    series=json.loads((root/'arm.json').read_text())['series']
    data={}
    for name in ('ref','guard'):
        src=(root/name/'code.txt').read_bytes()
        if sha256(src).hexdigest()!=series[name]['listing']:
            raise ValueError(name)
        fn=src.decode().split('<mv643xx_eth_collect_events>:\n')[1].split('\n\n')[0]
        lines=fn.splitlines()
        i,=[n for n,s in enumerate(lines) if 'ldr' in s and '#72]' in s]
        data[name]=[s.strip().expandtabs() for s in lines[i-6:i+4]]
    return data


if __name__=='__main__':
    print(json.dumps(extract(Path(sys.argv[1])),indent=2))
