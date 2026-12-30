#!/bin/bash
# Isolated test of the existing allocator retry, never run against target.
set -euo pipefail
umask 077
here=$(realpath "$(dirname "$0")")
root=$1
mkdir "$root"
cp -a "$J/guest/src" "$root/src"
cd "$root/src"
python3 -B - <<'PY'
from pathlib import Path
src = Path("net/sunrpc/svc_xprt.c")
text = src.read_text()
a = text.index("static bool svc_alloc_arg(")
b = text.index("for (filled = 0;", a)
c = text.index("if (ret > filled)", b)
ensure = text.index("rqstp->rq_page_end =", c)
text = text[:b]+"""/* Guest only. Exercise a bulk allocation returning a prefix,
         * then a call making no progress. The retry is unmodified. */
        static atomic_t injected = ATOMIC_INIT(0);
        bool test = false;
        int phase = 0;
        unsigned long k;
        if (pages >= 65 && rqstp->rq_pages[0] &&
            rqstp->rq_prog == 100003 && rqstp->rq_vers == 3 &&
            rqstp->rq_proc == 7) {
                for (k = 1; k <= 64 && !rqstp->rq_pages[k]; k++)
                        ;
                if (k == 65 && !atomic_cmpxchg(&injected, 0, 1)) {
                        test = true;
                        pr_warn("RXTEST holes=64\\n");
                }
        }
        for (filled = 0; filled < pages; filled = ret) {
                if (test && phase == 0) {
                        ret = alloc_pages_bulk_array(GFP_KERNEL, 9, rqstp->rq_pages);
                        if (ret == 9) {
                                phase = 1;
                                pr_warn("RXTEST prefix=9\\n");
                        }
                } else if (test && phase == 1) {
                        ret = filled;
                        phase = 2;
                        pr_warn("RXTEST no-progress\\n");
                } else {
                        ret = alloc_pages_bulk_array(GFP_KERNEL, pages, rqstp->rq_pages);
                }
                """+text[c:ensure]+"""if (test) {
                for (k = 0; k < pages && rqstp->rq_pages[k]; k++)
                        ;
                pr_warn("RXTEST recovered=%lu/%lu phase=%d\\n", k, pages, phase);
        }
        """+text[ensure:]
src.write_text(text)
PY
bash "$here/../build.sh" "$root" guest
cmp "$J/guest/native" "$root/native"
for file in nfsd.ko nfs.ko nfsv3.ko lockd.ko grace.ko; do
    cmp "$J/guest/$file" "$root/$file"
done
