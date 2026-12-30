"""Loopback Firefox -> management.cgi -> test broker -> synthetic RAID guest."""
import argparse
import json
import os
from pathlib import Path
import runpy
import shutil
import socket
import subprocess as sp
import tempfile
import threading
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
suite = runpy.run_path(str(HERE/'test.py'))
ROOT = suite['ROOT']
API, Preview, Fixture, helpers = (suite[k] for k in ('API','Preview','Fixture','helpers'))
WEB = ROOT/'buildroot/package/revival-lan-observer'


def build(work, headers):
    assert os.getuid() and os.getuid() == os.geteuid()
    for name in ('jansson.h', 'jansson_config.h'):
        shutil.copyfile(headers/name, work/name)
    source = (WEB/'web-session.c').read_text()
    def section(start, end):
        return source[source.index(start):source.index(end)]
    (work/'lookup.inc').write_text(section('#define WEB_SESSION_COUNT', 'static time_t login_window') + section('static time_t current_time', 'static int wait_child') + '''
static int published(char *unused) {
    (void)unused;
    return open("/dev/null", O_RDONLY);
}
static bool verify_account(const char *name, const char *password, struct account_identity *identity) {
    *identity = (struct account_identity){.uid=3001,.administrator=admin};
    return !strcmp(name,"fixture") && !password;
}
''' + section('static bool same_identity', 'bool web_file_principal'))
    flags = ['cc','-std=c11','-O2','-Wall','-Wextra','-Werror','-I.', '-I'+str(WEB)]
    sp.run(flags+['-DREVIVAL_ADMIN_RUNTIME="."',WEB/'management-cgi.c','-lcrypto','-o','cgi'],cwd=work,check=True)
    sp.run(flags+['-DREVIVAL_NATIVE_WEB',HERE/'bridge.c','-l:libjansson.so.4','-lcrypto','-o','bridge'],cwd=work,check=True)


class Chain:
    def __init__(self, work, layout):
        self.work, self.layout = work, layout
        self.lock = threading.Lock()
        self.timeline = []
        self.failure = None

    def request(self, method, query='', body=b'', role='admin', origin='https://fixture.invalid',
                marker='1', content='application/json'):
        with self.lock:
            env = dict(SCRIPT_NAME=API, QUERY_STRING=query, REQUEST_METHOD=method,
                       HTTP_COOKIE='' if role=='absent' else '__Host-revival-session='+'a'*64, REVIVAL_WEB_AUTH='1',
                       HTTP_ORIGIN=origin, HTTP_HOST='fixture.invalid', HTTP_X_REVIVAL_ADMIN=marker,
                       CONTENT_TYPE=content, CONTENT_LENGTH=str(len(body)))
            route = None
            with socket.socket(socket.AF_UNIX,socket.SOCK_SEQPACKET) as listener:
                address = self.work/'admin.sock'
                listener.bind(str(address))
                listener.listen(1)
                listener.settimeout(4)
                try:
                    with sp.Popen(['./cgi'],cwd=self.work,env=env,stdin=sp.PIPE,stdout=sp.PIPE) as cgi:
                        try:
                            cgi.stdin.write(body)
                            cgi.stdin.flush()
                            origin_ok = origin=='https://fixture.invalid' and marker=='1' and content=='application/json'
                            if role!='absent' and (method=='GET' or origin_ok):
                                client,_ = listener.accept()
                                parent, child = socket.socketpair(socket.AF_UNIX,socket.SOCK_SEQPACKET)
                                with client,parent,child,sp.Popen(['./bridge',str(child.fileno()),role],
                                        cwd=self.work,stdin=client,pass_fds=(child.fileno(),)) as broker:
                                    try:
                                        child.close()
                                        client.close()
                                        parent.settimeout(5)
                                        packet=parent.recv(4096)
                                        if packet:
                                            action, payload = packet.split(b'\0',1)
                                            route=action.decode('ascii')
                                            assert payload==body and role=='admin'
                                            rc, data = self.layout(route, payload)
                                            parent.sendall(bytes([rc])+data)
                                        assert broker.wait(5)==0
                                    finally:
                                        parent.close()
                                        if broker.poll() is None:
                                            broker.kill()
                            response,_=cgi.communicate(timeout=5)
                            assert cgi.returncode==0
                        finally:
                            if cgi.poll() is None:
                                cgi.kill()
                finally:
                    address.unlink()
            header, data = response.split(b'\r\n\r\n',1)
            assert b'Cache-Control: no-store' in header
            status=int(header.split()[1])
            parsed=json.loads(data)
            row=(query or 'status',role,route,status,len(data), (parsed.get('job') or {}).get('phase'))
            self.timeline.append(row)
            print(*row,flush=True)
            return status, parsed


