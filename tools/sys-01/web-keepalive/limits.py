"""Measure request limits under ARM user emulation on an isolated loopback."""
import json
import os
from pathlib import Path
import socket
import ssl
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor

import slots


def mem(pid):
    fields = {}
    for line in Path(f'/proc/{pid}/status').read_text().splitlines():
        key, _, val = line.partition(':')
        if key in ('VmRSS','VmHWM','RssAnon','RssFile'):
            fields[key] = int(val.split()[0])
    fields['fds'] = len(list(Path(f'/proc/{pid}/fd').iterdir()))
    return fields


def experiment(index):
    limit = (5,32,128)[index]
    port = 8843 + index
    conf = Path(f'limit{limit}.conf')
    text = Path('local.conf').read_text().replace('server.port = 8443',f'server.port = {port}')
    text = text.replace('server.max-keep-alive-requests = 5',f'server.max-keep-alive-requests = {limit}')
    conf.write_text(text+'\nserver.max-keep-alive-idle = 20\n')
    cmd = [os.environ['QEMU'], '-cpu', 'arm926', '-L', '.', 'usr/sbin/lighttpd',
           '-f', str(conf), '-m', str(Path('usr/lib/lighttpd').resolve())]
    subprocess.run(cmd+['-tt'], check=True, timeout=5)
    result = {}
    with subprocess.Popen(cmd+['-D']) as srv:
        clients = [slots.Client(port) for _ in range(9)]
        try:
            time.sleep(.5)
            memory = {'start':mem(srv.pid)}
            first=clients[0]
            for i in range(132):
                first.get(slots.TELE)
            events = list(first.events)
            result['new_tcp_at']=[i+1 for i,e in enumerate(events) if e['new_tcp']]
            result['tls_resumed']=sum(e['resumed'] is True for e in events)
            result['requests']=len(events)
            result['close_at']=[i+1 for i,e in enumerate(events) if e['close']]
            first.close()
            time.sleep(.2)
            memory['after_132']=mem(srv.pid)
            first.events.clear()
            with ThreadPoolExecutor(max_workers=8) as pool:
                tasks = [pool.submit(c.get,slots.TELE) for c in clients[:8]]
                for task in tasks:
                    task.result()
                memory['eight']=mem(srv.pid)
                tick=time.monotonic()
                ninth=pool.submit(clients[8].get,slots.OTHER)
                opened={}
                for sec in (1,15):
                    time.sleep(max(0,tick+sec-time.monotonic()))
                    opened[sec]=[i for i,c in enumerate(clients[:8]) if c.active()]
                    memory[f'second_{sec}']=mem(srv.pid)
                # Four ordinary consumers refresh at 15s, four remain idle.
                calls=[pool.submit(c.get,slots.TELE) for c in clients[:4]]
                for task in calls:
                    task.result()
                ninth.result(timeout=14)
                opened['after_ninth']=[i for i,c in enumerate(clients[:8]) if c.active()]
                memory['after_ninth']=mem(srv.pid)
                result.update(open_indices=opened, concurrent=[c.events for c in clients])
            for c in clients:
                c.close()
            time.sleep(.5)
            memory['closed']=mem(srv.pid)
            result['host_qemu_kib_and_fd_count']=memory
        finally:
            for c in clients:
                c.close()
            srv.terminate()
            srv.wait(timeout=4)
    return limit,result


if __name__ == '__main__':
    slots.need([x[1] for x in socket.if_nameindex()]==['lo'], 'isolated network required')
    slots.need(slots.sha('usr/sbin/lighttpd')=='4cfff76c5b639a36b73c002f2215ddd9ec814dfecb983293c7bfb8b8bd75cbf3','server')
    slots.CTX=ssl.create_default_context(cafile='cert.pem')
    slots.CTX.set_alpn_protocols(['http/1.1'])
    with ThreadPoolExecutor(max_workers=3) as pool:
        results=dict(pool.map(experiment,range(3)))
    print(json.dumps(dict(profiles=results, script=slots.sha(__file__),client=slots.sha('slots.py'),
                          server=slots.sha('usr/sbin/lighttpd')),indent=2))
