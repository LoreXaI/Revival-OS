"""Client workloads for the existing disposable data-write-services fixture."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import os
from pathlib import Path
import re
import runpy
import secrets
import subprocess
import sys
import json
import time
import uuid

HERE = Path(__file__).resolve().parent
LAB = HERE.parents[2] / "buildroot/full-system"
DATA = "/srv/revival/data"
TEMPLATE = "/etc/revival/smb-read-only.conf"
SERVER = "revival-smb-read-write"
STOCK = 8388608


def require(ok, what):
    if not ok:
        raise ValueError(what)


def fixture(seed, size):
    suffix = f"QK01-{seed:010d}\n".encode()
    return bytes(size-len(suffix)) + suffix


def negotiate(port, cap):
    # Same independent negotiation as the historical ARM926 screen.
    from smbprotocol.connection import Connection, Dialects
    conn = Connection(uuid.uuid4(), "127.0.0.1", port=port, require_signing=True)
    try:
        conn.connect(timeout=12)
        require(conn.dialect == Dialects.SMB_3_1_1 and conn.supports_encryption and
                conn.supports_multi_credit and conn.server_security_mode & 2, "SMB negotiation")
        require(conn.max_read_size == cap and conn.max_write_size == STOCK, "SMB limits")
        return conn.max_read_size
    finally:
        conn.disconnect()


# The NFS generator is local to the guest. Tick accounting includes waited children.
NFS_JOB = r"""set -eu
ticks() { awk '{print $14+$15+$16+$17}' /proc/$$/stat; }
ticks >/run/qk.t0
awk '/lo:/ {print $2,$10}' /proc/net/dev >/run/qk.lo0
cat /proc/uptime >/run/qk.start
echo ready >/run/qk.ready
src=/run/qk.data
dst=/run/client/qk/nfs
dd if=$src of=$dst bs=65536 2>/run/qk.nfsdd
sync
: >/run/qk.return
i=0
while test $i -lt "$1"; do
    dd if=$dst bs=1048576 skip=$i count=1 >>/run/qk.return 2>>/run/qk.nfsdd
    i=$((i+1))
    if test "$2" = limited && test $i -lt "$1"; then sleep 0.125; fi
