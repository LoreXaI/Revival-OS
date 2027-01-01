# SPDX-License-Identifier: GPL-2.0-or-later
"""Host cross-check of the frozen RAID1 selector and n2 mapping, no block I/O."""
import argparse
import ctypes
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
NEXT = HERE.parent / 'next'
PINS = {
    'native/raid1.c':'ecbacf2f132297f75130fde5dcd03d97db181f8ab1557c77afc153804efa3615',
    'next/raid1.c':'55353e4eb6c23863cf04bbb79f4afb120b5590899d0f49496e4d4b7f60b4d660',
    'stub.h':'de51742bad97575313934a7e892361390a27de8ea6733fa9c226d8573b4ae20e',
    'wrapper.c':'12077664c68f87a31da90152d05f50afa6186a37127018b2232b8631af9d48e9',
    'md.h':'565409d156dd35bc098cc9090e8728c0e56633c9507b5e5f20d2c059a75c4dab',
    'raid10.c':'b14f1b9bec6e9f36cf2f1f86b5028508679af24ad8071291e4acf847edd5efae',
    'raid0.c':'5b9aa0824ce3b4b6cb75b11cd59e0bf6a50e6769afefebab2fb0970a03415fe3',
    'raid5.c':'095aa34a89d5d408ba17aa8b86b627e3791b868ff331a43534955d2ad1353a5a',
}
START = 1 << 21  # 1 GiB in 512 B sectors
STEP = 256
EXCLUSIONS = ('IO_BLOCKED', 'absent', 'Faulty', 'WriteMostly', 'recovering', 'badblock_stub')


def pinned(folder, name):
    buf = (folder/name).read_bytes()
    if hashlib.sha256(buf).hexdigest() != PINS[name]:
        raise ValueError(name)
    return buf.decode()


def part(src, start, end):
    i = src.index(start)
    return src[i:src.index(end,i)]


def compile_host(tmp, name, text):
    so = Path(tmp)/(name+'.so')
    subprocess.run(['cc','-O2','-fPIC','-shared','-Wall','-Werror','-xc','-','-o',so],
                   input=text,text=True,check=True)
    return ctypes.CDLL(str(so))


def whatif(src):
    """Only change the bounded group and replacement checks in the host string."""
    old = """conf->raid_disks != 2 || READ_ONCE(conf->nonrot_disks) ||
		    READ_ONCE(conf->mddev->degraded) ||
		    READ_ONCE(conf->mddev->recovery) ||
		    conf->mirrors[2].rdev || conf->mirrors[3].rdev)
			return false;"""
    new = """conf->raid_disks < 2 || conf->raid_disks > 4 ||
		    READ_ONCE(conf->nonrot_disks) ||
		    READ_ONCE(conf->mddev->degraded) ||
		    READ_ONCE(conf->mddev->recovery))
			return false;
		for (int j = conf->raid_disks; j < 2 * conf->raid_disks; j++)
			if (conf->mirrors[j].rdev)
				return false;"""
    if src.count(old)!=1:
        raise ValueError('scope guard')
    return src.replace(old,new)


def selector(folder, tmp, kind):
    """Reuse next/replay's extraction. The model variant changes only its local string."""
    src = pinned(folder,('next' if kind=='whatif' else kind)+'/raid1.c')
    if kind=='whatif':
        src = whatif(src)
    pred = part(src,'if (test_bit(FailFast, &mirror->rdev->flags) &&','read_bio->bi_private = r1_bio;')
    stub = pinned(NEXT,'stub.h').split('static bool rdev_readable')[0]
    stub = stub.replace('bios[4]', 'bios[8]').replace('mirrors[4]', 'mirrors[8]')
    stub = stub.replace('int flags,', 'sector_t recovery_offset; int flags, bad,')
    stub = stub.replace('int bios[8]', 'int sectors, bios[8]')
    stub = stub.replace('#define test_bit(bit,p) (*(p))', '''enum { Nonrot=1, Faulty=2, In_sync=4, WriteMostly=8 };
#define test_bit(bit,p) (*(p) & (bit))''')
    stub += '''
static bool rdev_has_badblock(struct md_rdev *r, sector_t start, int len)
{
    return r->bad;
}
'''
    wrap = pinned(NEXT,'wrapper.c')
    setup = wrap[:wrap.index('int issue(')]
    setup = setup.replace('r[2]', 'r[4]').replace('reset(', 'reset(int copies, ')
    setup = setup.replace('raid_disks=2', 'raid_disks=copies').replace('nonrot*2','nonrot*copies')
    setup = setup.replace('i<2','i<copies').replace('flags=nonrot','flags=In_sync|nonrot')
    full = (stub + ('static unsigned int hdd_next_kib;\n' if kind=='native' else '') +
            part(src,'static void update_read_sectors(', 'static int choose_first_rdev(') +
            part(src,'static bool rdev_in_recovery(', 'static int choose_bb_rdev(') +
            part(src,'static bool is_sequential(', '/*\n * This routine returns') +
            setup + part(wrap,'int done(', '/* Only for frozen') +
            (HERE/'issue.inc').read_text().replace('/* CONSUMER */', pred))
    return compile_host(tmp,kind,full)


