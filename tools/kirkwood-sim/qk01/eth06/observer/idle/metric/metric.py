# SPDX-License-Identifier: GPL-3.0-or-later
"""SYS-01. Object-pinned event intervals on regular files. No device I/O."""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess as sp
from tempfile import TemporaryDirectory

COMMITS = ('cf205050549800bd6593fad9b82eab1fc34fc8c7', 'e08fad155df79cfed2047ac12942c120c614b9e2')
EVENTS = 'storage-events/revival-storage-events'
LIB = 'storage-events/storage-events-lib.sh'
SETTINGS = 'storage-policy/storage-settings.sh'
DEFAULTS = 'storage-policy/defaults.tsv'
TOPO = 'storage-policy/storage-topology.sh'
PATHS = {EVENTS:'/usr/sbin/revival-storage-events', LIB:'/usr/lib/revival/storage-events-lib.sh',
         SETTINGS:'/usr/lib/revival/storage-settings.sh', DEFAULTS:'/usr/lib/revival/storage-defaults.tsv',
         TOPO:'/usr/lib/revival/storage-topology.sh'}


def need(ok, why):
    if not ok:
        raise ValueError(why)


def sha(body):
    return hashlib.sha256(body).hexdigest()


def extract(repo, commit, image):
    files = {}
    for filename, guest in PATHS.items():
        data = sp.check_output(['git', '-C', repo, 'show', commit + ':buildroot/full-system/' + filename])
        if image:
            need(image.is_file(), 'regular image required')
            observed = sp.check_output(['debugfs','-R','cat '+guest,image], stderr=sp.DEVNULL)
            need(observed == data, filename)
        files[filename] = data.decode()
    return files


def fn(text, name):
    return text[text.index(name+'() {'):text.index('\n}\n', text.index(name+'() {'))+3]


def fragments(files):
    events = files[EVENTS]
    body = events[events.index('if metric_due kernel-check'):events.index('if metric_due capacity-check')]
    return [fn(events, name) for name in ('metric_due','counter_value','changed_counter')] + [body]


def setup(d, files):
    def write(path, body):
        path = d / path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body)
        path.chmod(0o600)
    write('defaults', files[DEFAULTS])
    write('run/capacity-check', '17 100\n')
    write('run/kernel-check', '17 100\n')
    (d/'sys/block').mkdir(parents=True)
    for i, disk in enumerate(('sdx','sdy')):
        rd = 'sys/md0/md/rd'+str(i)
        dest = 'sys/devices/qk/ata%d/host/block/%s' % (i,disk)
        write('dev/'+disk, '')
        write(dest+'/diskseq', '%d\n' % (20+i))
        write(dest+'/device/iotmo_cnt', '0\n')
        write(dest+'/queue/rotational', '1\n')
        write(dest+'/'+disk+'3/partition', '3\n')
        write(rd+'/state', 'in_sync\n')
        (d/rd/'block').symlink_to(d/dest/(disk+'3'))
        (d/'sys/block'/disk).symlink_to(d/dest)
        write('run/scsi-timeouts-'+disk, '%d 0\n' % (20+i))
    due, counter, changed, kernel = fragments(files)
    # Private 0600 files owned by the account running this fixture. No privilege.
    private = fn(files[LIB], 'private_file')
    need(private.count('$3==0 && $4==0') == 1, 'private_file')
    private = private.replace('$3==0 && $4==0', '$3==%d && $4==%d' % (os.getuid(), os.getgid()))
    ata = fn(files[TOPO], 'ata_partition_disk')
    need(ata.count('[ -b ') == 1, 'ata')
    preamble = r'''set -eu
umask 077
export LC_ALL=C
runtime=$PWD/run sys=$PWD/sys dev=$PWD/dev
array=$sys/md0 array_name=md0 generation=17
notify=false
''' + files[SETTINGS] + '''
storage_defaults=$PWD/defaults storage_policy=$PWD/no-override
''' + private + fn(files[LIB],'atomic_line') + fn(files[TOPO],'read_attribute') + ata.replace('[ -b ', '[ -f ') + fn(files[TOPO],'ata_member')
    write('test.sh', preamble + due + counter + changed + r'''
if [ "$1" = branch ]; then
    uptime=$2
    kernel_check_minutes=1
''' + kernel + r'''
    exit 0
fi
load_storage_settings
printf 'policy %s %s\n' "$kernel_check_minutes" "$capacity_check_minutes"
for minute in 1 2 5; do
    for gap in 59 60 61 119 120 121 299 300 301; do
        uptime=$((100+gap))
        if metric_due kernel-check "$minute"; then due=1; else due=0; fi
        printf '%s %s %s\n' "$minute" "$gap" "$due"
    done
done
uptime=159
for mode in different reversed malformed extra short empty absent; do
    case "$mode" in
      different) printf '16 100\n' >"$runtime/kernel-check" ;;
      reversed) printf '17 160\n' >"$runtime/kernel-check" ;;
      malformed) printf '17 -\n' >"$runtime/kernel-check" ;;
      extra) printf '17 100 x\n' >"$runtime/kernel-check" ;;
      short) printf '17 100' >"$runtime/kernel-check" ;;
      empty) : >"$runtime/kernel-check" ;;
      absent) rm "$runtime/kernel-check" ;;
    esac
    if metric_due kernel-check 1; then echo "$mode due"; else exit 1; fi
done
printf '17 100\n' >"$runtime/kernel-check"
for uptime in 159 160 219 220 279 339 399 400; do
    k=0 c=0
    if metric_due kernel-check "$kernel_check_minutes"; then
        k=1
        atomic_line "$runtime/kernel-check" "$generation" "$uptime"
    fi
    if metric_due capacity-check "$capacity_check_minutes"; then
        c=1
        atomic_line "$runtime/capacity-check" "$generation" "$uptime"
    fi
    printf 'step %s %s %s\n' "$uptime" "$k" "$c"
done
''')


