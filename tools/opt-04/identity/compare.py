"""Fresh exec cost of fingerprint() and output equivalence on synthetic WWIDs."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import resource
import shutil
import subprocess as sp
import tempfile

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
HEALTH = REPO / "buildroot/full-system/storage-health-native"
BASE = "0e5b5064e5a1bcd48c7fad2f4c060167e79d7d52"
SHA = "2bb37f474de42a83220b94f2d6d64215b7ce983b4aa84aeeb673b98099b1c58e"
VALID = ("naa.50014ee201230003", "t10.TestDisk_001-A. ")
IMAGE = "bfbc1f3f0bfc10fc9ff207bb485934a61af4394a116b252335ed2ffcb13caebe"
FILES = {
    "lib/libresolv.so.2": "2849b563a5d40e1485059e18e054ae91e94fe018d83083bd44f235cd40b7b63d",
    "lib/libm.so.6": "41968d94b99473f9f039be764040ba1ac313bb80001595c86f8de3e6c4854237",
    "usr/lib/libnettle.so.8.10": "1daa3b8a7dc50a3f2ccb391d99de44c898f4b5eef7b65a4f7a20579868e180f8",
    "lib/ld-linux.so.3": "daaa066fce352eaee6434b2407a34c09c9dca7f5568fa939f8714a8803c23950",
    "lib/libc.so.6": "e30f3a0e7476f722a283f638ecdbf8d40d1e822db6651d0bc8e1e10f30522a25",
    "bin/busybox": "2140553f24b1b34d1e29cba688e003dab85dca619bee1d67102a1e748979a897",
}


def root(image, work):
    if not image.is_file() or image.is_symlink() or sha256(image.read_bytes()).hexdigest() != IMAGE:
        raise ValueError("p1")
    for name,pin in FILES.items():
        data = sp.run(["debugfs","-R","cat /"+name,image],check=True,capture_output=True).stdout
        if sha256(data).hexdigest() != pin:
            raise ValueError(name)
        dst = work/name
        dst.parent.mkdir(exist_ok=True,parents=True)
        dst.write_bytes(data)
        dst.chmod(0o700)
    for name,target in (("usr/lib/libnettle.so.8","libnettle.so.8.10"),
                        ("usr/bin/sha256sum","../../bin/busybox")):
        stat = sp.run(["debugfs","-R","stat /"+name,image],check=True,capture_output=True,text=True)
        if f'Fast link dest: "{target}"' not in stat.stdout:
            raise ValueError(name)
        (work/name).parent.mkdir(exist_ok=True,parents=True)
        (work/name).symlink_to(target)


def variant(old, crypto=False):
    current = (HEALTH/"health.c").read_text()
    start, stop = "static void fingerprint(", "static bool ordinary("
    segment = current[current.index('#include "identity.h"'):current.index(stop,current.index(start))]
    if crypto:
        # Same hex conversion. Only replace the provider for the host comparison.
        header = (HEALTH/"identity.h").read_text().replace("<nettle/sha2.h>", "<openssl/sha.h>")
        i = header.index("    uint8_t hash[")
        j = header.index("    for (size_t i")
        header = header[:i] + """    unsigned char hash[SHA256_DIGEST_LENGTH];
    if (!SHA256((const unsigned char *)wwid, strlen(wwid), hash))
        return false;
