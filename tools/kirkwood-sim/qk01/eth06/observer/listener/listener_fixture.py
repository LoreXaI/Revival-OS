"""Generate synthetic files in an empty private root. No live input."""
from pathlib import Path

PROD = '/usr/libexec/revival/samba-s1/smbd'
PRIVATE = '/run/revival-idle.XXXXXX/samba/revival-lab-smb'
ALIAS = 'revival-lab-smb'
LIB = '/usr/lib/revival/samba-cesa/libgnutls.so.30'
HEADER = '  sl  local_address rem_address   st tx_queue rx_queue tr tm->when retrnsmt   uid  timeout inode\n'
def tcp(port='01BD', state='0A', inode=2227, width=8, addr='12345678'):
    return (f'   0: {addr.zfill(width)}:{port} '+('0'*width)+f':0000 {state} 00000000:00000000 '
            f'00:00000000 00000000     0        0 {inode} 1 00000000\n')

def process(root, pid, name, group, start, exe, args=None):
    dest=Path(root)/'proc'/str(pid)
    dest.mkdir(parents=True,exist_ok=True)
    (dest/'stat').write_text(f'{pid} ({name}) S 1 {group} '+'0 '*16+str(start)+' 0 0 0\n')
    (dest/'comm').write_text(name+'\n')
    (dest/'cmdline').write_bytes(args if args is not None else (exe.encode()+b'\0' if exe else b''))
    if exe:
        (dest/'exe').symlink_to(exe)
    return dest

def create_listener(root):
    root=Path(root)
    managed=root/'run/revival-smb'
    managed.mkdir(parents=True,exist_ok=True)
    (managed/'managed.pid').write_text('2061\n')
    net=root/'proc/net'
    net.mkdir(parents=True,exist_ok=True)
    (net/'tcp').write_text(HEADER+tcp()+tcp('05A5',inode=123456))
    (net/'tcp6').write_text(HEADER.replace('rem_address','remote_address'))
    for pid,name,start,exe,inode in ((2061,'smbd',3716,PROD,2227),
                                    (12345,ALIAS,123456,PRIVATE,123456)):
        dest=process(root,pid,name,pid,start,exe)
        (dest/'fd').mkdir()
        for i in range(10,25):
            (dest/'fd'/str(i)).symlink_to(f'pipe:[{i}]')
        (dest/'fd/25').symlink_to(f'socket:[{inode}]')
        process(root,pid+1,name,pid,start+1,exe)
    (root/'proc/12345/maps').write_text('00001000-00002000 r-xp 00000000 00:01 123 '+LIB+'\n')
