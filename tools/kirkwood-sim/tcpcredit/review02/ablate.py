# SPDX-License-Identifier: GPL-3.0-or-later
"""Second reading of TCP-CREDIT-01, frozen policies and counterfactual bounds."""
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import sys

from tcpcredit.model.learning import compare, predict

PIN = 'c39adb09c744035b6bf54df97e9c7c5a766398ec1014cc39eb854b17e68e66cb'


def read(path, digest):
    data = path.read_bytes()
    if sha256(data).hexdigest() != digest:
        raise ValueError(f'wrong input {path.name}')
    return json.loads(data)


def summary(scores):
    return {'better': scores.count(1), 'neutral': scores.count(0),
            'regression': scores.count(-100)}


def simplify(rows, plan):
    # Evaluate the previously chosen manual profile, a one-input gate,
    # and the previously fitted tree. No refit on the six reserve cases.
    arms = range(len(plan['actions']))
    manual = plan['manual']
    totals = {name: [] for name in ('REF', 'manual', 'gate', 'tree',
                                    'oracle', 'phase_oracle', 'opening', 'request')}
    vetoes = 0
    switches = 0
    gates = 0
    for row in rows:
        def score(actions):
            selected = [row['arms'][a][i] for i,a in enumerate(actions)]
            return compare(row['arms'][0], selected)

        # One diagnostic queue-depth proxy. In duplex read the RX side.
        j = 0 if plan['actions'][manual][0] else 2
        gate = [manual if x[j] >= 128 else 0 for x in row['x']]
        switches += gate[0] != gate[1]
        gates += sum(a != 0 for a in gate)
        for label, pair in [('REF', [0,0]), ('manual', [manual,manual]),
                            ('gate', gate), ('tree', [predict(plan['tree'],x) for x in row['x']])]:
            totals[label].append(score(pair))
        fixed = [score([a,a]) for a in arms]
        if fixed != row['scores']:
            raise ValueError('TCP-CREDIT-01 criterion changed')
        vetoes += fixed[1:].count(-100)
        totals['oracle'].append(max(fixed))
        totals['phase_oracle'].append(max(score(pair) for pair in product(arms, repeat=2)))
        for key in ('opening','request'):
            totals[key].append(row[key]['score'])
    return dict(paired_nonref=(len(arms)-1)*len(rows), vetoes=vetoes,
                gate_phase_disagreements=switches, gate_active_phases=gates,
                scores={k:summary(v) for k,v in totals.items()})


def replay(directory):
    index = read(directory/'learning.json', PIN)
    result = {}
    for filename,digest in index['traces'].items():
        name = Path(filename).stem
        rows = read(directory/filename,digest)
        result[name] = {group:simplify([rows[k] for k in index[group+'_names']], index[name])
                        for group in ('train','held')}
    return result



def overlap(directory):
    """Two private synthetic inodes. Snapshot shared cache without global eviction."""
    import ctypes
    import mmap
    import os
    from tempfile import TemporaryFile
    n = 64
    page = mmap.PAGESIZE
    size = 4*n*page
    libc = ctypes.CDLL(None,use_errno=True)

    def resident(fd):
        with mmap.mmap(fd,size,access=mmap.ACCESS_COPY) as mapping:
            vec = (ctypes.c_ubyte*(4*n))()
            addr = ctypes.addressof(ctypes.c_char.from_buffer(mapping))
            if libc.mincore(ctypes.c_void_p(addr),ctypes.c_size_t(size),vec):
                raise OSError(ctypes.get_errno(), 'mincore')
            return [x & 1 for x in vec]

    result = {}
    with TemporaryFile(dir=directory) as a, TemporaryFile(dir=directory) as b:
        for obj in (a,b):
            if obj.write(b'r'*size) != size:
                raise ValueError('short write')
            obj.flush()
            os.fsync(obj.fileno())
            os.posix_fadvise(obj.fileno(),0,size,os.POSIX_FADV_DONTNEED)
            os.posix_fadvise(obj.fileno(),0,size,os.POSIX_FADV_RANDOM)
        with open(f'/proc/self/fd/{a.fileno()}', 'rb', buffering=0) as second:
            if os.fstat(a.fileno()).st_ino != os.fstat(second.fileno()).st_ino:
                raise ValueError('alias')
            os.posix_fadvise(second.fileno(),0,size,os.POSIX_FADV_RANDOM)
            def snapshot():
                shared = resident(second.fileno())
                return [sum(shared[:n]),sum(shared[n:2*n]),sum(shared[2*n:3*n]),
                        sum(resident(b.fileno())[n:2*n])]
            result['cold'] = snapshot()
            for step,fd,start in [('first',a.fileno(),0), ('second',second.fileno(),n)]:
                if os.pread(fd,2*n*page,start*page) != b'r'*(2*n*page):
                    raise ValueError('readback')
                result[step] = snapshot()
    result['page_bytes'] = page
    result['isolated'] = (result['cold']==[0,0,0,0] and result['first']==[n,n,0,0]
                          and result['second']==[n,n,n,0])
    return result

if __name__ == '__main__':
    result = replay(Path(sys.argv[1]))
    if len(sys.argv)>2:
        result["cache"] = overlap(sys.argv[2])
    print(json.dumps(result,sort_keys=True, indent=2))