def exercise(cmd, chain):
    def js(text):
        return cmd('/execute/sync',{'script':'const q=id=>document.getElementById("bbl-"+id);'+text,'args':[]})

    def wait(expr):
        try:
            helpers['eventually'](lambda: js('return !!('+expr+')'),timeout=20)
        except AssertionError:
            print(js('return [location.pathname, q("state")?.textContent,q("feedback")?.textContent]'))
            raise

    def send():
        js('q("plan").click()')
        wait('q("confirm")?.open')
        assert js('return q("commit").disabled && !q("backup").checked && !q("code").value')
        js('''q("backup").click();
              q("code").value=q("code-label").textContent.match(/[0-9a-f]{12}/)[0];
              q("code").dispatchEvent(new Event("input",{bubbles:true}));
              q("commit").click();q("commit").click();''')

    def login_again():
        wait('location.search==="?expired=1" && document.getElementById("login-form")')
        assert not js('return sessionStorage.getItem("revival.bbl-pending")')
        js('''const f=document.getElementById("login-form");f.elements.username.value="fixture";
              f.elements.password.value="example";f.requestSubmit()''')
        wait('q("plan") && document.querySelector("#storage-smart .smart-disk")')

    Fixture.session_username = 'fixture'
    js('sessionStorage.setItem("revival.native-session","admin:fixture")')
    cmd('/url',{'url':js('return location.origin')+'/#storage/disks'})
    wait('document.querySelector("#storage-smart .smart-disk")')
    chain.expire_at = 'commit'
    send()
    login_again()
    assert chain.timeline[-1][1:4] == ('expired',None,401)
    assert not any(row[2]=='commit' for row in chain.timeline)
    chain.expire_at = None
    js("""window.sent=0;
          const original=window.fetch;
          window.fetch=(url,options)=>{
            if(url==="/api/storage-layout?action=commit") window.sent++;
            return original(url,options)
          };""")
    send()
    if chain.drop:
        wait('q("feedback")?.textContent.includes("Esito da verificare") && !q("refresh").disabled')
        assert js('return q("plan").disabled && !!sessionStorage.getItem("revival.bbl-pending")')
    else:
        wait('q("feedback")?.dataset.phase && !q("refresh").disabled')
    assert js('return window.sent')==1
    print('JS commit x1', flush=True)
    chain.expire_at = 'status'
    js('q("refresh").click()')
    login_again()
    assert chain.timeline[-1][1:4] == ('expired',None,401)
    chain.expire_at = None
    js('q("refresh").click()')
    wait('q("feedback")?.dataset.phase==="prepared" && !q("export").hidden')
    assert js('return q("state").dataset.status==="ready" && !sessionStorage.getItem("revival.bbl-pending")')
    results=[row[3] for row in chain.timeline if row[2]=='commit']
    assert results==[202] or (chain.drop and results==[202,409])
    assert chain.job == chain.latest and chain.job
    assert chain.failure is None
    print('PASS 401 prima del commit e dopo 202, due accessi, un solo job, stato ed export disponibili')


