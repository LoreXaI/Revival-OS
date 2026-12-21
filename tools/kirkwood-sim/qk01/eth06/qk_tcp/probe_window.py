"""From qk01, use the historical QK interpreter and LAB=.../out. No host routing."""
import sys, os, signal, hashlib, json, time, collections
from pathlib import Path
from importlib.metadata import version
sys.path.insert(0,str(Path.cwd()))
sys.path.insert(1,str(Path.cwd().parent))
import inputs, guest, services, net_guest
import smbclient
from smbprotocol.connection import Dialects
from smbprotocol.transport import Tcp
from services import require

HERE = None
LAB = Path(os.environ["LAB"])
scenario = dict(seed=17, network="local", services=[],
    storage=dict(geometry="raid1", member_mib=128, member_mib_s=64,
                 direct_mib=1, probe=False, check=False))
sizes = [122880, 122944, 120032, 120048, 120064]
sizes += sizes[::-1]
digest = lambda b:hashlib.sha256(b).hexdigest()
raw_recv = Tcp.recv
lengths = []
def receive(self,timeout):
    data = raw_recv(self,timeout)
    if data:
        lengths.append((len(data), int.from_bytes(data[36:40],"little") if data[:4]==b"\xfdSMB" else None))
    return data


import argparse
import struct
import net_capture

def tcp_shape(ctx, rows):
    """Single TCP connection, volumes below half of the 32-bit sequence space."""
    syn, data, acks, scales, initial = [], [], [], {}, {}
    next_byte = {"tx":0, "rx":0}
    steps = collections.Counter()
    last = None

    for i,(_,_,length,b) in enumerate(net_capture._records(ctx.pcap)):
        if b[12:14]!=b"\x08\x00" or b[23]!=6:
            continue
        ip=(b[14] & 15)*4
        tcp=14+ip
        src,dst,seq,ack=struct.unpack_from("!HHII",b,tcp)
        if 445 not in (src,dst):
            continue
        direction = "tx" if src==445 else "rx"
        hdr=(b[tcp+12]>>4)*4
        flag=b[tcp+13]
        win=int.from_bytes(b[tcp+14:tcp+16],"big")
        size=struct.unpack_from("!H",b,16)[0]-ip-hdr
        require(20<=hdr<=60 and tcp+hdr<=len(b) and size>=0,"incomplete TCP header")
        pos=tcp+20
        timestamp=sack_ok=False
        scale=mss=None
        sacks=[]
        while pos<tcp+hdr:
            kind=b[pos]
            if kind==0:
                break
            if kind==1:
                pos+=1
                continue
            require(pos+2<=tcp+hdr,"truncated option")
            n=b[pos+1]
            require(n>=2 and pos+n<=tcp+hdr,"invalid option")
            if kind==2:
                require(n==4,"MSS field")
                mss=int.from_bytes(b[pos+2:pos+4],"big")
            if kind==3:
                require(n==3 and b[pos+2]<=14,"WS field")
                scale=b[pos+2]
            if kind==4:
                require(n==2,"SACK permission")
                sack_ok=True
            if kind==5:
                require(n>=10 and n%8==2,"SACK field")
                sacks=list(struct.iter_unpack("!II", b[pos+2:pos+n]))
            if kind==8:
                require(n==10,"timestamp field")
                timestamp=True
            pos+=n
        if flag&2:
            require(direction not in initial and not size,"one connection, no SYN data")
            initial[direction]=(seq+1)%2**32
            scales[direction]=scale
            syn.append(dict(direction=direction,ack=bool(flag&16),timestamp=timestamp,
                            advertised_mss=mss,tcp_header_B=hdr,raw_window=win,
                            scale=scale,sack_permitted=sack_ok))
            continue
        require(len(initial)==2,"SYN coverage")
        if direction=="rx" and flag&16:
            shift=scales["rx"] if None not in scales.values() else 0
            acked=(ack-initial["tx"])%2**32
            require(acked<2**31,"ACK wrap")
            blocks=[((u-initial["tx"])%2**32,(v-initial["tx"])%2**32) for u,v in sacks]
            if blocks:
                steps["sack_acks"]+=1
                l,r=blocks[0]
                if r<=acked or any(u<=l<r<=v for u,v in blocks[1:]):
                    steps["dsack_pattern"]+=1
            last=dict(index=i,acked_B=acked,window_B=win<<shift)
            acks.append(last)
        if size:
            offset=(seq-initial[direction])%2**32
            end=offset+size
            require(end<2**31,"flow too large")
            expected=next_byte[direction]
            steps[direction+"_discontinuities"]+=int(offset!=expected)
            steps[direction+"_gaps"]+=int(offset>expected)
            steps[direction+"_below_highwater_B"]+=max(0,min(expected,end)-offset)
            next_byte[direction]=max(expected,end)
            if direction=="tx":
                require(last is not None,"missing initial ACK")
                # Latest ACK seen on the virtual link, not proof it reached the sender.
                space=last["acked_B"]+last["window_B"]-offset
                data.append((i,size,ip,hdr,timestamp,space,last))
    require(data and acks,"empty TCP data")
    for row in rows:
        meta=row["observations"]["nic"]
        a,b=meta["begin"]["index"],meta["end"]["index"]
        subset=[x for x in data if a<=x[0]<b]
        payload=[x[1] for x in subset]
        require(sum(payload)==row["direct_tcp_B"],"TCP payload sum")
        row["tcp_payload_B"]=payload
        row["short_segments"]=[dict(ordinal=j, size_B=x[1], end_B=sum(payload[:j+1]),
            frame_index=x[0],last_ack_index=x[6]["index"],window_B=x[6]["window_B"],
            space_before_B=x[5],space_after_B=x[5]-x[1]) for j,x in enumerate(subset)
            if x[1]<exercise.mtu-40]
    wins=[x["window_B"] for x in acks]
    return dict(syn=syn, client_acks=len(acks), min_window_B=min(wins), max_window_B=max(wins),
                client_windows_B=dict(collections.Counter(wins)),
                client_sack_acks=steps["sack_acks"], client_dsack_pattern=steps["dsack_pattern"],
                sequence_audit=dict(steps),all_contiguous=all(steps[k+"_discontinuities"]==0 for k in next_byte),
                tx_data_headers=[dict(ip_B=ip,tcp_B=h,timestamp=t,count=n)
        for (ip,h,t),n in sorted(collections.Counter(v[2:5] for v in data).items())])

