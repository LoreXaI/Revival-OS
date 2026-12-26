# SPDX-License-Identifier: GPL-3.0-or-later
"""One local, fully allocated object at a time. Never use a mounted NAS."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from . import EDGES, MIB, require
from .long_sink import SIZE, SHA256, receive, reduce_sink


def pattern(out):
    """Independent Python reconstruction of the ARM926 sparse controls."""
    zero = bytes(MIB)
    offset = 0
    for i, edge in enumerate(EDGES):
        first = edge-65536
        while offset < first:
            block = zero[:first-offset]
            out.write(block)
            offset += len(block)
        region = bytearray(str(i+1).encode()*131072)
        region[65536:65542] = f'EDGE-{i}'.encode()
        out.write(region)
        offset += len(region)
    out.write(zero[:SIZE-offset])


def verify(path):
    info = path.stat()
    require(info.st_size == SIZE and info.st_blocks*512 >= SIZE, 'allocation')
    with path.open('rb') as f:
        require(os.lseek(f.fileno(),0,os.SEEK_HOLE) == SIZE, 'hole')
        f.seek(0)
        digest = hashlib.file_digest(f,'sha256').hexdigest()
    require(digest == SHA256, 'readback')
    return dict(length_B=info.st_size, allocated_B=info.st_blocks*512,
                first_hole_B=SIZE, sha256=digest)


def generator(root, command):
    target = root/'object'
    require(subprocess.run(command,stdout=subprocess.DEVNULL).returncode == 2, 'device')
    with target.open('xb') as f:
        def reject(label, *args):
            require(subprocess.run(command+list(args),stdout=f).returncode == 2, label)
        reject('argument','extra')
        f.seek(1)
        reject('offset')
        f.seek(0)
        alias = root/'alias'
        os.link(target,alias)
        reject('link')
        alias.unlink()
        require(f.tell() == 0 and not os.fstat(f.fileno()).st_size, 'dirty')
        subprocess.run(command, stdout=f, check=True)
        f.seek(0)
        reject('nonempty')
    return verify(target)


def replay(directory, qemu, binary):
    result = {}
    require(shutil.disk_usage(directory).free > SIZE+(8 << 30), 'free space')
    with tempfile.TemporaryDirectory(dir=directory) as tmp:
        result['source'] = generator(Path(tmp),[qemu,'-cpu','arm926',binary])
    events, receipt = [], {}
    with tempfile.TemporaryDirectory(dir=directory) as tmp:
        with subprocess.Popen([sys.executable,'-B','-m',__spec__.name,'--pattern'],
                              stdout=subprocess.PIPE) as producer:
            receive(tmp, producer.stdout.fileno(), producer.wait,
                    lambda *args: events.append(args), receipt)
        result['destination'] = verify(Path(tmp)/'payload')
    require([e[:2] for e in events] == [('APP_BEGIN',0)] +
            [('PROGRESS',i*MIB) for i in range(1,4098)] +
            [('TRANSFER_DONE',SIZE)], 'progress')
    require(all(b[2] > a[2] for a,b in zip(events,events[1:])), 'event clock')
    require(events[-2][2] < receipt['sync_start_ns'] <= receipt['closed_ns']
            <= events[-1][2], 'sync order')
    result['progress_count'] = len(events)-2
    result['last_progress_B'] = events[-2][1]
    result['digest_after_close_verified'] = True
    stats = reduce_sink(receipt)
    for endpoint in ('pipe','destination'):
        require([c['edge_B'] for c in stats[endpoint]['crossings']] == list(EDGES),
                'crossings')
    result['edges_B'] = EDGES
    result['sync_ns'] = stats['flush_ns']
    result['rows'] = len(receipt['rows'])
    result['events_sha256'] = hashlib.sha256(json.dumps(events).encode()).hexdigest()
    with (directory/'local.json').open('x') as out:
        json.dump(dict(events=events,receipt=receipt,stats=stats),out)
    return result


if __name__ == '__main__':
    if sys.argv[1:] == ['--pattern']:
        pattern(sys.stdout.buffer)
    else:
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument('directory',type=Path)
        parser.add_argument('qemu')
        parser.add_argument('binary')
        args = parser.parse_args()
        args.directory.mkdir(mode=0o700)
        print(json.dumps(replay(args.directory,args.qemu,args.binary),indent=2))