""" + header[j:]
        segment = segment.replace('#include "identity.h"',header)
    return old[:old.index(start)] + segment + old[old.index(stop,old.index(start)):]


def probe(work, name, body, ld, arm):
    source = work / (name + ".c")
    if arm:
        # No binfmt or shell wrapper. Exercise the original fork/pipe and p1 applet.
        old = 'execvp(argv[0],argv);'
        if body.count(old) != 1:
            raise ValueError("exec fixture")
        body = body.replace(old, '''if (!strcmp(argv[0],"sha256sum") && !argv[1])
            execl(getenv("EMU"),"qemu-arm","-cpu","arm926","-L",getenv("ROOT"),
                  "-0","sha256sum",getenv("APPLET"),(char *)NULL);''')
    source.write_text("#define main entry\n" + body + '\n#include "probe.c"\n')
    sp.run([arm[0] if arm else "cc", "-O2", "-std=c11", "-Werror", "-Wall", "-Wextra", "-Wformat=2",
            "-fstack-protector-strong", "-I", HEALTH, "-I", HERE,
            source, "-o", work/name, *ld], check=True)
    return work/name


def vectors():
    yield "", ""
    yield VALID
    yield VALID[::-1]
    yield VALID[0], VALID[0]
    yield "", VALID[0]
    yield VALID[0], ""
    for n in (12, 55, 56, 63, 64, 65, 119, 120, 127, 128):
        yield "eui." + "a"*(n-4), "eui." + "A"*(n-4)


def expected(pair):
    def row(value, i):
        if not value or pair[0] == pair[1]:
            return f"v{101+i} \n"
        h = sha256(value.encode()).hexdigest()
        return f"w{h} {h}\n"
    return "".join(row(v,i) for i,v in enumerate(pair)).encode()


def invoke(exe, pair, work, arm):
    env = dict(PATH=str(work),LC_ALL="C")
    if arm:
        env.update(EMU=str(arm[1]),ROOT=str(work),APPLET=str(work/"bin/busybox"))
    prefix = [arm[1],"-cpu","arm926","-L",work] if arm else []
    p = sp.run([*prefix,exe,*pair], stdout=sp.PIPE, stdin=sp.DEVNULL, env=env)
    if p.returncode != (4 if pair[0]=="bbl" else 0):
        raise RuntimeError((pair,p.returncode))
    return p.stdout


def compare(work, headers, runs, arm):
    raw = sp.check_output(["git","show",BASE+":"+str((HEALTH/"health.c").relative_to(REPO))],cwd=REPO)
    if sha256(raw).hexdigest() != SHA:
        raise ValueError("unexpected baseline")
    src = raw.decode()
    old = probe(work, "ref", src, [], arm)
    targets = [old]
    flags = ["-DHEALTH_NETTLE"]
    if arm:
        root(arm[2],work)
        flags += ["-L", work/"usr/lib"]
    else:
        (work/"sha256sum").symlink_to(shutil.which("busybox"))
        targets.append(probe(work, "crypto", variant(src,True),[ *flags, "-lcrypto"], arm))
    if headers:
        flags += ["-I",headers]
    targets.append(probe(work, "nettle", variant(src),[*flags,"-l:libnettle.so.8"], arm))
    pairs = list(vectors())
    for pair in pairs:
        for exe in targets:
            if invoke(exe, pair, work, arm) != expected(pair):
                raise ValueError((pair,exe.name))
    bbl = ("bbl", str(work/"absent"))
    if len({invoke(exe,bbl,work,arm) for exe in targets}) != 1:
        raise ValueError("bbl differs")
    result = dict(valid_pairs=len(pairs), per_batch=runs, cpu_us_per_exec={},
                  p1=IMAGE if arm else None, platform="qemu-arm-user" if arm else "host")
    for case,args in (("hash2", VALID),("fallback",("","")),("bbl_unknown",bbl)):
        vals = result["cpu_us_per_exec"][case] = {}
        for exe in targets + targets[::-1]:
            cpu = resource.getrusage(resource.RUSAGE_CHILDREN)
            for _ in range(runs):
                invoke(exe, args, work, arm)
            end = resource.getrusage(resource.RUSAGE_CHILDREN)
            us = (end.ru_utime+end.ru_stime-cpu.ru_utime-cpu.ru_stime)*1e6/runs
            vals.setdefault(exe.name, []).append(round(us,1))
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--headers",type=Path)
    cli.add_argument("--arm",type=Path,nargs=3,metavar=("CC","QEMU","P1"))
    cli.add_argument("--runs",type=int,default=16)
    args = cli.parse_args()
    with tempfile.TemporaryDirectory() as work:
        print(json.dumps(compare(Path(work),args.headers,args.runs,args.arm), indent=2))