def configure_net(mtu):
    # Reuse the stock QK parser, extending prefix length only to capture options.
    options=net_guest.options
    finalize=net_guest.finalize
    def configure(ctx,cli,free):
        options(ctx,cli,free)
        require(cli[-1].endswith("maxlen=64"),"filter setup")
        cli[-1]=cli[-1].removesuffix("64")+"96"
    def finalize_tcp(ctx,rows):
        result=finalize(ctx,rows)
        result["snaplen"]=96
        result["shape"]=tcp_shape(ctx,rows)
        return result
    net_guest.options=configure
    net_guest.finalize=finalize_tcp
    exercise.mtu=mtu

def exercise(ctx, stage):
    print("boot OK; service setup",flush=True)
    if exercise.mtu!=1500:
        ctx.sh(f"ip link set dev eth0 mtu {exercise.mtu}")
    ctx.sh(f"grep -qx {exercise.mtu} /sys/class/net/eth0/mtu")
    s = services.Services(scenario)
    s.setup(ctx)
    hashes=s.smb(ctx,services.STOCK)
    fixture_auth=s.auth.read_text().split("password=")[1].strip()
    path=r"\\127.0.0.1\data\qk\smb"
    Tcp.recv=receive
    out=[]
    try:
        session=smbclient.register_session("127.0.0.1",username="revival",password=fixture_auth,
                  port=ctx.port,encrypt=True,connection_timeout=12)
        conn=session.connection
        require(conn.max_read_size==services.STOCK and session.encrypt_data and
                conn.dialect==Dialects.SMB_3_1_1 and conn.supports_multi_credit and
                conn.server_security_mode & 2, "SMB negotiation")
        fixture=hashlib.shake_256(b"ETH-06/QK-SMB/01").digest(sum(sizes)+16)
        with smbclient.open_file(path,mode="wb",buffering=0,port=ctx.port) as dst:
            for i in range(0,len(fixture),65536):
                chunk=fixture[i:i+65536]
                require(dst.write(chunk)==len(chunk),"fixture upload")
        print("PUT OK",flush=True)
        with smbclient.open_file(path,mode="rb",buffering=0,port=ctx.port) as src:
            require(src.fd.end_of_file==len(fixture),"size")
            conn.echo(sid=session.session_id,credit_request=130,timeout=12)
            content=bytearray()
            for n in sizes+[4096]:
                offset=len(content)
                left=net_guest.mark(ctx)
                prior=len(lengths)
                data=src.fd.read(offset,n)
                right=net_guest.mark(ctx)
                require(data==fixture[offset:offset+n] and data,"read integrity")
                observations=lengths[prior:]
                require(len(observations)==1,"one response required")
                wire, original=observations[0]
                require(original and wire==original+52,"transform framing")
                content.extend(data)
                out.append(dict(offset_B=offset,request_B=n,payload_B=len(data),original_B=original,
                    transform_B=wire,direct_tcp_B=wire+4,sha256=digest(data),
                    observations=dict(nic=dict(begin=left,end=right))))
            require(bytes(content)==fixture,"GET")
        print("GET OK",flush=True)
    finally:
        smbclient.reset_connection_cache()
        Tcp.recv=raw_recv
    s.stop_smb(ctx.sh)
    s.auth.unlink()
    ctx.sh("cmp /etc/revival/smb-read-only.conf /run/qk.template && sync")
    exercise.info=dict(hashes=hashes,cap_B=conn.max_read_size,dialect="SMB3.1.1",
                      encrypted=True,fixture_B=len(fixture),sha256=digest(fixture))
    return out

