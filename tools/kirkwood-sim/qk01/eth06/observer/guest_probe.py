# SPDX-License-Identifier: GPL-3.0-or-later
"""QK-01 ARM926 guest only. Three instrument fragments, no physical admission."""
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import subprocess as sp
import sys
import time
from concurrent.futures import ThreadPoolExecutor

sys.path[:0] = [str(Path.cwd()), str(Path.cwd().parent)]
import guest
import inputs
import net_guest
import services
from services import require
import smbclient
from smbprotocol.connection import Dialects
from smbprotocol.transport import Tcp

HERE = Path(__file__).resolve().parent
LAB = Path(os.environ["LAB"])
P1 = Path(os.environ["P1"])
ARMS = ("ash", "local", "relay", "relay", "local", "ash")
PLAN = dict(seed=17, network="local", services=[], storage=dict(geometry="raid1",
            member_mib=128, member_mib_s=64, direct_mib=1, probe=False, check=False))
PINS = {"smbd": "320d0384a177378d55b8ea92d7e2d2c347fcb43033153ddf467ae0119146c5c6",
        "tx.so": "8e979efb867a6430eae6d8446d8d56a198b241b48f587e336779e18721b49bbb",
        "gnutls": "6da01d2a6bac1c2646c1d00fa6007a8ea883f51b7c3cd4ddab22b42ce6b449e4"}
MiB = 1 << 20
now = time.monotonic_ns
sha = inputs.sha


def attach(ctx, cli, free):
    # Only the sealed public executable, its plugin and the synthetic sampler.
    root = ctx.work/"extra"
    root.mkdir()
    for name, src in (("smbd", "/usr/libexec/revival/samba-s1/smbd"),
                      ("tx.so", "/usr/lib/revival/samba-s1/tx.so")):
        dest = root/name
        dest.write_bytes(sp.check_output(["debugfs", "-R", "cat "+src, P1], stderr=sp.DEVNULL))
        require(sha(dest) == PINS[name], name)
        dest.chmod(0o755)
    sp.run([os.environ["CC"], "-O2", "-static", "-Wall", "-Wextra", "-Werror",
            "-std=c11", HERE/"sample.c", "-o", root/"sample"], check=True)
    (root/"sample.sh").write_bytes((HERE/"sample.sh").read_bytes())
    attach.hashes = {x.name:sha(x) for x in root.iterdir()}
    disk = ctx.work/"extra.ext4"
    sp.run(["mkfs.ext4","-q","-F","-d",root,disk,"16M"],check=True)
    require("restrict=on,hostfwd=tcp:127.0.0.1:" in cli[cli.index("-netdev")+1],"not local")
    cli.extend(["-drive", f"file={disk},if=scsi,index=4,format=raw,readonly=on"])


def request(ctx, arm, msg):
    con = ctx.guest
    con.sendline(msg)
    con.expect(r"\r*\nOBS ([^\r\n]+)\r*\n", timeout=5)
    line = con.match.group(1)
    if arm == "relay":
        return line == ("50," + ("idle,"*11+"1" if msg == "H" else ""))
    require(line in ("OK","FAIL"), "bad local reply")
    return line == "OK"


def enter(ctx, arm):
    command = "/bin/sh /run/extra/sample.sh" if arm=="ash" else "/run/extra/sample "+arm
    ctx.guest.sendline(command+" && echo OBS_DONE || echo OBS_ERROR")


def leave(ctx):
    ctx.guest.sendline("Q")
    ctx.guest.expect(r"\r*\nOBS_DONE\r*\n", timeout=5)