def choices(lib,n,step,ssd,drain):
    lib.reset(n,step,ssd,128,0)
    q = []
    order = []
    ff = []
    for i in range(12):
        pos = START + STEP*i
        d = lib.issue(pos,STEP,0,0)
        if not 0 <= d < n:
            raise ValueError(d)
        order.append(str(d))
        ff.append(str(lib.failfast()))
        q.append((d,pos+STEP))
        if (i+1)%drain==0:
            for disk,end in q:
                if lib.done(disk,end)<0:
                    raise ValueError('pending')
            q.clear()
    return dict(order=''.join(order),failfast=''.join(ff))


def skip(lib,n,step,ssd,wider):
    """All disabled subsets on a second adjacent request, first still pending."""
    rows = []
    for reason,_ in enumerate(EXCLUSIONS):
        results = []
        for mask in range(1<<n):
            lib.reset(n,step,ssd,128,0)
            if lib.issue(START,STEP,0,0)!=0:
                raise ValueError('first request')
            choice = lib.issue(START+STEP,STEP,reason,mask)
            eligible = [d for d in range(n) if not (mask>>d)&1]
            # With an eligible sequential member, change only when the actual
            # branch is enabled and there is some other idle eligible copy.
            enabled = ssd or ((n==2 or wider) and step==128)
            if enabled and 0 in eligible and len(eligible)>1:
                eligible.remove(0)
            if choice != next(iter(eligible), -1):
                raise ValueError((n,reason,mask,choice))
            results.append('-' if choice<0 else str(choice))
        rows.append(''.join(results))
    if len(set(rows))!=1:
        raise ValueError('exclusions differ')
    return rows[0]


def raid10(md,tmp):
    for name in ('raid0.c','raid5.c','md.h'):
        pinned(md,name)  # provenance for source review only
    src = pinned(md,'raid10.c')
    impl = part(src,'static void __raid10_find_phys(', 'static void raid10_find_phys(')
    text = (HERE/'n2.inc').read_text().replace('/* MAP */',impl)
    lib = compile_host(tmp,'n2',text)
    result = []
    for chunk in range(6):
        for offset in (0,255):
            encoded = lib.n2(chunk*STEP+offset)
            if encoded < 0:
                raise ValueError('n2')
            pair = [encoded%4, (encoded>>2)%4]
            addr = encoded>>4
            if pair != [2*(chunk%2),2*(chunk%2)+1] or addr!=STEP*(chunk//2)+offset:
                raise ValueError((pair,addr))
            if not offset:
                result.append([chunk,*pair,addr])
    return result


def controls(lib,n,enabled):
    for slot in [-1,*range(n,2*n)]:
        lib.reset(n,128,0,0,0)
        if lib.issue(START,STEP,0,0)!=0 or lib.eligible(slot)!=(slot==-1 and enabled):
            raise ValueError(('replacement',slot))
    lib.reset(n,128,0,0,0)
    if lib.issue(START,STEP,0,0)!=0:
        raise ValueError('initial choice')
    lib.busy_others()
    d = lib.issue(START+STEP,STEP,0,0)
    if d != 0:
        raise ValueError('no idle')
    actual = [d,lib.failfast(),lib.consumer(d,0),lib.consumer(d,1)]
    if actual != [0,int(enabled),0,int(enabled)]:
        raise ValueError('consumer')
    return actual


def suite(folder,md,tmp):
    ref = selector(folder,tmp,'native')
    hdd = selector(folder,tmp,'next')
    model = selector(folder,tmp,'whatif')
    profiles = {'whatif_hdd128':(model,128,0),'native':(ref,0,0),'off':(hdd,0,0),'hdd128':(hdd,128,0),
                'ssd128':(ref,0,1),'ssd128_patched':(hdd,128,1)}
    result = {}
    for n in (2,3,4):
        rows = {}
        for label,(lib,step,ssd) in profiles.items():
            runs = {str(k): choices(lib,n,step,ssd,k) for k in (1,4,12)}
            runs['skip'] = skip(lib,n,step,ssd,label=='whatif_hdd128')
            rows[label] = runs
        if rows.pop('off')!=rows['native'] or rows.pop('ssd128_patched')!=rows['ssd128']:
            raise ValueError('changed off or SSD behavior')
        if rows['hdd128'] != rows['ssd128' if n==2 else 'native']:
            raise ValueError('guard')
        if rows['whatif_hdd128']!=rows['ssd128']:
            raise ValueError('model')
        rows['all_others_busy'] = {
            'native':controls(ref,n,False),'hdd128':controls(hdd,n,n==2),
            'whatif_hdd128':controls(model,n,True)}
        result[str(n)] = rows
    return dict(source_sha256=PINS,raid1=result,exclusions=EXCLUSIONS,
                all_others_busy_columns=['disk','r1bio_fast','or_if_member_clear','or_if_member_fast'],
                checks_skip=len(profiles)*len(EXCLUSIONS)*sum(1<<n for n in (2,3,4)),
                n2_chunk_pair_sector=raid10(md,tmp),host_model_only=True)


if __name__=='__main__':
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument('m3',type=Path)
    args.add_argument('md',type=Path)
    args.add_argument('--verify', action='store_true')
    a = args.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        payload = json.dumps(suite(a.m3,a.md,tmp),sort_keys=True,indent=2)+'\n'
    if a.verify:
        if payload.encode() != (HERE/'extract.json').read_bytes():
            raise SystemExit('replay differs')
        print('PASS',hashlib.sha256(payload.encode()).hexdigest())
    else:
        print(payload,end='')
