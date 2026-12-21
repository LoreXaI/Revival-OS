# SPDX-License-Identifier: GPL-3.0-or-later
"""Pure generation, no transport. Shell v3 plus optional generation checks."""
from pathlib import Path
from hashlib import sha256

HERE=Path(__file__).resolve().parent
PREFIX="set -eu\nwhile IFS= read -r seq; do\n"


def need(ok,key):
    if not ok:
        raise ValueError(key)


def pin(directory,name,key):
    raw=(Path(directory)/name).read_bytes()
    need(sha256(raw).hexdigest()==key,name)
    return raw.decode("ascii")


def guard(body,root=""):
    need(root in ("","./mock"),"root")
    # 8 and 9 are already in use during listener checks.
    old="""        trap 'rc=$?; if test "$rc" -ne 0; then echo "$seq fail=$stage,$rc"; fi' 0\n"""
    marker="        printf '%s %s%s obs="
    need(body.count(old)==body.count(marker)==1 and "7<" not in body,"gate anchors")
    start='''        area=@ROOT@/run/revival-storage-protection
        settled() {
            test -x "$area" &&
            test ! -e "$area/pending" && test ! -L "$area/pending" &&
            test ! -e "$area/overflow" && test ! -L "$area/overflow"
        }
        stable() {
            test ! -L "$area/gate" && test -f "$area/gate" &&
            test /proc/self/fd/7 -ef "$area/gate" && settled
        }
        finish() {
            rc=$?
            if test "$rc" -ne 0; then
                if ! stable; then stage=storage; rc=1; fi
                echo "$seq fail=$stage,$rc"
            fi
        }
        trap finish 0
        settled || exit 1
        test ! -L "$area/gate" && test -f "$area/gate" || exit 1
        exec 7<"$area/gate"
'''.replace("@ROOT@",root)
    end='''        stage=storage
        stable || exit 1
        exec 7<&-
'''
    return body.replace(old,start).replace(marker,end+marker)


def adapt(legacy,channel,profile,*,protocol=HERE.parent/"protocol"):
    need(profile in ("stock","functional") and channel in ("irq","health"),"contract")
    need(legacy.startswith(PREFIX) and legacy.endswith("\ndone\n") and
         legacy.count(PREFIX)==1 and "./mock" not in legacy,"legacy")
    if channel=="irq":
        need("stage=interrupts\n" in legacy and "storage_guard" not in legacy,"irq")
        return legacy
    for anchor in ("listener() {","prod=$(cat ","\nstorage_guard\n","health=$(awk"):
        need(legacy.count(anchor)==1,anchor)
    listener=pin(protocol,"listener-v3.sh","e8292b5ad806c5da074bb116ce894c359ba66c48436308b9b775c30ab5a3ca39")
    awk=pin(protocol,"active.awk","11c9617fedd1d993bc354daaf6c575aa22e9f96df1b91e5346fe0c716c9d4270")
    code=legacy[:legacy.index("listener() {")]+listener+legacy[legacy.index("prod=$(cat "):]
    lines=code.splitlines()
    for prefix in ("prod=$(","prod_sig=$(","isolated_sig=$("):
        ix=[i for i,line in enumerate(lines) if line.startswith(prefix)]
        need(len(ix)==1,prefix)
        lines[ix[0]]+=" || exit 1"
    code="\n".join(lines)+"\n"
    left=code.index("            BEGIN {",code.index("health=$(awk"))
    right=code.index("        test ",left)
    code=code[:left]+awk.replace("./mock/sys/","/sys/")+"        ' /run/revival-storage-health/protection-input) || exit 1\n\n"+code[right:]
    need("./mock" not in code,"fixture leaked")
    return code if profile=="stock" else guard(code)


HEADER = r'''set -eu
read -r id_stat </proc/$$/stat
id_rest=${id_stat##*) }
set -- $id_rest
test "$#" -ge 20
printf 'a=%s,%s ' "$$" "${20}"
'''
BOOT = r'''set -eu
export LC_ALL=C PATH=/usr/sbin:/usr/bin:/sbin:/bin
payload=
line_count=0
while test "$line_count" -lt 341; do
    IFS= read -r line
    payload="$payload$line
"
    test "${#payload}" -le 14425
    line_count=$((line_count + 1))
done
test "${#payload}" -eq 14425
sum=$(printf '%s' "$payload" | sha256sum)
test "${sum%% *}" = bb59818a01a268e1b132ccf12427e6be6245ceb06a797b4d8962cc40cc3a7e54
exec /bin/sh -c "$payload"
'''

VALIDATE = '''    case "$seq" in ''|*[!0-9]*) exit 2;; esac
'''


def anchored(header, body):
    # The supervisor polls before dispatch. The first valid request alone
    # may emit an anchor. Keep the PID and start ticks of the persistent ash.
    need(header==HEADER,"unknown header")
    need(body.startswith(PREFIX+VALIDATE) and body.count(PREFIX)==1,"request loop")
    setup,emit=header.rsplit("\n",2)[:2]
    frame='''    test "$seq" = "$guard_next" || exit 2
    if test "$guard_next" = 1; then
        @EMIT@
    fi
    guard_next=$((guard_next + 1))
'''.replace("@EMIT@",emit)
    need("guard_next" not in body,"reserved name")
    return setup+"\nguard_next=1\n"+body.replace(PREFIX+VALIDATE,PREFIX+VALIDATE+frame)


def bootstrap(header,body):
    payload=anchored(header,body).encode("ascii")
    need(len(payload)<=32768 and payload.endswith(b"\n") and b"\r" not in payload and b"\0" not in payload,"payload")
    cmd=BOOT
    cmd=cmd.replace("341;",str(payload.count(b"\n"))+";").replace("14425",str(len(payload)))
    cmd=cmd.replace("bb59818a01a268e1b132ccf12427e6be6245ceb06a797b4d8962cc40cc3a7e54",sha256(payload).hexdigest())
    need(len(cmd)<8000,"bootstrap")
    return cmd,payload
