"""Loopback-only concurrency experiment for the r5 ARM lighttpd binary."""
import hashlib
import http.client
import json
import os
from pathlib import Path
import socket
import ssl
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor

TELE = '/api/telemetry?workload=1'
OTHER = '/status.txt'
MODES = ('default', 'global20', 'telemetry20')


def need(check, message):
    if not check:
        raise ValueError(message)


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


class Client:
    def __init__(self, port):
        self.port = port
        self.sock = None
        self.events = []

    def get(self, path):
        fresh = self.sock is None
        t = time.monotonic()
        if fresh:
            self.sock = CTX.wrap_socket(socket.create_connection(('127.0.0.1', self.port), timeout=28),
                                        server_hostname='127.0.0.1')
        elapsed = round(1000*(time.monotonic()-t))
        self.sock.sendall(f'GET {path} HTTP/1.1\r\nHost: 127.0.0.1:{self.port}\r\n\r\n'.encode())
        reply = http.client.HTTPResponse(self.sock)
        reply.begin()
        need(reply.status == 200 and reply.read() == b'{}\n', 'payload')
        self.events.append(dict(route=path, new_tcp=fresh, tls=self.sock.version(),
                                resumed=self.sock.session_reused if fresh else None,
                                connect_tls_ms=elapsed, close=reply.will_close))
        if reply.will_close:
            self.close()

    def active(self):
        if self.sock is None:
            return False
        self.sock.setblocking(False)
        try:
            need(self.sock.recv(1)==b'', 'unexpected response data')
        except ssl.SSLWantReadError:
            self.sock.settimeout(28)
            return True
        self.close()
        return False

    def close(self):
        if self.sock is not None:
            self.sock.close()
            self.sock = None


def experiment(index):
    mode = MODES[index]
    port = 8843 + index
    conf = Path(mode+'.conf')
    text = Path('local.conf').read_text().replace('server.port = 8443',f'server.port = {port}')
    if index == 1:
        text += '\nserver.max-keep-alive-idle = 20\n'
    if index == 2:
        text += '\n$HTTP["url"] == "/api/telemetry" {\n    server.max-keep-alive-idle = 20\n}\n'
    conf.write_text(text)
    cmd = [os.environ['QEMU'], '-cpu', 'arm926', '-L', '.', 'usr/sbin/lighttpd',
           '-f', str(conf), '-m', str(Path('usr/lib/lighttpd').resolve())]
    subprocess.run(cmd+['-tt'], check=True, timeout=5)
    result = {}
    for test, paths in [('mixed', [TELE,OTHER]*4), ('all_telemetry',[TELE]*8)]:
        with subprocess.Popen(cmd+['-D']) as srv:
            clients = [Client(port) for _ in range(9)]
            try:
                time.sleep(.5)
                need(srv.poll() is None,'server')
                for i, path in enumerate(paths):
                    clients[i].get(path)
                tick = time.monotonic()
                def active():
                    return [i for i in range(8) if clients[i].active()]
                points = {'0':active()}
                with ThreadPoolExecutor(max_workers=1) as pool:
                    ninth = pool.submit(clients[8].get,OTHER)
                    for seconds in (2, 8, 15):
                        time.sleep(max(0,tick+seconds-time.monotonic()))
                        points[str(seconds)] = active()
                    # Preserve the contention test. Reuse an existing connection only.
                    if 0 in points['15']:
                        clients[0].get(TELE)
                    ninth.result(timeout=14)
                result[test] = dict(open_from_first_eight=points, clients=[c.events for c in clients])
            finally:
                for c in clients:
                    c.close()
                srv.terminate()
                srv.wait(timeout=4)
    return mode,result


if __name__ == '__main__':
    need([x[1] for x in socket.if_nameindex()]==['lo'], 'isolated network required')
    need(sha('usr/sbin/lighttpd')=='4cfff76c5b639a36b73c002f2215ddd9ec814dfecb983293c7bfb8b8bd75cbf3','server')
    CTX = ssl.create_default_context(cafile='cert.pem')
    CTX.set_alpn_protocols(['http/1.1'])
    with ThreadPoolExecutor(max_workers=3) as pool:
        results = dict(pool.map(experiment,range(3)))
    print(json.dumps(dict(profiles=results, script=sha(__file__), server=sha('usr/sbin/lighttpd'),
                          module=sha('usr/lib/lighttpd/mod_openssl.so')),indent=2))
