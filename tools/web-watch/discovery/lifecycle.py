# SPDX-License-Identifier: GPL-3.0-or-later
"""BusyBox dispatch with daemon controls/cards replaced by harmless fixtures."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json,subprocess,sys
from qualify import SOURCE,HERE,ADDR,ROW,fixture,program

def run(qemu,sysroot):
    source=(SOURCE/'buildroot/full-system/discovery/revival-discovery').read_text()
    functions=source[source.index('publish_service()'):source.index('if [ "$action" = stop ]')]
    dispatch=source[source.index('changed=0\n'):]
    stub="""
set -eu
runtime=./run
smb_service=./run/services/smb.service
https_service=./run/services/https.service
wsdd=wsdd2
avahi=avahi
config=config
interface=eth0
host=lab
address_hex=0F02000A
process_pid() { test -f "$runtime/$1.live" || return 1; printf '42\\n'; }
fake_daemon() { printf 'start\\n'; touch "$runtime/wsdd2.live"; }
fake_signal() { printf 'reload\\n'; }
stop() { if test -f "$runtime/$1.live"; then printf 'stop\\n'; rm "$runtime/$1.live"; fi; }
https_port() { test -f "$runtime/web.live" || return 1; printf '1445\\n'; }
"""
    dispatch=dispatch.replace('start-stop-daemon ','fake_daemon ').replace('kill -HUP ','fake_signal -HUP ').replace('chown avahi:avahi ',': ')
    assert all(phrase not in functions+dispatch for phrase in ('kill ','start-stop-daemon ','chown ',' /proc',' /run'))
    cases={
        'reference':program().split('smb_listening\n')[0],
        'host':'smb_listening() { '+str(HERE/'discovery-smb-listening.host.fixture')+' "$address_hex"; }',
        'arm':'smb_listening() { "'+qemu+'" -cpu arm926 -L "'+sysroot+'" "'+str(HERE/'discovery-smb-listening.arm.fixture')+'" "$address_hex"; }'
    }
    states=[
        ('publish', ROW, True, True, 'start reload'),
        ('steady',ROW,True,True,''),
        ('missing_owner',ROW.replace('12345','12346'),True,False,'stop reload'),
        ('recover',ROW,True,True,'start reload'),
        ('web_down',ROW,False,True,'reload'),
        ('port_changed',ROW.replace('01BD','05A5'),False,False,'stop reload'),
        ('web_only',ROW.replace('01BD','05A5'),True,False,'reload'),
        ('both_again',ROW,True,True,'start reload'),
        ('restart_wsdd',ROW,True,True,'start')
    ]
    outputs={}
    for name,check in cases.items():
        with TemporaryDirectory(dir=HERE) as tmp:
            root=Path(tmp);fixture(root,'s1')
            runtime=root/'run';services=runtime/'services'
            services.mkdir();(runtime/'avahi.live').touch()
            (root/'dispatch.sh').write_text(stub+'\n'+check+'\n'+functions+dispatch)
            outputs[name]=[]
            for case,row,web,smb,action in states:
                (root/'proc/net/tcp').write_text(row)
                if web:(runtime/'web.live').touch()
                else:(runtime/'web.live').unlink(missing_ok=True)
                if case=='restart_wsdd':(runtime/'wsdd2.live').unlink()
                result=subprocess.run(['busybox','sh','dispatch.sh',ADDR],cwd=root,capture_output=True,env={'LC_ALL':'C','PATH':'/usr/bin:/bin'},timeout=5,check=False)
                assert result.returncode==0,(name,case,result.stderr)
                assert ' '.join(result.stdout.decode().split())==action,(name,case,result)
                assert (services/'smb.service').exists()==(runtime/'wsdd2.live').exists()==smb
                assert (services/'https.service').exists()==web
                outputs[name].append(case)
    print(json.dumps(outputs,sort_keys=True,indent=2))

if __name__=='__main__':run(*sys.argv[1:])
