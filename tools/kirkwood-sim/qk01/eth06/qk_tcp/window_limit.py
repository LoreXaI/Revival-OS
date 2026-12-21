# SPDX-License-Identifier: GPL-3.0-or-later
"""QK-W02. One restricted QEMU guest with a fixed synthetic peer receive window."""
import argparse
import collections
import hashlib
import json
import os
from pathlib import Path
import signal
import socket
import struct
import sys
import threading
import time

sys.path.insert(0, str(Path.cwd()))
from eth06.qk_tcp import probe_window as probe
from services import require

PLAN = '1cbd7a3c0c855c7dfbf3cabcbb17bc04c8bd3501fea167957f94e7d3bc0e6ec6'


def load(path):
    raw = path.read_bytes()
    require(hashlib.sha256(raw).hexdigest() == PLAN, 'plan drift')
    plan = json.loads(raw)
    require(probe.digest(Path(probe.__file__).read_bytes()) == plan['base_runner_sha256']
            and probe.sizes + [4096] == plan['requests_B'], 'runner drift')
    return plan


def checksum(packet):
    words = struct.iter_unpack('!H', packet + b'\0'*(len(packet)%2))
    n = sum(value for value, in words)
    while n > 65535:
        n = (n & 65535) + (n >> 16)
    return 65535-n


def limit(frame, window, counts):
    # QEMU usernet -> its only guest, from the synthetic SMB peer only.
    if frame[12:14] != b'\x08\x00' or frame[23] != 6:
        return frame
    require(frame[14] == 0x45 and len(frame)>=54 and frame[36:38]==b'\x01\xbd',
            'unexpected synthetic flow')
    total, = struct.unpack_from('!H', frame, 16)
    require(40<=total<=len(frame)-14 and window in (65535,49152,32768), 'geometry')
    pseudo = frame[26:34] + struct.pack('!HH', 6, total-20)
    end = 14+total
    require(checksum(pseudo+frame[34:end]) == 0, 'input TCP checksum')
    if not (frame[47] & 18):
        return frame
    require(frame[48:50] == b'\xff\xff', 'unexpected usernet advertisement')
    changed = bytearray(frame)
    struct.pack_into('!HH', changed, 48, window, 0)
    struct.pack_into('!H', changed, 50, checksum(pseudo+changed[34:end]))
    require(checksum(pseudo+changed[34:end]) == 0, 'output TCP checksum')
    counts['syn' if frame[47]&2 else 'ack'] += 1
    return bytes(changed)


def read(sock, n):
    buf = bytearray()
    while len(buf)<n:
        chunk = sock.recv(n-len(buf))
        if not chunk:
            require(not buf, 'short frame')
            return b''
        buf.extend(chunk)
    return bytes(buf)


class PrivateLink:
    def __init__(self, base, window):
        self.base, self.window = base, window
        self.listeners = []
        self.counts = collections.Counter()
        self.times = []
        self.failure = None

    def options(self, ctx, cli, free):
        lab = cli[cli.index('-netdev')+1]
        require(lab == f'user,id=lab,restrict=on,hostfwd=tcp:127.0.0.1:{ctx.port}-:445',
                'isolated backend only')
        for label in ('offer','delivery'):
            name = self.base/label
            require(len(bytes(name))<108 and ',' not in str(name), 'private path')
            listener = socket.socket(socket.AF_UNIX)
            listener.bind(str(name))
            listener.listen(1)
            listener.settimeout(10)
            self.listeners.append((name, listener))
            cli.extend(['-chardev',f'socket,id={label},path={name}'])
        cli.extend(['-object','filter-redirector,id=peer,netdev=lab,queue=tx,outdev=offer,indev=delivery'])
        self.thread = threading.Thread(target=self.pump,daemon=True)
        self.thread.start()
        self.options0(ctx, cli, free)

    def pump(self):
        try:
            with self.listeners[0][1].accept()[0] as src, self.listeners[1][1].accept()[0] as dst:
                while header:=read(src,4):
                    length, = struct.unpack('!I', header)
                    require(14<=length<=1514,'virtual frame length')
                    packet = read(src,length)
                    require(len(packet)==length,'partial frame')
                    start=time.monotonic_ns()
                    dst.sendall(header+limit(packet, self.window, self.counts))
                    self.times.append(time.monotonic_ns()-start)
        except Exception as exc:
            self.failure = exc
            print('link failure',type(exc).__name__,str(exc),file=sys.stderr,flush=True)

    def close(self):
        for name, listener in self.listeners:
            listener.close()
            name.unlink()
        if hasattr(self,'thread'):
            self.thread.join(2)
            require(not self.thread.is_alive(), 'thread')
        if self.failure:
            raise self.failure


def run(plan, tag, base):
    case, = [r for r in plan['runs'] if r['id']==tag]
    win = case['advertised_B']
    probe.HERE = base
    os.environ['QK_TMPDIR'] = str(base)
    base.mkdir(mode=0o700,exist_ok=False)
    probe.configure_net(plan['mtu'])
    link = PrivateLink(base,win)
    link.options0 = probe.net_guest.options
    probe.net_guest.options = link.options
    try:
        probe.execute()
    finally:
        link.close()
    shape = json.loads((base/'result.json').read_text())['shape']
    require(shape['client_windows_B']=={str(win):shape['client_acks']} and
            shape['syn'][0]['raw_window']==win and link.counts['syn']==1 and
            link.counts['ack']==shape['client_acks'], 'PCAP after filter')
    v = sorted(link.times)
    report = dict(id=tag,advertised_B=win,source_kind='emulated',fit_allowed=False,
                  plan_sha256=PLAN,runner_sha256=probe.digest(Path(__file__).read_bytes()),
                  counters=link.counts,forwarded=len(v),host_filter_ns=dict(
                      median=v[len(v)//2],p95=v[(95*len(v)-1)//100],maximum=max(v)))
    (base/'link.json').write_text(json.dumps(report,indent=2,sort_keys=True)+'\n')
    print(report,flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('plan',type=Path)
    parser.add_argument('tag',choices='abcd')
    parser.add_argument('out',type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    signal.signal(signal.SIGTERM,probe.stop)
    signal.signal(signal.SIGALRM,probe.stop)
    signal.alarm(145)
    run(load(args.plan),args.tag,args.out.resolve())
