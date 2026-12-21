# SPDX-License-Identifier: GPL-3.0-or-later
"""QK Samba functional overlap. Only fresh encrypted loopback-to-usernet fixtures."""
import argparse
from hashlib import sha256
from importlib.metadata import version
import json
import os
from pathlib import Path
import signal
import sys

sys.path.insert(0,str(Path.cwd()))
from eth06.qk_tcp import probe_window as q
from services import require
import smbclient
from smbprotocol.exceptions import SMBOSError
from smbprotocol.header import NtStatus

ROOT=q.services.DATA+'/qk'
TEMPLATE=q.services.TEMPLATE
# Four synthetic shares, two opposing policy pairs. No guest account is anonymous.
PROFILES=(('parentwrite',False,''), ('childread',True,'revival'),
          ('parentread',False,'@revival'), ('childwrite',True,''))
STEPS=(('parentwrite','create',b'A'), ('childread','get',b'A'),
       ('childread','update',None), ('parentwrite','update',b'B'),
       ('childread','get',b'B'), ('parentread','get',b'B'),
       ('parentread','update',None), ('childwrite','update',b'C'),
       ('parentread','get',b'C'), ('parentwrite','get',b'C'),
       ('data','get',None), ('childwrite','get',b'C'))
MODES={'create':'xb','update':'r+b','get':'rb'}
DATA=bytes(range(256))*16


def template():
    entries=[]
    for share,child,reader in PROFILES:
        lines=['['+share+']','    path = '+ROOT+('/leaf' if child else ''),
               '    server smb encrypt = required','    valid users = revival',
               '    guest ok = no','    read only = no','    force user = operator',
               '    force group = operator','    create mask = 0600','    force create mode = 0600']
        if reader:
            lines.append('    read list = '+reader)
        entries.extend(lines)
    return entries


def access(port,share,operation,marker):
    suffix='qk/leaf/item' if share=='data' else ('leaf/item' if share.startswith('parent') else 'item')
    unc=r'\\127.0.0.1'+'\\'+share+'\\'+suffix.replace('/','\\')
    print(share,operation,flush=True)
    try:
        with smbclient.open_file(unc, mode=MODES[operation], buffering=0,port=port) as handle:
            require(marker is not None, 'expected access denied')
            if operation=='get':
                require(handle.read(len(DATA)+2)==marker+DATA, 'contents')
            elif operation=='create':
                require(handle.write(marker+DATA)==len(DATA)+1, 'create')
            else:
                require(handle.write(marker)==1,'update')
    except SMBOSError as err:
        require(marker is None and err.ntstatus==NtStatus.STATUS_ACCESS_DENIED, 'SMB status '+hex(err.ntstatus))
        return dict(share=share,operation=operation,status='STATUS_ACCESS_DENIED')
    return dict(share=share, operation=operation,status='verified',contents_sha256=sha256(marker+DATA).hexdigest())


def experiment(ctx,stage):
    s=q.services.Services(q.scenario)
    s.setup(ctx)
    ctx.sh('test "$(id -u revival)" = 1000 && test "$(id -u operator)" = 37 && mkdir '+ROOT+'/leaf && chown operator:operator '+
           ROOT+'/leaf && chmod 0700 '+ROOT+'/leaf')
    ctx.sh("cp /run/qk.template /run/qk.shares")
    lines=template()
    for i in range(0,len(lines),7):
        appendix=" ".join("'"+line+"'" for line in lines[i:i+7])
        ctx.sh("printf '%s\\n' "+appendix+" >>/run/qk.shares")
    ctx.sh('mount --bind /run/qk.shares '+TEMPLATE)
    print('template ready',flush=True)
    hashes=s.smb(ctx,q.services.STOCK)
    print('server ready',flush=True)
    conf='/run/revival-smb/smb-read-only.conf'
    ctx.sh("testparm -s "+conf+" >/dev/null && grep -Fxq '    read list = @revival' "+conf+
           " && grep -Fxq '    read list = revival' "+conf)
    rows=[]
    try:
        session=smbclient.register_session('127.0.0.1', username='revival',
              password=s.auth.read_text().split('password=')[1].strip(),port=ctx.port,
              encrypt=True,connection_timeout=12)
        conn=session.connection
        require(session.encrypt_data and conn.dialect==q.Dialects.SMB_3_1_1 and
                conn.server_security_mode & 2,'SMB negotiation')
        for step in STEPS:
            row=access(ctx.port,*step)
            if step[1]=='create':
                ctx.sh('p='+ROOT+'/leaf/item && test "$(stat -c %u:%g:%a "$p")" = 37:37:600 && '
                       'qk_id=$(stat -c %d:%i "$p") && test -n "$qk_id"')
            if step[2] is not None:
                ctx.sh('test "$(stat -c %d:%i "$p")" = "$qk_id" && '
                       'sha256sum "$p" | grep -q "^'+row['contents_sha256']+'"')
            rows.append(row)
    finally:
        smbclient.reset_connection_cache()
        s.auth.unlink()
        s.stop_smb(ctx.sh)
    ctx.sh('test "$(stat -c %d:%i "$p")" = "$qk_id" && rm "$p" && rmdir '+ROOT+'/leaf && '
           'umount '+TEMPLATE+' && cmp '+TEMPLATE+' /run/qk.template && sync')
    experiment.info=dict(hashes=hashes,profile_sha256=sha256(json.dumps(template()).encode()).hexdigest(),
                         synthetic_template=True, authenticated_uid=1000, file_uid=37, file_gid=37,
                         file_mode='0600', directory_mode='0700',same_inode=True,encrypted=True,
                         dialect='SMB3.1.1', signing_required=True, restored=True, cases=rows)
    return []


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('out',type=Path)
    folder=parser.parse_args().out.resolve()
    os.umask(0o077)
    folder.mkdir(mode=0o700,exist_ok=False)
    os.environ['QK_TMPDIR']=str(folder)
    signal.signal(signal.SIGTERM,q.stop)
    signal.signal(signal.SIGALRM,q.stop)
    signal.alarm(120)
    paths, checked=q.inputs.check(q.LAB)
    sample=q.guest.acquire(paths,q.scenario,experiment)
    require(checked==q.inputs.check(q.LAB)[1],'input change')
    g=sample['guest']
    require(g['inputs_unchanged'] and g['closed'] and sample['storage']['released'],'closure')
    data=dict(id='QK-SMB-overlap',source_kind='emulated',fit_allowed=False,
              runner=sha256(Path(__file__).read_bytes()).hexdigest(),
              qk_inputs=sha256(Path('inputs.json').read_bytes()).hexdigest(),
              images=g['sha256'],samba=g['versions']['samba'],driver=g['driver'],
              client=version('smbprotocol'),base_verified=True,closed=True,released=True,
              scenario=q.scenario,service=experiment.info)
    (folder/'result.json').write_text(json.dumps(data,sort_keys=True,indent=2)+'\n')
    print('PASS',len(STEPS),'operations, cleanup and restore')


if __name__=='__main__':
    main()
