# SPDX-License-Identifier: GPL-3.0-or-later
"""QK synthetic two-member standby. Requires only Python, BusyBox ash and standby-reuse.sh."""
from pathlib import Path
from hashlib import sha256
import json
import subprocess as sp
import tempfile

HELPER = Path(__file__).with_name("standby-reuse.sh")
PIN = "78812a5f33b1c4933ad5a16db7e0d4de3e283ded3d169c08c9ee8ce6b644ba0d"
MD = "sys/class/block/md0"
X = "sys/devices/qk/ata0/host/block/sdx"
Y = "sys/devices/qk/ata1/host/block/sdy"
H = "run/revival-storage-health"
P = "run/revival-storage-protection"
ZERO = " ".join(["0"]*17)


def require(ok, label):
    if not ok:
        raise ValueError(label)


def fixture():
    files = {"qk.ko":"", "proc/cmdline":"test qk_idle=1", "run/qk-standby-contract":"qk-idle-v1",
             "run/revival-raid-write.owner":"17 9:0 12345678123456781234567812345678 rw 45",
             "run/md.mount":"45 1 9:0 / /srv/revival/data rw - ext4 /dev/md0 rw",
             MD+"/dev":"9:0", MD+"/diskseq":"17", MD+"/stat":ZERO, MD+"/md/level":"raid1",
             MD+"/md/raid_disks":"2", MD+"/md/degraded":"0", MD+"/md/sync_action":"idle",
             MD+"/md/mismatch_cnt":"0", P+"/gate":"v1 18 0 0 0 0 0",
             H+"/raid-io":"/sys/class/block/md0 17 0 0 null"}
    links = {"sys/dev/block/9:0":MD}
    hist = {"policy":"0:55 :0 :0 :0 :0"}
    thermal, protection = ["17"], ["17"]
    for i, path in enumerate((X,Y)):
        name, seq = ("sdx","sdy")[i], str(i+20)
        wwid = f"naa.112233445566778{i}"
        token = sha256(wwid.encode()).hexdigest()
        rd = MD+f"/md/rd{i}"
        files.update({"dev/"+name:"", rd+"/state":"in_sync", path+f"/{name}3/partition":"3",
                      path+"/diskseq":seq, path+"/stat":ZERO, path+"/queue/rotational":"1",
                      path+"/device/wwid":wwid, path+"/device/iotmo_cnt":"0",
                      path+"/device/power/runtime_status":"active", path+"/size":"2000000",
                      H+f"/power-{i}":f"{seq} 0:0:0:0:0 standby 0 w{token} 17 17 null - 0 0 0 null 1 0"})
        links.update({"sys/block/"+name:path, "sys/class/block/"+name:path, rd+"/block":path+f"/{name}3"})
        thermal.append(f"{i} {name} {seq} standby null null -")
        protection.append(f"{seq} {name} standby - - unknown unknown - {token}")
        hist[seq] = dict(identity=token, device=name, firmware="unknown", health="unknown", bay=0,
                         threshold=55, at=-1, hits=0, hot=False, count=0, timeouts=False)
    files[H+"/thermal"] = "\n".join(thermal)
    files[H+"/protection-input"] = "\n".join(protection)
    hist.update(fan_fault=False,p2p_paused=False,p2p_clear_since=-1,
                receipts=[dict(id=101,input_uptime=17,evaluated=18,mode="normal",reason="-",
                               current=True,expired=False,disks=2,capacity_rc=0,policy_match=True)],
                evaluated_id=101)
    files = {path:text+"\n" for path,text in files.items()}
    files[P+"/history"] = json.dumps(hist,separators=(",",":"))
    return files,links


