"""An explicitly synthetic, tiny fixture for mutation tests. Not a QEMU run."""
from hashlib import sha256
from io_fixture import digest_for


def fixture():
    from . import pack
    zero = sha256(bytes(1024**2)).hexdigest()
    run = dict(id="synthetic.1", campaign="QK-01", family="selftest", replica=1,
               source_kind="synthetic", acquisition_sha="1"*40,
               build_sha="2"*64, dtb_sha="3"*64, config_id="demo",
               profile="services+md", machine="versatilepb", cpu="arm926",
               ram_MiB=256, reserve="development")
    scenario = dict(id="raid1-fast", seed=419, services=[
        dict(id="smb", phase="before", smb_read_B=122880, nfs="off", bytes=1024**2, sha256=zero),
        dict(id="both", phase="after", smb_read_B=8388608, nfs="free", bytes=1024**2, sha256=zero)],
        timeout_s=90, storage=dict(geometry="raid1", member_mib=128, member_mib_s=8,
                                    direct_mib=1, probe=True, check=True))
    services = [dict(s, read_B=s["bytes"]*i, write_B=s["bytes"]*i, verified=True,
                     negotiated_B=s["smb_read_B"], observations=dict(
                         source="synthetic", provider="software", clock="host_monotonic_ns",
                         smb_submit_ns=i*200, smb_complete_ns=i*200+10, nfs_submit_ns=i*200,
                         nfs_join_ns=i*200+20, nfs_clock="guest_uptime_10ms", nfs_generator_ticks=1))
                for i, s in enumerate(scenario["services"], 1)]
    events = []
    for i, (op, sector, sectors) in enumerate(
            [("write", 8, 8192), ("flush", 0, 0), ("read", 8, 8192)], 1):
        for member in ("sdb", "sdc"):
            events.append(dict(id=f"{member}-{i:05d}", member=member, op=op, sector=sector,
                               sectors=sectors, submit=1000*i, complete=1000*i+50,
                               clock="host", status="ok", fua=False))
    guest = dict(
        events=events, services=services,
        guest=dict(kernel_release="6.12.119-arm926-md-lab", machine="versatilepb",
                   cpu="arm926", cpus=1, ram_mib=256, driver="8139cp",
                   sha256=dict(root="4"*64, kernel=run["build_sha"], dtb=run["dtb_sha"], qemu="5"*64),
                   versions={}, inputs_unchanged=True, check_begin_cs=1, check_end_cs=10,
                   guest_memtotal_kib=240000, host_resolution_ns=1, tracefs=False, closed=True),
        storage=dict(geometry="raid1", members=["sdb","sdc"], metadata="1.0",
                     offset_sectors=dict(sdb=0, sdc=0),
                     direct_sha256=digest_for(scenario, "direct"),
                     buffered_sha256=digest_for(scenario, "buffered"),
                     check=dict(requested=True, admission="overdue", start="check", position=1,
                                total=128, end="idle", last="check", mismatch=0, degraded=0,
                                observer="passed"), released=True, stats={}, losses=0,
                     counts=dict(sdb=3, sdc=3)))
    for i, stage in enumerate(("buffered_before","buffered_after","direct_before",
                               "direct_after","check_before","check_after")):
        guest["storage"]["stats"][stage] = {
            member:dict(read_sectors=2048*i, write_sectors=2048*i)
            for member in ("sdb", "sdc", "md0")}
    return pack(scenario, run, guest)
