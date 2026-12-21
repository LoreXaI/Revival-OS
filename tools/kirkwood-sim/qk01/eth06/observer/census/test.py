"""Static v3 listener differential. Fake proc, loopback text only, no services."""
import hashlib
import json
import os
from pathlib import Path
import subprocess as sp
import sys
import tempfile

HERE=Path(__file__).resolve().parent
SHELL_SHA="e8292b5ad806c5da074bb116ce894c359ba66c48436308b9b775c30ab5a3ca39"
MAX_U64="18446744073709551615"
OVER_U64="18446744073709551616"
VALID=set("""
good failure_after_match limit_exact fd_max pid_min pid_max max_start max_inode
stat_max realistic_tcp tcp_noise duplicate_fd
""".split())
REJECT=set("""
failure_before_match no_match matching_last_newline over_limit bad_fd_name
hidden_fd_name oversize_fd_name wrong_executable overflowing_start wrong_stat_pid
extra_stat_line duplicate_socket zero_inode pid_one pid_too_high
fd_double_dot fd_named fd_empty fd_signed fd_zero_zero fd_too_many_digits fd_symlink
process_missing process_symlink pid_zero pid_zero_prefix pid_plus
stat_partial_next stat_symlink stat_too_long stat_missing stat_unterminated
stat_double_space stat_short start_zero start_zero_prefix start_plus start_bad
exe_unterminated exe_missing exe_regular inode_max_plus_one inode_zero_prefix inode_plus
inode_bad tcp_missing tcp_empty tcp_not_listening tcp_other_port tcp_other_addr
""".split())
assert not VALID.intersection(REJECT)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def make(root,port,case):
    pid={"pid_min":"2","pid_max":"4194304","pid_zero":"0","pid_one":"1",
         "pid_too_high":"4194305","pid_zero_prefix":"041","pid_plus":"+41"}.get(case,"41")
    start={"max_start":MAX_U64,"overflowing_start":OVER_U64,"start_zero":"0",
           "start_zero_prefix":"042","start_plus":"+42","start_bad":"42x"}.get(case,"42")
    inode={"max_inode":MAX_U64,"inode_max_plus_one":OVER_U64,"inode_zero_prefix":"091",
           "inode_plus":"+91","zero_inode":"0","inode_bad":"9x"}.get(case,"91")
    exe="/fixture/samba/alias" if port=="05A5" else "/fixture/smbd"
    addr="0100007F:"+port
    proc=root/pid
    fd=proc/"fd"
    fd.mkdir(parents=True)
    (root/"net").mkdir()
    tcp=root/"net/tcp"
    row=f"0 {addr} 0 0A 0 0 0 0 0 {inode}\n"
    if case=="realistic_tcp":
        row=("  sl  local_address rem_address   st tx_queue rx_queue tr tm->when retrnsmt   uid  timeout inode\n"
             f"   0: {addr} 00000000:0000 0A 00000000:00000000 00:00000000 00000000     0        0 {inode} 1 0 100 0 0 10 0\n")
    row={"tcp_empty":"","duplicate_socket":row*2,"tcp_not_listening":row.replace(" 0A "," 01 "),
         "tcp_other_port":row.replace(port,"FFFF"),"tcp_other_addr":row.replace("0100007F","00000000"),
         "tcp_noise":row.replace(" 0A "," 01 ")+row+row.replace(port,"FFFF")}.get(case,row)
    if case!="tcp_missing":
        tcp.write_text(row)
    link=proc/"exe"
    if case=="exe_regular":
        link.write_text(exe)
    elif case!="exe_missing":
        link.symlink_to({"wrong_executable":"/fixture/different","exe_unterminated":exe+"\n"}.get(case,exe))
    stat=proc/"stat"
    line=f"{pid} (smbd with ) parens)) S " + " ".join(["1"]*18) + f" {start} 1\n"
    if case in ("stat_max","stat_too_long"):
        length=4094+int(case=="stat_too_long")
        line=line[:-1]+"1"*(length+1-len(line))+"\n"
        assert len(line)==length+1
    line={"wrong_stat_pid":"42"+line[2:],"extra_stat_line":line+"\n",
          "stat_partial_next":line+"Z","stat_unterminated":line.rstrip("\n"),
          "stat_double_space":line.replace(" S "," S  "),"stat_short":f"{pid} (smbd) S 1\n"}.get(case,line)
    if case!="stat_missing":
        stat.write_text(line)
    found=f"socket:[{inode}]"
    other="socket:[50]"
    # Intentionally create 2 before 10. C-locale shell order is 0,1,10,2.
    links={"2":found,"1":other,"0":other,"10":other}
    if case=="failure_before_match":
        links["10"]=None
    if case=="failure_after_match":
        links.update({"10":found,"2":None})
    if case=="duplicate_fd":
        links["10"]=found
    if case=="matching_last_newline":
        links["2"]=found+"\n"
    if case=="no_match":
        links["2"]=other
    if case=="fd_empty":
        links={}
    if case=="fd_max":
        links={"2147483647":found}
    if case in ("limit_exact","over_limit"):
        links={str(i):other for i in range(1024+int(case=="over_limit"))}
        links["0"]=found
    extra={"bad_fd_name":"01","hidden_fd_name":".metadata","oversize_fd_name":"2147483648",
           "fd_double_dot":"..extra","fd_named":"Z","fd_signed":"+1","fd_zero_zero":"00",
           "fd_too_many_digits":"12345678910"}.get(case)
    if extra:
        links.update({"0":found,extra:other})
    for name,value in links.items():
        if value is None:
            (fd/name).touch() # readlink must fail, if and only if visited
        else:
            (fd/name).symlink_to(value)
    for key,item in (("process",proc),("stat",stat),("fd",fd)):
        if case==key+"_symlink":
            target=item.rename(root/("test-"+key))
            item.symlink_to(target)
    if case=="process_missing":
        proc.rename(root/"absent")
    return [pid,addr,exe], (f"{pid}:{start}:{inode}\n".encode() if case in VALID else b"")