def expected():
    rows = ['policy 1 5']
    rows.extend(f'{n} {gap} {int(gap >= n*60)}' for n in (1,2,5) for gap in (59,60,61,119,120,121,299,300,301))
    rows.extend(k+' due' for k in ('different','reversed','malformed','extra','short','empty','absent'))
    k = c = 100
    for now in (159,160,219,220,279,339,399,400):
        kd, cd = now-k >= 60, now-c >= 300
        rows.append(f'step {now} {int(kd)} {int(cd)}')
        if kd:
            k = now
        if cd:
            c = now
    return rows


def process_counts(raw):
    """Only successful process creations. Ignore threads and the initial exec."""
    waiting, born, called = {}, {}, Counter()
    root = int(raw.split()[0])
    for line in raw.splitlines():
        p, rest = line.split(maxsplit=1)
        p = int(p)
        if rest.endswith('<unfinished ...>'):
            need(p not in waiting, 'overlapping syscalls')
            waiting[p] = rest.removesuffix('<unfinished ...>')
            continue
        if rest.startswith('<... '):
            need(p in waiting, 'missing syscall')
            rest = waiting.pop(p) + rest.split(' resumed>',1)[1]
        m = re.search(r' = (\d+)$', rest)
        if not m:
            continue
        if rest.startswith(('clone(', 'clone3(', 'fork(', 'vfork(')) and 'CLONE_THREAD' not in rest:
            pid = int(m[1])
            need(pid > 0 and pid not in born, 'process identity')
            born[pid] = p
        if rest.startswith('execve(') and p != root:
            name = re.match(r'execve\("[^"]+", \["([^"]+)"', rest)
            need(name and int(m[1]) == 0, 'exec parse')
            called[Path(name[1]).name] += 1
    need(not waiting and all(parent in born or parent == root for parent in born.values()), 'unattached process')
    return {'tasks':len(born), 'exec_after_launch':dict(called)}


def run(files, shell, trace):
    with TemporaryDirectory(dir='.') as tmp:
        d=Path(tmp).resolve()
        setup(d,files)
        def execute(*args, tr=False):
            cmd = ['strace','-qq','-f','-e','trace=process','-o','calls'] if tr else []
            proc = sp.run(cmd+shell+['sh','test.sh',*args], cwd=d, capture_output=True, text=True, timeout=15)
            need(proc.returncode == 0, (proc.returncode, proc.stderr[-250:]))
            return proc.stdout.splitlines()
        rows = execute('matrix')
        need(rows == expected(), 'threshold or policy divergence')
        output = {}
        for gap in (59,60,61):
            (d/'run/kernel-check').write_text('17 100\n')
            before = {p.name:p.stat().st_ino for p in (d/'run').iterdir()}
            execute('branch', str(100+gap), tr=trace)
            updated = sorted(p.name for p in (d/'run').iterdir() if before.get(p.name) != p.stat().st_ino)
            expected_files = ['kernel-check','scsi-timeouts-sdx','scsi-timeouts-sdy'] if gap >= 60 else []
            need(updated == expected_files, ('publication',updated))
            need((d/'run/kernel-check').read_text() == '17 %d\n' % (100+gap if gap >= 60 else 100), 'stamp')
            entry = {'updated':updated}
            if trace:
                raw = (d/'calls').read_text()
                entry.update(process_counts(raw))
                need(entry['tasks'] == (2 if gap < 60 else 36), 'task count')
            output[gap] = entry
        return output


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('repo',type=Path)
    parser.add_argument('--images',type=Path,nargs=2)
    parser.add_argument('--arm',nargs=2,type=Path,metavar=('QEMU_ARM','ROOT'))
    parser.add_argument('--trace',action='store_true')
    args=parser.parse_args()
    sources=[extract(args.repo,commit,args.images[i] if args.images else None) for i,commit in enumerate(COMMITS)]
    need(fragments(sources[0]) == fragments(sources[1]),'branch changed')
    need(all(sources[0][f] == sources[1][f] for f in PATHS if f != EVENTS),'shared inputs changed')
    result={'fit_allowed':False,'p1_files_match':bool(args.images),'matrix':expected(),
            'fragment_sha256':[sha(f.encode()) for f in fragments(sources[0])],
            'inputs':{k:{name:sha(s.encode()) for name,s in src.items()} for k,src in zip(COMMITS,sources)}}
    engines = {'host':[shutil.which('busybox')]}
    if args.arm:
        emu, root = (p.resolve() for p in args.arm)
        engines['arm'] = [str(emu), '-cpu','arm926','-L',str(root),str(root/'bin/busybox')]
    for label, shell in engines.items():
        results=[run(src,shell,args.trace) for src in sources]
        need(results[0] == results[1], 'mismatch between arms')
        result[label] = results[0]
    result["runtime_sha256"] = {"host_busybox":sha(Path(engines["host"][0]).read_bytes())}
    if args.arm:
        result["runtime_sha256"].update(qemu_arm=sha(emu.read_bytes()), arm_busybox=sha((root/'bin/busybox').read_bytes()))
    print(json.dumps(result,sort_keys=True,indent=2))


if __name__ == '__main__':
    main()
