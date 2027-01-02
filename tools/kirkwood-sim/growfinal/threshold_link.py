# SPDX-License-Identifier: GPL-3.0-or-later
"""Reduce a private G512 / M2 / rollback build, without publishing binaries."""
from pathlib import Path
import json
import sys
from .episodes import sha, check


def receipt(folder, arm):
    def digest(path):
        return sha(folder/path)

    obj = arm['modes']['M2']['phase']
    delta = Path(__file__).with_name('patches')/'M2.patch'
    r = dict(candidate='48dbb568ffedd322ef8634f4c25f8de92a6c4c49',
             patch=sha(delta), linux='6.12.119',
             config=digest('tree/obj/.config'), module_symvers=digest('tree/obj/Module.symvers'),
             modules=len((folder/'M2.modules').read_text().splitlines()),
             source_G512=digest('tree/src/mm/readahead.c'), source_M2=obj['source'])
    for mode in ('G512', 'M2', 'return'):
        r[mode] = {}
        for kind in ('zImage', 'modules', 'o'):
            path = folder/f'{mode}.{kind}'
            r[mode][kind] = dict(sha256=digest(path), bytes=path.stat().st_size)
    check(r['G512']==r['return'], 'rollback')
    check(r['M2']['modules']==r['G512']['modules'] and r['modules']==50, 'modules')
    check(r['config']==arm['config'] and r['M2']['o']['sha256']==obj['binary'], 'offline object')
    check(r['source_G512']=='24098c65c64b1806d030283ae55d01679f986da3b61c9c47dff6a5fc217e9def', 'G512')
    check(r['patch']=='0cc9a034ce8945f53d41f084d34a9f3aee0e92655f65316057715354ce71431c', 'M2')
    return r


if __name__=='__main__':
    base = Path(sys.argv[1]).resolve()
    print(json.dumps(receipt(base/'target',json.loads((base/'arm.json').read_bytes())),
                     indent=2,sort_keys=True))