def browser(work, layout, drop=False):
    data = suite['base']['sample']()
    data.update(storage_alert=None)
    data['storage_health']['raid'].update(state='healthy',bbl=dict(status='clear'))
    data['storage_protection'].update(mode='normal',reason=None)
    data['storage_protection']['arrays'][0].update(tolerance_remaining=1,bbl=dict(status='clear'))
    chain = Chain(work,layout)
    chain.drop = drop
    assert chain.request("GET",role="absent")[0]==403
    chain.expire_at = None
    for role in ('viewer','expired'):
        assert chain.request('GET',role=role)[0]==401
    for kwargs in (dict(origin='https://other.invalid'),dict(marker=''),dict(content='text/plain')):
        assert chain.request('POST','action=commit',b'{}',**kwargs)[0]==403
    assert all(row[2] is None for row in chain.timeline)
    get,post=Preview.do_GET,Preview.do_POST
    def dispatch(self):
        url=urlsplit(self.path)
        if url.path!=API:
            return (get if self.command=='GET' else post)(self)
        try:
            role='admin'
            if not Fixture.authenticated or url.query.removeprefix('action=')==chain.expire_at or (
                    not url.query and chain.expire_at=='status'):
                Fixture.authenticated=False
                role='expired'
            if self.command=='POST':
                assert self.headers['Origin']=='http://'+self.headers['Host']
            body=self.rfile.read(int(self.headers.get('Content-Length',0)))
            code,result=chain.request(self.command,url.query,body,role,
                marker=self.headers.get('X-Revival-Admin',''),content=self.headers.get('Content-Type',''))
            if code==202:
                chain.job=result['job']['id']
                if chain.drop:
                    print('DROP 202',flush=True)
                    self.close_connection=True
                    return
            if code==200 and not url.query and result.get('job'):
                chain.latest=result['job']['id']
            self.write(code,result)
        except Exception as e:
            chain.failure=e
            raise
    Preview.do_GET=Preview.do_POST=dispatch
    try:
        with helpers['browser_session'](work/'public') as command:
            exercise(command,chain)
    finally:
        Preview.do_GET,Preview.do_POST=get,post
        if chain.failure:
            raise chain.failure


def synthetic(action, body):
    if action=='status':
        assert not body
        job=getattr(synthetic,'job',None)
        result=dict(Fixture.layout,job=job,managed=dict(state='mounted',access='read-only',
           members=suite['MEMBERS'],array_uuid=suite['UUID'],filesystem_uuid=suite['FS'],
           bbl='ready' if job else 'unknown',bbl_export=bool(job)))
    elif action=='plan':
        assert json.loads(body)==dict(mode=suite['MODE'],revision=Fixture.layout['revision'],disks=[])
        result=suite['plan']
    else:
        plan=suite['plan']
        assert action=='commit'
        assert json.loads(body)==dict(plan_id=plan['plan_id'],confirmation=plan['confirmation'],backup=True)
        if hasattr(synthetic,'job'):
            return 3,b'{"message":"Piano consumato"}\n'
        result=dict(schema=1,job=suite['job'])
        synthetic.job=dict(suite['job'],phase='prepared')
    return 0,json.dumps(result).encode()+b'\n'


if __name__=='__main__':
    os.umask(0o077)
    parser=argparse.ArgumentParser()
    parser.add_argument('headers',type=Path)
    parser.add_argument('--drop',action='store_true')
    parser.add_argument('--guest',nargs=6,type=Path,metavar=('LAB','V','LCD','OUTPUT','SEED','EXTRA'))
    args=parser.parse_args()
    if not __debug__ or not os.getuid():
        parser.error('run as an ordinary user, with assertions enabled')
    with tempfile.TemporaryDirectory() as tmp:
        work=Path(tmp)
        build(work,args.headers)
        (work/'public').mkdir()
        helpers['dashboard']['build_public'](work/'public',packages=True,media=True)
        if args.guest:
            bridge=runpy.run_path(str(HERE/'serial_guest.py'))
            bridge['run'](work,lambda layout:browser(work,layout,args.drop),*(p.resolve() for p in args.guest))
        else:
            browser(work,synthetic,args.drop)