def shell_body():
    src=HERE/"listener.sh"
    assert sha(src)==SHELL_SHA
    text=src.read_text().replace("/proc/$lp","$CENSUS_PROC/$lp").replace("/proc/net/tcp",'"$CENSUS_PROC/net/tcp"')
    # Only the current process's own open descriptors 8/9 use the kernel fs.
    text=text.replace("master=$CENSUS_PROC/$lp",'master="$CENSUS_PROC/$lp"')
    return ('set -efu\n'+text+'\nlistener "$@" || exit 1\n').encode()


def run(argv):
    if not __debug__ or not argv:
        sys.exit("python3 -B test.py TEST_BINARY | python3 -B test.py qemu-arm -cpu arm926 TEST_BINARY")
    binary=Path(argv[-1]).resolve(strict=True)
    argv=argv[:-1]+[str(binary)]
    body=shell_body()
    commands={"dash":["dash","-s","--"], "ash":["busybox","ash","-s","--"],
              "test":[*argv,"listener"]}
    seen=[]
    mismatches=[]
    for port in ("01BD","05A5"):
        for case in sorted(VALID|REJECT):
            with tempfile.TemporaryDirectory(dir=HERE,prefix='fixture-') as name:
                args,want=make(Path(name),port,case)
                env=dict(PATH=os.environ['PATH'],LC_ALL="C",CENSUS_PROC=name,TMPDIR=name)
                for role,cmd in commands.items():
                    result=sp.run([*cmd,*args],input=body if role!="test" else b"",
                                  cwd=name,env=env,capture_output=True,timeout=8)
                    ok=(result.returncode==0 if want else result.returncode>0)
                    if not ok or result.stdout!=want:
                        mismatches.append([port,case,role,result.returncode,result.stdout[:50].hex()])
                seen.append([port,case,want.decode()])
    print(json.dumps(dict(schema="sys01-static-listener-v1",binary_sha256=sha(binary),
        reference_sha256=SHELL_SHA, cases_sha256=hashlib.sha256(json.dumps(seen).encode()).hexdigest(),
        roles=list(commands),per_port=dict(accept=len(VALID),reject=len(REJECT)),
        per_role=len(seen),invocations=len(seen)*len(commands),mismatches=mismatches),sort_keys=True))
    return int(bool(mismatches))


if __name__=="__main__":
    sys.exit(run(sys.argv[1:]))
