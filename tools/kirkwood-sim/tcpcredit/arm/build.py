"""Reproduce the two production compile commands in a private workspace."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess

from patch import PINS
import extras

HERE = Path(__file__).resolve().parent
IP = Path('net/ipv4')
LAYOUT = ('sizeof(struct tcp_sock)', '__alignof__(struct tcp_sock)',
          'offsetof(struct tcp_sock, rcvq_space)', 'offsetof(struct tcp_sock, window_clamp)',
          'offsetof(struct tcp_sock, rcv_wnd)', 'offsetof(struct sock, sk_daddr)',
          'offsetof(struct sock, sk_rcv_saddr)', 'offsetof(struct sock, sk_num)',
          'offsetof(struct sock, sk_family)', 'offsetof(struct sock, sk_dport)',
          'L1_CACHE_BYTES')
SYMBOLS = ('tcp_init_buffer_space', 'tcp_rcv_space_adjust', '__tcp_select_window',
           'revival_tc_set', 'tcp_select_window', '__tcp_transmit_skb')


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def overlay(source, dest, files):
    dest.mkdir()
    for path in source.iterdir():
        name = path.name
        item = files.get(name)
        if isinstance(item, dict):
            overlay(path, dest/name, item)
        elif item:
            shutil.copyfile(item, dest/name)
        else:
            (dest/name).symlink_to(path)


def run(*args, **kwargs):
    return subprocess.check_output(args, text=True, **kwargs)


def require(ok, label):
    if not ok:
        raise ValueError(label)


def command(archive, inputs, name, cross):
    line = (archive/'obj'/IP/('.'+name+'.o.cmd')).read_text().splitlines()[0]
    argv = shlex.split(line.split(' := ', 1)[1].replace(str(archive/'src'), str(inputs)))
    require(argv[0] == cross+'gcc' and argv[-4:] ==
            ['-c', '-o', str(IP/(name+'.o')), str(inputs/IP/(name+'.c'))], 'Kbuild path')
    return argv


def symbols(obj, cross):
    info = {}
    listing = run(cross+'objdump', '-dr', obj)
    obj.with_suffix('.asm').write_text(listing)
    for symbol in SYMBOLS:
        block = re.search(r'^[0-9a-f]+ <'+symbol+r'>:\n(.+?)(?:\n\n|\Z)', listing, re.M | re.S)
        if not block:
            continue
        inst = re.findall(r'^\s*[0-9a-f]+:\s+[0-9a-f]{8}\s+([^\n]+)', block[1], re.M)
        info[symbol] = dict(insns=sum(not i.startswith('.') for i in inst),
                            loads=sum(i.startswith(('ldr','ldm')) for i in inst),
                            stores=sum(i.startswith(('str','stm')) for i in inst),
                            frame=next((i.split(';')[0].strip().replace('\t',' ')
                                        for i in inst[:8] if i.startswith(('push','stmdb'))), None))
    sizes = [int(x) for x in run(cross+'size', obj).splitlines()[1].split()[:3]]
    return dict(sha256=digest(obj), bytes=dict(zip(('text','data','bss'),sizes)), functions=info)


def iproute(lab, dest):
    parser = lab/'opt-03/a/bb/busybox-1.37.0/networking/libiproute/iproute.c'
    parts = parser.read_text().splitlines()
    require(parts[511] == '#if 0' and parts[661] == '#endif', 'BusyBox route metric block')
    text = '\n'.join(parts[512:661])
    require(all('RTAX_'+s in text for s in ('WINDOW','INITRWND')), 'metric block')
    images = {}
    for key, path in [('combined-8','c/combined-8'), ('rc2','a/rc2/release')]:
        p1 = lab/'smart-final-01'/path/'candidate.ext4'
        def inspect(request):
            return subprocess.check_output(['debugfs','-R',request,p1],
                                           text=True, stderr=subprocess.STDOUT)
        require('Fast link dest: "../bin/busybox"' in inspect('stat /sbin/ip'), 'ip link')
        bb = dest/('busybox-'+key)
        inspect('dump /bin/busybox '+str(bb))
        require(digest(bb) == '2140553f24b1b34d1e29cba688e003dab85dca619bee1d67102a1e748979a897', 'BusyBox')
        strings = run('strings', bb).splitlines()
        images[key] = dict(p1=digest(p1),busybox=digest(bb),
                           version=next(s for s in strings if s.startswith('BusyBox v')),
                           options=next(s.strip() for s in strings if 'OPTIONS := [mtu' in s))
    return dict(parser=digest(parser), images=images)


def build(lab, dest):
    archive = lab/'eth-06/a/napi96/a'
    base = lab/'raid1-read-03/c-b/micro'
    target = base/'kernel/target'
    s = base/'source'
    dest.mkdir()
    os.environ['TMPDIR'] = str(dest)
    cross = os.environ['CROSS_COMPILE']
    files = [archive/'obj/.config', archive/'notes', target/'original.h', target/'original.c']
    require(digest(files[0]) == 'e6f1dd0846f208efe38330dc95c6bc0ce3b46c450e68a847b108ae424d547d06', 'H3 config')
    for leaf in ('tcp_input', 'tcp_output'):
        files += [archive/'obj'/IP/(leaf+'.o'), archive/'obj'/IP/('.'+leaf+'.o.cmd')]
    source_files = [s/p for p in ('include/linux/tcp.h', 'include/net/tcp.h',
                    'net/ipv4/tcp_input.c', 'net/ipv4/tcp_output.c', 'net/ipv4/tcp_minisocks.c',
                    'net/ipv4/tcp.c', 'net/ipv4/af_inet.c', 'net/ipv4/tcp_ipv4.c',
                    'net/sunrpc/svcsock.c', 'net/socket.c')]
    pins = {str(f.relative_to(lab)):digest(f) for f in files+source_files}
    report = dict(iproute=iproute(lab,dest),gcc=run(cross+'gcc','-dumpfullversion').strip(), sources=pins, variants={})
    for mode in ('ref','c1','c2','dual','trace','direct'):
        work = dest/mode
        work.mkdir()
        (work/IP).mkdir(parents=True)
        for directory in ('include','arch/arm/include/generated'):
            link = work/directory
            link.parent.mkdir(exist_ok=True,parents=True)
            link.symlink_to(archive/'obj'/directory)
        inputs = work/'src'
        overlay(s,inputs,{'include':{'linux':{'fs.h':target/'original.h'}},
                          'mm':{'readahead.c':target/'original.c'},
                          'net':{'ipv4':{n:s/IP/n for n in PINS}}})
        variant = report['variants'][mode] = {}
        for n in PINS:
            name = Path(n).stem
            (inputs/IP/n).write_text(extras.variant(n, (s/IP/n).read_bytes(), mode))
            args = command(archive, inputs, name, cross)
            if mode == 'trace':
                args.insert(1, '-DTCP_CREDIT_TRACE')
            run(*args, cwd=work)
            obj = work/IP/(name+'.o')
            if mode == 'ref':
                require(digest(obj) == digest(archive/'obj'/IP/obj.name), 'REF '+name)
            variant[name] = symbols(obj, cross)
        fields = '\n'.join(f'char arm_offset_{i}[1+({expr})];' for i,expr in enumerate(LAYOUT))
        (work/'layout.c').write_text('#include <net/tcp.h>\n'+fields+'\n')
        run(*args[:-4], '-c','-o','layout.o','layout.c',cwd=work)
        result = {LAYOUT[int(field)]:int(value,16)-1 for value,field in re.findall(
            r'\b([0-9a-f]+) B arm_offset_(\d+)', run(cross+'nm','-S',work/'layout.o'))}
        require(len(result)==len(LAYOUT) and report.setdefault('layout',result)==result,'layout')
        if mode not in ('ref', 'trace'):
            report.setdefault('host_arm_vectors',{})[mode] = extras.test(work,mode,cross,os.environ['QEMU'])
    report['hypothetical_cpu_pp'] = {str(events): {
        str(cost):round(100*cost*events/1_600_000_000, 6) for cost in (20,50,100)}
        for events in (4000, round(110*1048576/1448))}
    return report


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('lab', type=Path)
    cli.add_argument('dest', type=Path)
    opt = cli.parse_args()
    print(json.dumps(build(opt.lab.resolve(), opt.dest.resolve()), indent=2, sort_keys=True))
