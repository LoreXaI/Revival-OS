"""Real p1 smartctl; synthetic replies, no device nodes, no host ioctls."""
from pathlib import Path
import tempfile,subprocess as sp,sys
from check import check,prepare,SMART,DEFAULT

here=Path(__file__).resolve().parent
names={0:'STANDBY',1:'STANDBY_Y',64:'ACTIVE_NV_DOWN',65:'ACTIVE_NV_UP',
       128:'IDLE',129:'IDLE_A',130:'IDLE_B',131:'IDLE_C',255:'ACTIVE or IDLE'}
def query(root,code,opts,temp=33):
    cmd=['bwrap','--unshare-user','--unshare-all','--disable-userns','--die-with-parent',
         '--new-session','--cap-drop','ALL','--clearenv','--ro-bind',str(root),'/',
         '/qemu-arm','-cpu','arm926','-E','LD_PRELOAD=/reply.so','-E',f'REPLY={code}',
         '-E',f'TEMP={temp}',SMART,*opts,'-d','sat,16','-n','standby,90,91','/disk']
    return sp.run(cmd,capture_output=True,timeout=4,text=True)

def observe(root,code,opts):
    r=query(root,code,opts)
    name=names.get(code)
    rc=91 if not name else (90 if code<2 else 0)
    match=(f'Device is in {name} mode'+(', exit(90)' if rc==90 else '')
           if name else f'CHECK POWER MODE returned unknown value 0x{code:02x}, exit(91)')
    check(r.returncode==rc and r.stdout.rstrip().endswith(match) and r.stderr=='SAT16 60000\n',
          str((code,r.returncode,r.stdout,r.stderr)))
    return r.stdout
if __name__=='__main__':
    cc,img,qemu=sys.argv[1:]
    with tempfile.TemporaryDirectory() as d:
        root=Path(d)
        prepare(root,Path(img),Path(qemu))
        sp.run([cc,'-Wall','-Werror','-shared','-fPIC',here/'reply.c','-o',root/'reply.so'],check=True)
        for code in sorted(range(256),key=lambda c:c not in names):
            a=observe(root,code,[])
            check(a==observe(root,code,['-B',DEFAULT]),'DEFAULT differs')
    print('PASS smartctl 7.4 p1, both DB profiles, 256 codes, 9 recognized, 247 unsupported')
