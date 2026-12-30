def restart(cmd, opts, kw):
    # The outer boot owns the tmpfs disks through all three QEMU processes.
    paths = [out.parent]  # overwritten below by validated member paths
    paths = []
    for idx in range(4):
        arg, = [s for s in opts if s.startswith('id=md%d,file=' % idx)]
        path = Path(arg.split('file=')[1].split(',')[0].split(':')[-1])
        b.check(path.is_file() and out in path.parents and path.name == f'member{idx}', 'private')
        paths.append(path)
    for n in (1, 2):
        check_stop()
        before = {f.name:b.sha(f) for f in paths}
        if n == 2:
            b.check(before == after, 'disk continuity')
        opt = opts.copy()
        opt[opt.index('-append')+1] += f' residual.boot={n}'
        opt[opt.index('-D')+1] = str(out/f'trace{n}')
        console=out/f'console{n}'
        with console.open('x') as log:
            g=l.exact(cmd,opt,**kw)
            g.logfile_read=log
            try:
                g.expect(r'# $',timeout=25)
                g.sendline("export PATH=/bin:/sbin:/usr/bin:/usr/sbin; mount -t proc proc /proc && mount -t sysfs sysfs /sys && mount -t tmpfs tmpfs /tmp && mount -t tmpfs tmpfs /run && mount -o ro,noload /dev/sdf /mnt && sh -e /mnt/guest.sh LDMIA-U fault0 raid1 2 1.0")
                g.expect(r'# $')
                g.sendline('sync; umount /mnt; poweroff -f')
                g.expect('System halted instead', timeout=12)
            finally:
                g.close(force=True)
        after = {f.name:b.sha(f) for f in paths}
        b.write(out/f'media{n}.json',dict(before=before,after=after,console=sha(console)))
        b.check('FINISH rc=0' in console.read_text() and f'RESTART {n}' in console.read_text(),'leg %d'%n)
    check_stop()
    before = {f.name:b.sha(f) for f in paths}
    b.check(before == after, 'final continuity')
    b.write(out/'media3.json',dict(before=before))
    opts[opts.index('-append')+1] += ' residual.boot=3'
    return l.exact(cmd,opts,**kw)

def check_stop():
    for path in (here.parent, out.parent, Path(sys.argv[6])):
        b.check(not (path/'STOP').exists(), 'STOP')