def exercise(ctx, stage):
    sh = ctx.sh
    sh("mkdir /run/extra && mount -t ext4 -o ro,noload /dev/sdd /run/extra")
    sh("cp -a /usr/lib/revival /run/overlay && mkdir /run/overlay/samba-s1 && "
       "cp /run/extra/tx.so /run/overlay/samba-s1/ && mount --bind /run/overlay /usr/lib/revival && "
       "mount --bind /run/extra/smbd /usr/sbin/smbd && smbd -V")
    s = services.Services(PLAN)
    s.setup(ctx)
    hashes = s.smb(ctx,services.STOCK)
    require(all(hashes[k]==PINS[k] for k in ("smbd","gnutls")), "S1 userspace")
    sh("grep -q samba-s1/tx.so /proc/$(cat /run/revival-smb/managed.pid)/maps && "
       r"! grep -q 'mv-ecb-aes\|mv-cbc-aes' /proc/crypto")
    sh("mkdir /run/fdtest && cd /run/fdtest && mkdir fd && "
       "for n in 00 01 02 03 04 05 06 07 08 09 10 11 12 13 14; do ln -s 'pipe:[8]' fd/$n; done && "
       "ln -s 'socket:[1234]' fd/15 && echo 50 >f0 && "
       "for i in 1 2 3 4 5 6 7 8 9 10 11; do echo idle >f$i; done && echo active >f5")
    for arm in ARMS[:3]:
        enter(ctx,arm)
        require(not request(ctx,arm,"H"),"injected change missed")
        leave(ctx)
    sh("echo idle >f5")
    size = exercise.block
    sizes = [size]*6+[size//8]
    content = hashlib.shake_256(b"ETH06-sampler-v1").digest(sum(sizes))
    with (ctx.work/"qk.auth").open() as key:
        pw = key.read().split("password=")[1].strip()
        session = smbclient.register_session("127.0.0.1",username="revival",
                password=pw,port=ctx.port,
                encrypt=True,connection_timeout=20)
    conn = session.connection
    require(session.encrypt_data and conn.dialect==Dialects.SMB_3_1_1 and
            conn.max_read_size==8*MiB and conn.server_security_mode & 2,"SMB negotiation")
    path = r"\\127.0.0.1\data\qk\smb"
    print("S1 userspace, validation and session OK",flush=True)
    # Use a tmpfs inside the disposable guest. No real share or disk.
    sh("mount -t tmpfs -o size=60m tmpfs /srv/revival/data/qk && "
       "chown revival:revival /srv/revival/data/qk")
    with smbclient.open_file(path,mode="wb",buffering=0,port=ctx.port) as dst:
        for i in range(0,len(content),262144):
            part = content[i:i+262144]
            require(dst.write(part)==len(part),"upload")
    recv = Tcp.recv
    frames = []
    def observe(self,timeout):
        data=recv(self,timeout)
        if data:
            frames.append((data[:4]==b"\xfdSMB",len(data)))
        return data
    print("fixture OK",flush=True)
    def get():
        offset = 0
        for n in sizes:
            start=len(frames)
            data = src.fd.read(offset,n)
            completed.append(now()-t0)
            require(data==content[offset:offset+n],"data integrity")
            reply=frames[start:]
            interim.append([length for enc,length in reply[:-1]])
            require(reply and reply[-1]==(True,n+132) and
                    reply[:-1] in ([],[(True,125)]),"encrypted READ")
            offset += n
        return completed
    out=[]
    try:
        Tcp.recv=observe
        with smbclient.open_file(path,mode="rb",buffering=0,port=ctx.port) as src, ThreadPoolExecutor(1) as pool:
            for arm,target in getattr(exercise,'slots',[(a,None) for a in ARMS]):
                conn.echo(sid=session.session_id,credit_request=130,timeout=12)
                enter(ctx,arm)
                require(request(ctx,arm,"H") and request(ctx,arm,"I"),"pre")
                interim=[]
                t0=now()
                completed=[]
                if target:
                    completed,samples=exercise.schedule(ctx,pool,get,arm,(arm,target),completed,t0)
                else:
                    work=pool.submit(get)
                    samples=[]
                    while not work.done():
                        before=now()-t0
                        msg="I" if len(samples)%4 else "H"
                        require(request(ctx,arm,msg),"active")
                        samples.append([msg,before,now()-t0])
                        delay=1-(now()-t0-before)/1e9
                        if delay>0:
                            try:
                                work.result(timeout=delay)
                            except TimeoutError:
                                pass
                    completed=work.result()
                require(samples and samples[0][1]<completed[-1] and request(ctx,arm,"H"),"coverage")
                leave(ctx)
                out.append(dict(arm=arm,**({'after_read':target} if target else {}),host_completion_ns=completed,samples=samples,encrypted_interim_B=interim))
                print(arm,completed[-1],len(samples),flush=True)
    finally:
        Tcp.recv=recv
        smbclient.reset_connection_cache()
    s.stop_smb(sh)
    s.auth.unlink()
    sh("cd / && umount /srv/revival/data/qk && umount /usr/sbin/smbd && "
       "umount /usr/lib/revival && umount /run/extra && sync")
    exercise.info=dict(payload_sha256=hashlib.sha256(content).hexdigest(),
                       reads=sizes, guest_userspace=hashes, encrypted=True, aes_marvell=False)
    return out


if __name__=="__main__":
    os.umask(0o077)
    signal.signal(signal.SIGALRM,lambda *_:sys.exit("guest timeout"))
    signal.alarm(540)
    dst=Path(sys.argv[1]).resolve()
    exercise.block=int(sys.argv[2])
    require(exercise.block in (131072,1048576,8388608),"size")
    dst.mkdir(mode=0o700)
    require("," not in str(dst),"temporary path")
    os.environ["QK_TMPDIR"]=str(dst)
    paths, checked = inputs.check(LAB)
    require(sha(P1)=="6a9f0aadd4c1ed30c0a9de9a3bcce8a3084ac2e90ab296bca440abb377db8b1e","p1")
    net_guest.options=attach
    net_guest.finalize=lambda ctx, rows: {"scope":"restricted loopback"}
    result=guest.acquire(paths,PLAN,exercise)
    g=result["guest"]
    require(checked==inputs.check(LAB)[1] and g["closed"] and g["inputs_unchanged"]
            and result["storage"]["released"],"cleanup")
    summary=dict(schema="eth06-observer-guest-v1",fit_allowed=False,physical=False,
                 equivalent_to_live=False,closed=True,images=g["sha256"],cpu=g["cpu"],
                 added_files=attach.hashes,service=exercise.info,cases=result["services"])
    (dst/"summary.json").write_text(json.dumps(summary,indent=2,sort_keys=True)+"\n")
