# SPDX-License-Identifier: GPL-3.0-or-later
"""Build a RAM-only user program and compare its ARM bodies to page.json."""
import hashlib
import sys
from pathlib import Path
from .. import page, DATA, sha, check, read

def build(linux, cc, qemu, out):
    out.mkdir(mode=0o700,parents=True)
    src=linux/"lib/bitmap.c"
    check(sha(src)==page.LINUX["lib/bitmap.c"])
    text=src.read_text()
    i=text.index("bool __bitmap_equal(")
    (out/"bitmap.inc").write_text("FN "+text[i:text.index("\n}",i)+2]+"\n")
    binary=out/"ram"
    path=Path(__file__).parent
    flags=[f for f in page.FLAGS if f!="-DEXTRACTED_MD"]
    page.run(cc,*flags,*page.ARM,"-I",out,path/"ram.c","-o",binary)
    od=cc.with_name(cc.name.removesuffix("gcc")+"objdump")
    for sym,digest in read(DATA/"page.json")["hashes"].items():
        words=page.body(od,binary,sym)
        code=b"".join(bytes.fromhex(w)[::-1] for w in words.values())
        check(hashlib.sha256(code).hexdigest()==digest,sym)
    (out/"asm.txt").write_text("".join(page.run(od,"-d","--disassemble="+sym,binary)
                                      for sym in (*page.NAMES,"__bitmap_equal")))
    dry=page.run(qemu,"-cpu","arm926",binary,"ram-v1")
    check(dry.startswith("RAM1 4611 160 1024\n") and dry.endswith("RAM1 DONE\n"))
    (out/"dry.txt").write_text(dry)
    print(sha(binary),binary.stat().st_size,"B")

if __name__=="__main__":
    build(*[Path(x).absolute() for x in sys.argv[1:]])
