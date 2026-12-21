"""Separate non-equivalence of v3 on incomplete or over-budget TCP input."""
import json
import os
from pathlib import Path
import subprocess as sp
import sys
import tempfile
from test import make, sha, shell_body, HERE

def main(argv):
    if not __debug__ or not argv:
        sys.exit("python3 -B limits.py TEST_BINARY | python3 -B limits.py qemu-arm -cpu arm926 TEST_BINARY")
    binary=Path(argv[-1]).resolve(strict=True)
    cmd=argv[:-1]+[str(binary),"listener"]
    controls={}
    for port in ("01BD","05A5"):
        with tempfile.TemporaryDirectory(dir=HERE,prefix='fixture-') as name:
            root=Path(name)
            args,want=make(root,port,"good")
            tcp=root/"net/tcp"
            row=tcp.read_bytes()
            noise=row.replace(b" 0A ",b" 01 ")
            env=dict(PATH=os.environ['PATH'],LC_ALL="C",CENSUS_PROC=name,TMPDIR=name)
            for case,input_data,allow in [
                    ("4096_rows",row+noise*4095,True),("4097_rows",row+noise*4096,False),
                    ("2047_bytes_with_lf",row[:-1].ljust(2046)+b"\n",True),
                    ("2048_bytes_with_lf",row[:-1].ljust(2047)+b"\n",False),
                    ("missing_lf",row[:-1],False)]:
                tcp.write_bytes(input_data)
                for role,cli in (("dash",["dash","-s","--"]),("ash",["busybox","ash","-s","--"]),("test",cmd)):
                    p=sp.run(cli+args,input=b"" if role=="test" else shell_body(),
                             cwd=root,env=env,capture_output=True,timeout=8)
                    ok=allow or role!="test"
                    assert p.stdout==(want if ok else b"") and p.returncode==int(not ok), (role,case)
                controls[case]=dict(shell=True,c=allow)
    print(json.dumps(dict(binary_sha256=sha(binary),ports=2,comparisons=10,controls=controls),sort_keys=True))

if __name__=="__main__":
    main(sys.argv[1:])