def mutations():
    files,_ = fixture()
    history = files[P+"/history"]
    def subst(name,old,new):
        require(old in files[name], "absent mutation")
        return name,files[name].replace(old,new,1)
    return {
        "power":subst(H+"/power-0","standby","unknown"),
        "active":subst(H+"/power-1","standby","spinning"),
        "degraded":(MD+"/md/degraded","1\n"),
        "check":(MD+"/md/sync_action","check\n"),
        "member":(MD+"/md/rd1/state","faulty\n"),
        "identity":(Y+"/device/wwid","replacement\n"),
        "sequence":(X+"/diskseq","37\n"),
        "discard":(Y+"/stat"," ".join(["0"]*11+["1"]+["0"]*5)+"\n"),
        "timeout":(X+"/device/iotmo_cnt","1\n"),
        "pending":(P+"/pending",""),
        "stop":(H+"/stopping",""),
        "cache":(H+"/drive-0",""),
        "fan":subst(P+"/history",'"fan_fault":false','"fan_fault":true'),
        "gate":(P+"/gate","v1 18 1 0 0 0 0\n"),
        "contract":("run/qk-standby-contract",None),
        "queue":(H+"/protection-input",files[H+"/protection-input"]+"extra\n"),
        "power2":subst(H+"/thermal","standby","spinning"),
        "mismatch":(MD+"/md/mismatch_cnt","1\n"),
        "read":subst(MD+"/stat","0","1"),
        "suspend":(X+"/device/power/runtime_status","suspended\n"),
        "capacity":(P+"/history",'{"capacity_warning":90,'+history[1:]),
        "other":(P+"/history",'{"capacity_warning":95,'+history[1:]),
        "expired_ack":subst(P+"/history",'"expired":false','"expired":true'),
        "old_ack":subst(P+"/history",'"input_uptime":17','"input_uptime":16'),
        "maintenance":("run/revival-storage-maintenance/active",""),
        "maintenance_member":("run/revival-storage-maintenance/d0/active",""),
        "overflow":(P+"/overflow",""),
        "write":(Y+"/stat"," ".join(["0"]*4+["1"]+["0"]*12)+"\n"),
        "inflight":(X+"/stat"," ".join(["0"]*8+["1"]+["0"]*8)+"\n"),
        "thermal_malformed":(H+"/thermal",files[H+"/thermal"][:-1]),
        "mismatched_probe":subst(H+"/power-1"," 17 17 "," 18 17 "),
        "unknown_status":subst(H+"/protection-input","unknown unknown","unknown failed"),
        "bad_id":subst(P+"/history",'"evaluated_id":101','"evaluated_id":102'),
    }


def exercise(case,helper):
    files,links = fixture()
    change = mutations().get(case)
    if change:
        name,value = change
        require(files.get(name) != value, "noop "+case)
        if value is None:
            del files[name]
        else:
            files[name] = value
    age = int(case[5:]) if case.startswith("delta") else 31
    ttl = 15 if case in ("delta14","delta15") else 35
    initial = 17 + age
    files["proc/uptime"] = f"{52 if case=='expired' else initial}.00 1\n"
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for name, value in files.items():
            dest = root/name
            dest.parent.mkdir(parents=True,exist_ok=True)
            dest.write_text(value)
        for name, path in links.items():
            dest = root/name
            dest.parent.mkdir(parents=True,exist_ok=True)
            dest.symlink_to(root/path)
        (root/"state").mkdir()
        code = """set -eu
run=./run sys=./sys proc=./proc dev=./dev state=./state
policy=$state/storage-standby runtime=$run/revival-storage-health
action=$1 uptime=$2 ttl=$3
""" + helper + """
if qk_standby_reuse "$ttl"; then
    echo accepted
    if qk_standby_reuse "$ttl"; then exit 3; fi
else
    echo denied
fi
"""
        cmd = ["busybox","ash","-c",code,"test","sample" if case=="cron" else "thermal",str(initial),str(ttl)]
        result = sp.run(cmd,cwd=root,capture_output=True,text=True,timeout=5)
        accepted = case in ("delta14","delta34","capacity")
        expected = "accepted\n" if accepted else "denied\n"
        require((result.returncode,result.stdout,result.stderr)==(0,expected,""),case+" wrong result")
        if accepted:
            files[H+"/qk-used-17"] = ""
        after = {str(f.relative_to(root)):f.read_text() for f in root.rglob("*") if f.is_file()}
        require(after == files,case+" unexpected publication or marker")
        print(case,expected.strip())


if __name__ == "__main__":
    data = HELPER.read_bytes()
    require(sha256(data).hexdigest()==PIN,"helper")
    helper = data.decode()
    for before,after in ((' -b "$dev/$name"',' -f "$dev/$name"'),('[ -f /qk.ko ]','[ -f ./qk.ko ]')):
        require(helper.count(before)==1,"fixture override")
        helper = helper.replace(before,after)
    for name in ("delta14","delta15","delta34","delta35","expired","cron",*mutations()):
        exercise(name,helper)
