"""Optional QK-01 NIC probe. Private, short-lived PCAP, no console transcript."""
import hashlib
import re
import time

MAC = "52:54:00:12:34:56"
PORTS = {445: "smb", 2049: "nfs", 20048: "mount"}
HOST_CLIENT = "host loopback restricted guest TCP v3"
HOST_SERVER = "/run/revival-nfs-read-write"


class DumpGuard:
    """Keep enough tail to catch errors even across pexpect buffers."""
    tail = ""
    failed = False

    def write(self, text):
        text = self.tail + text
        self.failed |= "network dump write error" in text
        self.tail = text[-32:]

    def flush(self):
        pass


def options(ctx, cli, free):
    ctx.pcap = ctx.work / "nic.pcap"
    if "," in str(ctx.pcap):
        raise ValueError("use a work path without commas")
    ctx.guard = DumpGuard()
    if ctx.scenario["network"] == "host":
        ports = {ctx.port}
        for name, target in (("mount_port", 20048), ("nfs_port", 2049)):
            port = free()
            if port in ports:
                raise RuntimeError("overlapping usernet ports")
            ports.add(port)
            setattr(ctx, name, port)
            cli[cli.index("-netdev")+1] += f",hostfwd=tcp:127.0.0.1:{port}-:{target}"
    cli[cli.index("-device")+1] += ",mac=" + MAC
    cli += ["-object", f"filter-dump,id=probe,netdev=lab,file={ctx.pcap},maxlen=64"]


def start_nfs(ctx):
    # The user-mode forwarder presents an unprivileged source port. This
    # export is confined to the ephemeral guest and its single SLIRP peer.
    ctx.sh(r"""sed 's/option("secure")/option("insecure")/g;s/,secure,/,insecure,/g' """
           f"/usr/sbin/revival-nfs-read-only >{HOST_SERVER} && chmod 700 {HOST_SERVER} && "
           f"sh {HOST_SERVER} start && sh {HOST_SERVER} status && "
           r"""exportfs -s | grep '10\.0\.2\.2(' | grep ',insecure,' | grep 'all_squash'""")


def sample(ctx):
    raw = ctx.sh("grep -E '^(MemAvailable|Cached|Dirty|Writeback|Shmem):' /proc/meminfo && "
                 "grep '^cpu ' /proc/stat && "
                 "grep -E '^(pgfault|pgmajfault|nr_dirtied|nr_written) ' /proc/vmstat && "
                 "grep 'eth0:' /proc/net/dev")
    values = {k + "_KiB": int(v) for k,v in re.findall(r"(?m)^(\w+):\s+(\d+) kB", raw)}
    values.update({k: int(v) for k,v in re.findall(r"(?m)^(\w+) (\d+)$", raw)})
    for name, fields, pattern in (
            ("cpu", ("user","nice","system","idle","iowait","irq","softirq"), r"^cpu +([0-9 ]+)"),
            ("eth0", ("rx_B","rx","rx_err","rx_drop",None,None,None,None,"tx_B","tx","tx_err","tx_drop"),
             r"^\s*eth0: *([0-9 ]+)")):
        row = re.search(pattern, raw, re.M)[1].split()
        values.update({name + "_" + k: int(v) for k,v in zip(fields, row) if k})
    return values


def mark(ctx):
    before = time.monotonic_ns()
    offset = ctx.pcap.stat().st_size
    return dict(lo_ns=before, hi_ns=time.monotonic_ns(), offset=offset)


def measure(ctx, job, invoke):
    initial = sample(ctx)
    first = mark(ctx)
    result = invoke(ctx, job)
    last = mark(ctx)
    result["observations"]["nic"] = dict(begin=first, end=last, initial=initial, final=sample(ctx))
    return result


def finalize(ctx, rows):
    from net_capture import parse, phase_ranges
    if ctx.guard.failed:
        raise ValueError("network dump write error")
    offsets = [row["observations"]["nic"][side] for row in rows for side in ("begin","end")]
    frames = parse(ctx.pcap, MAC, PORTS)
    for mark_data, index in zip(offsets, phase_ranges(ctx.pcap, [m["offset"] for m in offsets]), strict=True):
        mark_data["index"] = index
        del mark_data["offset"]
    from k6.common import canonical, digest
    return dict(frame_count=len(frames), frames_sha256=digest(canonical(frames)),
                version="qk-net-v1", clock="qemu_virtual_relative_us", snaplen=64,
                pcap_sha256=hashlib.sha256(ctx.pcap.read_bytes()).hexdigest(), frames=frames)
