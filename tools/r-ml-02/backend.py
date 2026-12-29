"""Disposable guest only. Change the backing store of the temporary raw images."""
from pathlib import Path
from types import SimpleNamespace
import json,os,pexpect,sys,tempfile,time,threading,subprocess
import pause as pa
from transfer import base,sha,T,check,PINS
EVENTS="""lsi_scripts_timer_start
lsi_scripts_timer_triggered
scsi_disk_dma_command_READ
scsi_disk_dma_command_WRITE
scsi_disk_read_complete
scsi_req_parsed
thread_pool_submit_aio
thread_pool_complete_aio
tb_flush
"""
def observe(pid,d,stop):
    if timed:
        children=Path(f"/proc/{pid}/task/{pid}/children")
        for _ in range(500):
            kids=children.read_text().split()
            if kids:
                pid=int(kids[0])
                break
            time.sleep(.002)
    root=Path("/proc")/str(pid)/"task"
    with (d/"scheduler").open("w") as f:
        while not stop.wait(.003):
            stamp=time.time_ns()
            values=[]
            try:
                for t in root.iterdir():
                    values.append([int(t.name),*(int(a) for a in (t/"schedstat").read_text().split())])
            except (FileNotFoundError,ProcessLookupError):
                continue
            size=(d/"host").stat().st_size if (d/"host").exists() else 0
            print(json.dumps([stamp,time.time_ns(),values]+([size] if timed else []),separators=(",",":")),file=f)

def spawn(cmd,opts,**kw):
    (dest/"events").write_text(EVENTS)
    args=opts+["-trace","events="+str(dest/"events")+",file="+str(dest/"host")]
    if timed:
        args=["-f","-qq","--seccomp-bpf","-ttt","-T","-e","trace=fsync,fdatasync",
              "-o",str(dest/"sync"),cmd]+args
        cmd="/usr/bin/strace"
    obj=pexpect.spawn(cmd,args,**kw)
    if timed:
        # strace slows serial output. Consume the full halt marker before teardown.
        expect=obj.expect
        def complete(pattern,*a,**kw):
            if isinstance(pattern,list) and "System halted" in pattern:
                pattern=["System halted instead" if x=="System halted" else x for x in pattern]
            return expect(pattern,*a,**kw)
        obj.expect=complete
    thread=threading.Thread(target=observe,args=(obj.pid,dest,stop),daemon=True)
    thread.start()
    watchers.append(thread)
    return obj

def setup(folder,p,tag,mode,case,work):
    image,_=pa.setup(folder,p,tag,mode,case,work)
    kit=folder/"kit"
    src=(T/"exposure.c").read_text().replace('OK(write(fd,"check",5)==5 && !close(fd));','OK(!close(fd));')
    src=src.replace("OK(!idle());","OK(idle());").replace('    OK(!strcmp(get(DIR "last_sync_action"),"check\\n"));','    OK(idle());')
    check('write(fd,"check"' not in src and "last_sync_action" not in src,"idle")
    (folder/"idle.c").write_text(src)
    subprocess.run([p["cc"],"-O2","-static","-Wall","-Wextra","-Werror","-I",folder,
                    folder/"idle.c","-o",kit/"idle"],check=True)
    f=kit/"guest.sh"
    h=f.read_text()
    a='echo Y > "$ctl/probe08"'
    b='echo N > "$ctl/probe08"'
    cmd='echo IDLE0\n./idle long\necho IDLE1\n'
    if mode=="start": h=h.replace(a,cmd+a)
    else: h=h.replace(b,b+'\n'+cmd)
    check(h.count("echo IDLE1")==1,"idle control")
    f.write_text(h)
    manifest={f.name:sha(f) for f in sorted(kit.iterdir()) if f.name!="checks"}
    (kit/"checks").write_text("".join(f"{h}  {n}\n" for n,h in manifest.items()))
    image.unlink()
    subprocess.run(["mkfs.ext4","-qF","-d",kit,image,"16M"],check=True,stdout=subprocess.DEVNULL)
    return image,manifest

if __name__=="__main__":
    os.umask(0o077)
    lab,pa.tr.tree,out=map(lambda x:Path(x).resolve(),sys.argv[1:4])
    work=lab/"lab-results/raid1-opt-01/c"
    pa.panel="dispatch"
    PINS.update({f:h for h,f in (s.split() for s in (T/"queueprobe.sha256").read_text().splitlines())})
    p=base.inputs(lab,work)
    p["kernel"]=pa.tr.tree/"linux/arch/arm/boot/zImage"
    check(sha(p["kernel"])==PINS["arch/arm/boot/zImage"],"kernel")
    timed=out.name=="timed"
    base.setup=setup
    base.pexpect=SimpleNamespace(spawn=spawn,EOF=pexpect.EOF)
    for name in sys.argv[4:]:
        medium,mode=name.split("-")
        check(medium in ("ram","file") and mode in ("start","return"),"request")
        check(not any((d/"STOP").exists() for d in (work,work/"pacing",out)),"stop")
        dest=out/name
        stop=threading.Event()
        watchers=[]
        base.tempfile=(tempfile if medium=="file" else SimpleNamespace(
            TemporaryDirectory=lambda dir:tempfile.TemporaryDirectory(dir="/dev/shm")))
        try:
            base.boot(p,base.CASES[1],"LDMIA",mode,dest,work)
        finally:
            stop.set()
            for watcher in watchers: watcher.join()
        base.write(dest/"receipt.json",{k:sha(dest/k) for k in ("end.json","events","host","scheduler")+(("sync",) if timed else ())})