done
cmp $src /run/qk.return
cmp $src /srv/revival/data/qk/nfs
cat /proc/uptime >/run/qk.end
awk '/lo:/ {print $2,$10}' /proc/net/dev >/run/qk.lo1
ticks >/run/qk.t1
echo good >/run/qk.ok
"""


class Services:
    def __init__(self, scenario):
        self.plan = scenario
        self.host = scenario.get("network") == "host"
        self.cap = None
        self.started = self.nfs = False

    def setup(self, ctx):
        self.old = runpy.run_path(str(LAB / "test-data-write-services-qemu.py"))
        self.auth = ctx.work / "qk.auth"
        sh = ctx.sh
        sh(f"revival-accounts --initial-web-admin && mkdir {DATA}/qk && "
           f"chown revival:revival {DATA} {DATA}/qk && chmod 0755 {DATA} {DATA}/qk && "
           f"cp {TEMPLATE} /run/qk.template")
        token = secrets.token_hex(20)
        console = ctx.guest
        old = console.logfile_read
        # DumpGuard only retains a bounded error sentinel and never logs text.
        if not hasattr(ctx, "guard"):
            console.logfile_read = None
        try:
            console.sendline("revival-smb-read-only provision && printf '\\nQK_PROVISIONED\\n'")
            console.expect_exact("New SMB password:")
            console.sendline(token)
            console.expect_exact("Retype new SMB password:")
            console.sendline(token)
            console.expect(r"\r*\nQK_PROVISIONED\r*\n", timeout=20)
        except Exception:
            raise RuntimeError("guest provisioning failed") from None
        finally:
            console.logfile_read = old
        self.auth.touch(mode=0o600, exist_ok=False)
        self.auth.write_text(f"username=revival\npassword={token}\n", encoding="ascii")
        peer = "10.0.2.2" if self.host else "10.0.2.15"
        sh("revival-smb-read-write enable && revival-smb-read-only enable && umask 077 && "
           f"printf '{peer}\\n' >/var/lib/revival-state/nfs-write-client && "
           "chmod 600 /var/lib/revival-state/nfs-write-client")
        if self.host:
            from net_guest import start_nfs
            start_nfs(ctx)
            self.nfs = True
        elif any(case["nfs"] != "off" for case in self.plan["services"]):
            self.old["fixtures"]["put_text"](console, "/run/qk.nfs", NFS_JOB)
            sh("revival-nfs-read-write start && revival-nfs-read-write status && "
               "mkdir /run/client && " + self.old["NFS_MOUNT"])
            sh("grep ' /run/client ' /proc/mounts | grep 'vers=3' | grep 'proto=tcp' && "
               "grep -q 'lo:' /proc/net/dev")
            self.nfs = True
        if "recheck" in self.plan:
            from guest import recheck
            recheck.prepare(ctx)
        self.started = True

    def stop_smb(self, sh):
        if self.cap:
            sh(f"{SERVER} config-stop && ! pidof smbd")
            if self.cap != STOCK:
                sh(f"umount {TEMPLATE} && cmp {TEMPLATE} /run/qk.template")
            self.cap = None

    def smb(self, ctx, cap):
        sh = ctx.sh
        if cap != self.cap:
            self.stop_smb(sh)
            if cap != STOCK:
                sh(f"sed '/^\\[global\\]$/a\\    smb2 max read = {cap}' /run/qk.template "
                   f">/run/qk.variant && mount --bind /run/qk.variant {TEMPLATE}")
            sh(f"{SERVER} start && {SERVER} status")
            self.cap = cap
        sh("grep -Fx software /run/revival-smb/backend && "
           "test \"$(readlink /proc/$(cat /run/revival-smb/managed.pid)/exe)\" = /usr/sbin/smbd && "
           "grep -q 'server smb encrypt = required' /run/revival-smb/smb-read-only.conf")
        result = sh("pid=$(cat /run/revival-smb/managed.pid) && "
                    "lib=$(awk '$6 ~ /libgnutls.so/ {print $6; exit}' /proc/$pid/maps) && "
                    "test -n \"$lib\" && sha256sum /usr/sbin/smbd \"$lib\" /run/revival-smb/smb-read-only.conf")
        hashes = re.findall(r"(?m)^([a-f0-9]{64})  /", result)
        require(len(hashes) == 3, "guest smbd identity")
        return dict(zip(["smbd", "gnutls", "effective_config"], hashes))

    def case(self, ctx, job):
        if not self.host or job["nfs"] == "off":
            return self.transfer(ctx, job)
        with ThreadPoolExecutor(max_workers=1) as pool:
            return self.transfer(ctx, job, pool)

    def transfer(self, ctx, job, pool=None):
        cap, nfs = job["smb_read_B"], job["nfs"]
        data = fixture(self.plan["seed"], job["bytes"])
        require(hashlib.sha256(data).hexdigest() == job["sha256"], "fixture")
        sh = ctx.sh
        obs = {"provider": "software" if cap else None, "clock": "host_monotonic_ns"}
        negotiated = None
        if cap:
            obs["guest_sha256"] = self.smb(ctx, cap)
            negotiated = negotiate(ctx.port, cap)
            obs["SMB"] = "3.1.1 encrypted, host loopback -> restricted usernet -> 8139cp"
            sh(f"rm -f {DATA}/qk/smb && test ! -e {DATA}/qk/smb")
            src = ctx.work / "qk.upload"
            src.write_bytes(data)
            dst = ctx.work / "qk.download"
            dst.unlink(missing_ok=True)
        if pool:
            sh(f"rm -f {DATA}/qk/nfs && test ! -e {DATA}/qk/nfs")
            opened, release = (ctx.work / ("nfs-" + job["id"] + ext) for ext in (".ready", ".go"))
        elif nfs != "off":
            blocks, remainder = divmod(len(data)-16, 65536)
            require(remainder == 0, "aligned fixture prefix")
            sh(f"rm -f {DATA}/qk/nfs && dd if=/dev/zero of=/run/qk.data bs=65536 count={blocks} && "
               f"printf 'QK01-{self.plan['seed']:010d}\\n' >>/run/qk.data && "
               f"sha256sum /run/qk.data | grep '^{job['sha256']}' && "
               "rm -f /run/qk.ready /run/qk.ok")
        future = None

        def launch_nfs():
            nonlocal future
            obs["nfs_submit_ns"] = time.monotonic_ns()
            if pool:
                import host_nfs
                future = pool.submit(host_nfs.transfer, ctx.mount_port, ctx.nfs_port, data, nfs,
                                     self.plan["timeout_s"], opened, release)
                while not opened.is_file():
                    if future.done():
                        future.result()
                        raise RuntimeError("NFS exited before barrier")
                    time.sleep(.002)
                if "recheck" in self.plan:
                    from guest import recheck
                    recheck.start(ctx)
                release.touch(exist_ok=False)
                return
            sh(f"sh /run/qk.nfs {(len(data)+1048575)//1048576} {nfs} >/run/qk.log 2>&1 & qkpid=$!; "
               "while ! test -s /run/qk.ready; do kill -0 $qkpid || break; sleep .01; done; "
               "test -s /run/qk.ready", timeout=10)
        if cap:
            obs["smb_submit_ns"] = time.monotonic_ns()
            client = [ctx.paths["smbclient"], "-s", "/dev/null", "//127.0.0.1/data",
                      "-p", str(ctx.port), "-A", self.auth, "--client-protection=encrypt",
                      "-c", "put qk.upload qk/smb"]
            result = subprocess.run(client, cwd=ctx.work, capture_output=True, timeout=self.plan["timeout_s"])
            require(result.returncode == 0, "SMB PUT")
            # Start both readers with an open, authenticated SMB handle.
            ready = ctx.work / "qk.open"
            ready.unlink(missing_ok=True)
            (ctx.work/"qk.reading").unlink(missing_ok=True)
            with subprocess.Popen([sys.executable, "-B", __file__, str(ctx.port), str(cap)],
                                  cwd=ctx.work, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE) as get:
                try:
                    deadline = time.monotonic()+self.plan["timeout_s"]
                    while not ready.exists() and get.poll() is None:
                        if time.monotonic() > deadline:
                            raise TimeoutError("SMB open")
                        time.sleep(.01)
                    if ready.exists() and nfs != "off":
                        launch_nfs()
                    if ready.exists():
                        get.stdin.write(b"G")
                        get.stdin.flush()
                        if nfs != "off" and not pool:
                            # Bracket a guest observation. Never subtract clocks.
                            while not (ctx.work/"qk.reading").exists() and get.poll() is None:
                                if time.monotonic() > deadline:
                                    raise TimeoutError("SMB reader release")
                                time.sleep(.002)
                            lo = time.monotonic_ns()
                            now = sh("cat /proc/uptime")
                            obs["mixed_sample"] = dict(lo_ns=lo, hi_ns=time.monotonic_ns(),
                                at_guest_s=re.search(r"(?m)^(\d+\.\d+) ", now)[1])
                    out, _ = get.communicate(timeout=self.plan["timeout_s"])
                    require(get.returncode == 0, "SMB GET failed")
                    obs["get"] = json.loads(out)
                finally:
                    if get.poll() is None:
                        get.kill()
                        get.wait()
            obs["smb_complete_ns"] = time.monotonic_ns()
            require(result.returncode == 0 and dst.is_file() and dst.read_bytes() == data, "SMB transfer")
            sh(f"sha256sum {DATA}/qk/smb | grep '^{job['sha256']}'")
        elif nfs != "off":
            launch_nfs()
        if pool:
            info = future.result()
            obs.update(nfs_join_ns=time.monotonic_ns(), nfs_clock="host_monotonic_ns",
                       nfs_protocol="NFSv3 TCP host usernet", nfs_host=info)
            if "recheck" in self.plan:
                from guest import recheck
                obs["recheck"] = recheck.stop(ctx)
            sh(f"sha256sum {DATA}/qk/nfs | grep '^{job['sha256']}'")
            if cap:
                obs["overlap_observed"] = (max(info["read_start_ns"], obs["get"]["start_ns"]) <
                                           min(info["read_end_ns"], obs["get"]["end_ns"]))
                require(obs["overlap_observed"], "no host reader overlap")
        elif nfs != "off":
            reply = sh("wait $qkpid && grep -Fx good /run/qk.ok && "
                       "printf 'QK_NFS %s %s %s %s %s %s %s %s\\n' $(cat /run/qk.t0 /run/qk.t1) "
                       "$(awk '{print $1}' /run/qk.start /run/qk.end) $(cat /run/qk.lo0 /run/qk.lo1)",
                       timeout=self.plan["timeout_s"])
            obs["nfs_join_ns"] = time.monotonic_ns()
            m = re.search(r"(?m)^QK_NFS (\d+) (\d+) ([\d.]+) ([\d.]+) (\d+) (\d+) (\d+) (\d+)", reply)
            require(m and int(m[2]) >= int(m[1]), "NFS accounting")
            obs.update(nfs_generator_ticks=int(m[2])-int(m[1]), nfs_clock="guest_uptime_10ms",
                       nfs_start_s=m[3], nfs_end_s=m[4], nfs_protocol="NFSv3 TCP guest lo",
                       nfs_pause_ms=125 if nfs == "limited" else 0)
            obs["loopback_delta_B"] = [int(m[7])-int(m[5]), int(m[8])-int(m[6])]
            require(min(obs["loopback_delta_B"]) > 0, "loopback not observed")
            if cap:
                obs["nfs_started_with_open_smb"] = True
                p = obs["mixed_sample"]
                obs["overlap_observed"] = (
                    obs["get"]["start_ns"] <= p["lo_ns"] <= p["hi_ns"] <= obs["get"]["end_ns"]
                    and float(m[3]) < float(p["at_guest_s"]) < float(m[4]))
        volume = len(data)*(int(bool(cap)) + int(nfs != "off"))
        return dict(job, read_B=volume, write_B=volume, negotiated_B=negotiated,
                    verified=True, observations=obs)

    def __call__(self, ctx, phase):
        tasks = [case for case in self.plan["services"] if case["phase"] == phase]
        if tasks and not self.started:
            self.setup(ctx)
        if "network" in self.plan:
            from net_guest import measure
            rows = [measure(ctx, task, self.case) for task in tasks]
        else:
            rows = [self.case(ctx, task) for task in tasks]
        if phase == "done" and self.started:
            self.stop_smb(ctx.sh)
            if self.host:
                from net_guest import HOST_SERVER
                ctx.sh(f"sh {HOST_SERVER} stop")
            elif self.nfs:
                ctx.sh("umount /run/client && revival-nfs-read-write stop")
            ctx.sh(f"cmp {TEMPLATE} /run/qk.template && sync")
            self.auth.unlink()
        return rows


if __name__ == "__main__":
    # Read in a bounded child so a stalled peer cannot stall the bench.
    import smbclient
    port, cap = map(int, sys.argv[1:])
    token = Path("qk.auth").read_text().split("password=")[1].strip()
    session = smbclient.register_session("127.0.0.1", username="revival", password=token,
                                         port=port, encrypt=True, connection_timeout=12)
    require(session.connection.max_read_size == cap and session.encrypt_data, "SMB client identity")
    total = Path("qk.upload").stat().st_size
    sizes, requests = [], []
    with smbclient.open_file(r"\\127.0.0.1\data\qk\smb", mode="rb", buffering=0, port=port) as src:
        require(src.fd.end_of_file == total, "remote length")
        connection = src.fd.connection
        connection.echo(sid=session.session_id, credit_request=130, timeout=12)
        Path("qk.open").touch(exist_ok=False)
        require(os.read(0, 1) == b"G", "missing reader release")
        begin = time.monotonic_ns()
        Path("qk.reading").touch()
        with Path("qk.download").open("xb") as dst:
            while dst.tell() < total-16:
                n = min(cap, total-16-dst.tell())
                part = src.fd.read(dst.tell(), n)
                require(len(part) == n, "unexpected short read")
                requests.append(n)
                sizes.append(len(part))
                dst.write(part)
            tail = src.fd.read(total-16, 4096)
            end = time.monotonic_ns()
            require(len(tail) == 16, "short READ")
            dst.write(tail)
    print(json.dumps(dict(limit_B=cap, requests_B=requests, chunks_B=sizes, start_ns=begin,
                          end_ns=end, short_request_B=4096, short_response_B=len(tail))))
