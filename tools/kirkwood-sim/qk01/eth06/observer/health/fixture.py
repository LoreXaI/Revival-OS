"""Private, synthetic H3 shape. No services, external device, mounts or sockets."""
from pathlib import Path
from contextlib import contextmanager, ExitStack
from hashlib import sha256
from fcntl import flock, LOCK_EX, LOCK_NB

MD='sys/block/md0/md'
THERM='run/revival-thermal'
LOCKS=(THERM+'/worker.lock','run/revival-ts41x-thermal.lock')
KERNEL=sha256(b'fixture\n').hexdigest()
PROTECTION='usr/lib/revival/storage-protection.sh'
SERVICE='usr/sbin/revival-thermal'
CHECKPOINT='usr/libexec/revival/thermal/thermal-checkpoint.sh'
FILES={
    PROTECTION:'storage-protection fixture',
    SERVICE:'thermal-stable fixture',
    CHECKPOINT:'checkpoint-stable fixture',
    '.health-fixture':'ETH06 health fixture',
    'proc/uptime':'3210.50 25.11',
    'proc/mounts':'/dev/md0 /srv/revival/data ext4 rw,nodev 0 0',
    'proc/sys/kernel/random/boot_id':'boot-test',
    'proc/irq/30/spurious':'count 0\nunhandled 0\nlast_unhandled 0 ms',
    'proc/tty/driver/serial':'serinfo:1.0\n0: uart:16550A mmio:0xf1012000\n1: uart:16550A MMIO:0x0000F1012100 irq:77',
    'sys/kernel/notes':'fixture',
    'sys/fs/ext4/md0/errors_count':'0',
    'sys/block/md0/diskseq':'80',
    'sys/class/net/eth0/carrier':'1',
    'dev/ttyS1':'synthetic ttyS1',
    'run/revival-storage-maintenance/status.json':'{"schema":1,"status":"idle","volumes":[]}',
    'run/revival-storage-health/protection-input':'3205\n81 x spinning 3200 x passed good x x\n82 x spinning 3190 x passed good x x',
    'run/revival-storage-protection/gate':'v1 3200 0 0 0 0 0',
    THERM+'/state':'REVIVAL_THERMAL_CHECK observed fan-write=submitted sensor=ok mC=35000 level=low uptime_s=3200',
    THERM+'/threshold':'55000',
    **{f'{MD}/{k}':v for k,v in dict(sync_action='idle',level='raid1',raid_disks='2',sync_min='0',
       sync_max='max',sync_speed_min='1000 (system)',sync_speed_max='200000 (system)',
       degraded='0',mismatch_cnt='0',uuid='md-test').items()},
    **{k:'' for k in LOCKS}
}

def create_health(root):
    """Call in an isolated tree. Add create_listener(root) separately."""
    from listener_fixture import process
    root=Path(root)
    process(root,407,'health',407,1000,'/run/test/health')
    for file,value in FILES.items():
        path=root/file
        path.parent.mkdir(parents=True,exist_ok=True)
        with path.open('x') as out:
            out.write(value+'\n')
        if file==PROTECTION:path.chmod(0o644)
        if file in (SERVICE,CHECKPOINT):path.chmod(0o755)
    for command in ('flock','setsid','timeout'):
        f=root/'bin'/command
        f.parent.mkdir(exist_ok=True)
        f.touch(exist_ok=False)
        f.chmod(0o700)
    for d in ['run/revival-supervision','var/lib/revival-state/storage-maintenance-journal','sys/block/md0/slaves']:
        (root/d).mkdir(parents=True,exist_ok=True)
    for i in [1,0]:
        p=root/MD/f'rd{i}'
        (p/'block').mkdir(parents=True)
        (p/'diskseq').write_text(f'{81+i}\n')
        (p/'state').write_text('in_sync\n')
        (root/'sys/block/md0/slaves'/f'disk{i}').symlink_to(f'../md/rd{i}/block')

def args(root):
    return ['health',str(Path(root).resolve(strict=True)),'stable',KERNEL,'30','12345678',
            '/run/revival-idle.XXXXXX','2061:3716:2227','12345:123456:123456','64']

@contextmanager
def locked(root):
    with ExitStack() as stack:
        locks=[stack.enter_context((Path(root)/k).open('rb')) for k in LOCKS]
        for f in locks:flock(f,LOCK_EX|LOCK_NB)
        yield locks

def digest(root):
    data=b'boot-test\n80\nmd-test\n'
    for k in [0,1]:
        path=(Path(root)/MD/f'rd{k}/block').resolve(strict=True)
        data+=f'{path}\n{81+k}\n'.encode()
    return sha256(data[:-1]).hexdigest()
