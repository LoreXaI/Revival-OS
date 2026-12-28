# SPDX-License-Identifier: GPL-3.0-or-later
"""Read-only replay of the 96 skbuff translation unit. Never link, load or boot."""
from hashlib import sha256
from pathlib import Path
import argparse
import json
import os
import shlex
import struct
import subprocess

PINS = {
    ".config":"e6f1dd0846f208efe38330dc95c6bc0ce3b46c450e68a847b108ae424d547d06",
    "include/generated/autoconf.h":"942cd756bdc0dc52f2da696a3e74fe5fd8184e777d344487fb0827990bb40a47",
    "net/core/skbuff.o":"8600a9a61ffdb31bd539edc0c29ccba1bed2b64254abb025b46e60ed768a0573",
}
KIT="8753aeb4cb1dd0a606d899ade4aa7a28f24e6b627808a97a394b85085f6eab60"
DEPS="3724d45a07046a754955d361dd0d1a375528ff9c6d81579e1ab902a5689fc10e"
FLAGS="706458d463a44e6e02c8b7163c50246f28e9d5b926faa9e2be04cb8883551467"
PROBE="e27ed843c295bc3909072e26493ef840bdde5fa082215c7bc2ee98bcda4a6324"
GCC="ae384bb386a61a51921951ea0b3157d17dfefd1d77f73572c775710af15c5a00"
OBJCOPY="0b7f70b745a1b3729a9ec95b2bd2de01727db5394ea9077beed07f95ddd74e58"
GUEST="ed59108b6379a6a653fc606c1b31b413d5cba8561e95b57659e504c5c10c1e33"
FIELDS=("pointer cache_line sk_buff skb_shared_info aligned_sk_buff aligned_shared_info "
        "max_tcp_header gro_max_head_pad tcp_head_align small_head_size small_head_cache_size "
        "truesize_zero end_offset initial_truesize tcp_truesize").split()


def check(ok, label):
    if not ok:
        raise ValueError(label)


def digest(f):
    return sha256(f.read_bytes()).hexdigest()


def pin(f, expected):
    check(digest(f)==expected, f.name)


def prepare(build, src, kit):
    for name,value in PINS.items():
        pin(build/name,value)
    for name,value in kit["artifacts"].items():
        pin(build.parent/name,value)
    saved=(build/"net/core/.skbuff.o.cmd").read_text().splitlines(keepends=True)
    cc,flags=saved[0].split(" := ",1)[1].split(" ",1)
    old=Path(shlex.split(flags)[-1]).parents[2]
    check(old==build.parent/"src","source root")
    normal=flags.replace(str(old),"LINUX")
    check(sha256(normal.encode()).hexdigest()==FLAGS,"Kbuild flags")
    # 96 changes only ext4/sysfs and mv643xx relative to H3. Verify every
    # source dependency here. The exact generated headers remain in each obj.
    paths={Path(line.strip().removesuffix(' \\')).relative_to(old)
           for line in saved if line.strip().startswith(str(old)+"/")}
    paths.add(Path("net/core/skbuff.c"))
    deps=sha256()
    for path in sorted(paths):
        check(".." not in path.parts,"dependency")
        deps.update(f"{path} {digest(src/path)}\n".encode())
    check(len(paths)==771 and deps.hexdigest()==DEPS,"H3 source set")
    cc=Path(cc)
    copy=cc.with_name("arm-linux-objcopy")
    pin(cc,GCC)
    pin(copy,OBJCOPY)
    args=[x.replace(str(old),str(src)) for x in shlex.split(flags)]
    check(args[0]=="-Wp,-MMD,net/core/.skbuff.o.d","dependency output")
    check(args[-4:]==["-c","-o","net/core/skbuff.o",str(src/"net/core/skbuff.c")],"output")
    return cc,copy,args[1:-4]


def trial(build, src, probe, out, kit):
    out.mkdir(mode=0o700)
    cc,copy,args=prepare(build,src,kit)
    env={"LC_ALL":"C","PATH":"/usr/bin:/bin","TMPDIR":str(out)}
    # -Os can decline inlining. Preserve the flags and the whole original
    # translation unit. Add a private identical copy of the initializer body
    # marked always_inline solely to evaluate constants in the probe.
    code=(src/"net/core/skbuff.c").read_text()
    start=code.index("static inline void __finalize_skb_around(")
    original=code[start:code.index("\n}",start)+2]
    clone=original.replace("static inline void __finalize_skb_around(",
                           "static __always_inline void evaluate_head(")
    adapted=out/"probe.c"
    adapted.write_text(clone+"\n"+probe.read_text().replace("__finalize_skb_around(", "evaluate_head("))
    steps=[[cc,*args,"-c","-o",out/"control.o",src/"net/core/skbuff.c"],
           [cc,*args,"-c","-o",out/"probe.o","-include",src/"net/core/skbuff.c",adapted],
           [copy,"-O","binary","-j",".mem04",out/"probe.o",out/"layout.bin"]]
    with (out/"commands.log").open("x") as log:
        for i,command in enumerate(steps):
            print(shlex.join(map(str,command)),file=log,flush=True)
            subprocess.run(command,check=True,cwd=build,env=env,stdout=log,stderr=log)
            if i==0:
                pin(out/"control.o",PINS["net/core/skbuff.o"])
    data=(out/"layout.bin").read_bytes()
    check(len(data)==60,".mem04 length")
    prepare(build,src,kit)
    return dict(adapted=digest(adapted),control=digest(out/"control.o"),object=digest(out/"probe.o"),
                section=data.hex(),binary=sha256(data).hexdigest(),
                bytes=dict(zip(FIELDS,struct.unpack("<15I",data),strict=True)))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("napi96","h3_source","layout_c","out"):
        parser.add_argument(name,type=Path)
    opt=parser.parse_args()
    base,src,probe,out=map(lambda p:p.resolve(),(opt.napi96,opt.h3_source,opt.layout_c,opt.out))
    os.umask(0o077)
    pin(base/"kit/candidate.json",KIT)
    pin(probe,PROBE)
    kit=json.loads((base/"kit/candidate.json").read_bytes())
    for tree in (base,src,probe.parent):
        check(not out.is_relative_to(tree),"output inside input")
    out.mkdir(mode=0o700)
    samples=[trial(base/k/"obj",src,probe,out/k,kit) for k in ("a","b")]
    check(samples[0]==samples[1],"independent trees disagree")
    result=dict(kit=KIT,artifacts=kit["artifacts"],inputs=PINS,normalized_flags=FLAGS,
                source_771=DEPS,probe=PROBE,compiler=GCC,objcopy=OBJCOPY,
                independent_builds=["a","b"],result=samples[0],guest_section=GUEST,
                section_matches_guest=samples[0]["binary"]==GUEST,
                scope="static compiler constants only; dynamic allocation path unobserved")
    (out/"result.json").write_text(json.dumps(result,sort_keys=True,indent=2)+"\n")
    print(result["result"]["bytes"],result["section_matches_guest"])


if __name__=="__main__":
    main()
