#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Test the real post-start loop and teardown, replacing every service.
The fixture forks only its own sleep and shell helpers, with a private FD7.
"""
import argparse
import ipaddress
import json
import os
from pathlib import Path
import signal
import subprocess as sp
import tempfile

HERE = Path(__file__).resolve().parent
IP = ipaddress.IPv4Address(bytes((192,168,75,11)))
NETWORK = ipaddress.IPv4Network((IP,24), strict=False)

PRELUDE = '''set -efu
exec 7>worker.lock
umask 077
run=run observer=store settings=./settings tls=./tls watch=./watch
child= watcher= stage= native_bundle=
device=eth0 address=@IP@ network=@NET@ port=8443 bind=auto
lease="$device $address $network" effective="$port $bind"
tls_digest=digest alias=lab.local label=lab uid=1002
web_current_lan() { echo lease >> log; echo "$lease"; }
listener_ready() { echo ready >> log; return 0; }
report() { echo "$1" >> log; }
sleep() { echo "sleep$1" >> log; touch run/stop; }
case "$SCENARIO" in
    trial) touch run/listener-trial ;;
    tls-trial) touch run/tls-trial ;;
    pending) touch run/tls-candidate.pem ;;
    imported) native_bundle=imported ;;
    rejected) touch store/native-bundle.pem ;;
    absent) watch=./absent ;;
esac
'''
WATCH = '''#!/bin/sh
set -eu
[ "$#" = 10 ] && [ "$2 $3 $4 $5 $6 $7 $8 $9" = "eth0 @IP@ @NET@ lab 8443 auto lab.local digest" ] &&
    [ "$1" = "$(cat pid)" ] && [ "${10}" = 1002 ] &&
    [ -s run/endpoint ] && [ -s run/tls-active ] &&
    [ ! -e /proc/self/fd/7 ] || exit 98
echo watch >> log
case "$SCENARIO" in
    retry|changed|retry75)
        if [ ! -e retried ]; then touch retried; exit 75; fi ;;
    bootstrap) exit 74 ;;
    crash) exit 1 ;;
    term) trap 'echo reaped >> log; exit 0' TERM
          kill -TERM "$PPID"
          while :; do :; done ;;
    gone) kill -TERM "$1"; exit 3 ;;
esac
touch run/stop
exit 0
'''
TLS = '''#!/bin/sh
echo "$1" >> log
if [ "$1" = effective ]; then echo device path digest; exit 0; fi
if [ -e retried ]; then
    case "$SCENARIO" in
        changed) echo "8444 auto digest"; exit 0 ;;
        retry75) exit 75 ;;
    esac
fi
echo "8443 auto digest"
'''
SETTINGS = '''#!/bin/sh
echo settings >> log
echo 8443 auto
'''

def one(shell, scenario, expected, script):
    with tempfile.TemporaryDirectory() as name:
        d=Path(name)
        for obj in ("store","run"):
            (d/obj).mkdir()
        for filename, body in (("loop",script),("tls",TLS),("settings",SETTINGS),("watch",WATCH)):
            (d/filename).write_text(body.replace("@IP@",str(IP)).replace("@NET@",str(NETWORK)))
            (d/filename).chmod(0o700)
        (d/"hostname").write_text("lab\n")
        p=sp.Popen([*shell, "./loop"], env=dict(PATH="/usr/bin:/bin", SCENARIO=scenario),
                   cwd=d, start_new_session=True, stdin=sp.DEVNULL,
                   stdout=sp.PIPE, stderr=sp.PIPE)
        try:
            stdout, stderr=p.communicate(timeout=4)
        except sp.TimeoutExpired:
            os.killpg(p.pid,signal.SIGKILL)
            p.communicate()
            raise
        assert p.returncode==0 and not stdout, (p.returncode,stdout,stderr)
        log=(d/"log").read_text().splitlines()
        assert log == expected.split(),(scenario,log,expected,stderr)
        assert not any((d/"run"/f).exists() for f in ("endpoint","tls-active"))
        return log

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--busybox",type=Path)
    args=parser.parse_args()
    if not __debug__:
        parser.error("keep assertions enabled")
    shell=[str(args.busybox.resolve()),"sh"] if args.busybox else ["/bin/sh"]
    original=(HERE/"revival-observer-auto").read_text()
    traps=original[original.index("detach() {"):original.index("auto_identity() {")]
    loop=original[original.index("    elapsed=0\n"):original.index("\n    detach\n    report")]
    assert loop.count("/proc/sys/kernel/hostname")==1
    script=PRELUDE+traps+"""command sleep 30 7>&- &
child=$!
echo "$child" > pid
"""+loop.replace("/proc/sys/kernel/hostname","hostname")+"\ndetach\n"
    base="lease observer-cycle ready running"
    trials={key:"sleep2" for key in ("trial","tls-trial","pending","imported","rejected","absent")}
    trials.update(stable="watch", bootstrap="watch sleep2", crash="watch sleep2",
                  retry="watch lease observer-cycle watch",
                  changed="watch lease observer-cycle",
                  retry75="watch lease observer-cycle settings effective watch",
                  term="watch reaped",gone="watch")
    results={key:one(shell,key,base+" "+log,script) for key,log in trials.items()}
    print(json.dumps({"total":len(results),"calls":results},sort_keys=True))

if __name__=="__main__":
    main()
