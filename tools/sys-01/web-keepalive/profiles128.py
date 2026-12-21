"""Run in the offline, loopback-only r5 fixture with slots.py."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
import os
import socket
import ssl
import subprocess
import time

import slots
from variant import render


NAMES = ('general-128', 'telemetry20-128', 'telemetry17-128')


def configuration(name, port):
    template = render(Path('lighttpd.conf').read_bytes(), name).decode()
    # Copy only the r5 scheduling directives into an isolated synthetic HTTPS origin.
    lines = template.splitlines()
    start = lines.index('server.max-connections = 8')
    end = lines.index('index-file.names = ("index.html")')
    common = lines[start:end]
    rule = '$HTTP["url"] == "/api/telemetry" {'
    field = lines[lines.index(rule)+1]
    if 'keep-alive-idle' in field:
        common.extend((rule,field,'}'))
    text = Path('local.conf').read_text()
    a = text.index('server.max-connections')
    b = text.index('ssl.engine')
    return (text[:a]+'\n'.join(common)+'\n'+text[b:]).replace('server.port = 8443',f'server.port = {port}')


def suite(index):
    port = 8843+index
    name = NAMES[index]
    f = Path(name+'.conf')
    f.write_text(configuration(name,port))
    cmd = [os.environ['QEMU'], '-cpu', 'arm926', '-L', '.', 'usr/sbin/lighttpd',
           '-f', str(f), '-m', str(Path('usr/lib/lighttpd').resolve())]
    subprocess.run(cmd+['-tt'], check=True, timeout=5)
    result = {}
    for case, paths in [('mixed', [slots.TELE, slots.OTHER]*4),
                        ('all_telemetry', [slots.TELE]*8)]:
        with subprocess.Popen(cmd+['-D']) as srv:
            clients = [slots.Client(port) for _ in range(9)]
            try:
                time.sleep(.5)
                slots.need(srv.poll() is None, 'server')
                for i, url in enumerate(paths):
                    clients[i].get(url)
                def live():
                    return [i for i in range(8) if clients[i].active()]
                seen = {0:live()}
                tick = time.monotonic()
                with ThreadPoolExecutor(max_workers=1) as pool:
                    ninth = pool.submit(clients[8].get,slots.OTHER)
                    for sec in (2, 10, 15):
                        time.sleep(max(0,tick+sec-time.monotonic()))
                        seen[sec] = live()
                    for i in seen[15]:
                        if i in (0,2,4,6):
                            clients[i].get(slots.TELE)
                    ninth.result(timeout=14)
                result[case] = dict(open_from_first_eight=seen,clients=[c.events for c in clients])
            finally:
                for c in clients:
                    c.close()
                srv.terminate()
                srv.wait(timeout=4)
    return name,result


if __name__ == '__main__':
    slots.need([x[1] for x in socket.if_nameindex()]==['lo'], 'isolated network required')
    binary='usr/sbin/lighttpd'
    slots.need(slots.sha(binary)=='4cfff76c5b639a36b73c002f2215ddd9ec814dfecb983293c7bfb8b8bd75cbf3','server')
    slots.CTX=ssl.create_default_context(cafile='cert.pem')
    slots.CTX.set_alpn_protocols(['http/1.1'])
    with ThreadPoolExecutor(max_workers=3) as pool:
        results = dict(pool.map(suite,range(3)))
    print(json.dumps(dict(profiles=results, script=slots.sha(__file__),
                          client=slots.sha('slots.py'), variant=slots.sha('variant.py'),
                          server=slots.sha(binary)),indent=2))