def execute():
    paths, checked=inputs.check(LAB)
    sample=guest.acquire(paths,scenario,exercise)
    require(checked==inputs.check(LAB)[1],"input drift")
    g=sample["guest"]
    net=g["network"]
    rows=sample["services"]
    for row in rows:
        obs=row.pop("observations")["nic"]
        a,b=obs["begin"],obs["end"]
        frames=[x for x in net["frames"][a["index"]:b["index"]] if x["service"]=="smb"]
        row.update(host_bracket_ns=b["hi_ns"]-a["lo_ns"],
                  capture_index=[a["index"],b["index"]],
                  frame_B={key:dict(sorted(collections.Counter(
                      x["length"] for x in frames if x["direction"]==key).items()))
                      for key in ("tx","rx")})
    data=dict(id=f"ETH06-QK-SMB-MTU-{exercise.mtu}",source_kind="emulated",fit_allowed=False,
              runner=digest(Path(__file__).read_bytes()),qk_inputs=digest(Path("inputs.json").read_bytes()),
              mtu_B=exercise.mtu,shape=net["shape"],snaplen=net["snaplen"],
              images=g["sha256"],samba=g["versions"]["samba"],driver=g["driver"],
              libraries={k:version(k) for k in ("smbprotocol","pyspnego","pexpect")},
              base_verified=g["inputs_unchanged"],closed=g["closed"],released=sample["storage"]["released"],
              frames_sha256=net["frames_sha256"],pcap_sha256=net["pcap_sha256"],
              frame_count=net["frame_count"],scenario=scenario,service=exercise.info,reads=rows)
    with (HERE/"geometry.json").open("x") as f:json.dump(net["frames"],f,separators=(",",":"))
    with (HERE/"result.json").open("x") as f:json.dump(data,f,indent=2,sort_keys=True)
def stop(*unused):
    raise TimeoutError("stopped")
if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("--out",required=True,type=Path)
    cli.add_argument("--mtu",type=int,required=True,choices=(1488,1500))
    args=cli.parse_args()
    HERE=args.out.resolve()
    os.environ["QK_TMPDIR"]=str(HERE)
    os.umask(0o077)
    HERE.mkdir(mode=0o700,exist_ok=False)
    configure_net(args.mtu)
    signal.signal(signal.SIGTERM,stop)
    signal.signal(signal.SIGALRM,stop)
    signal.alarm(145)
    execute()
