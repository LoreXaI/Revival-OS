#!/bin/bash
# Observer only, never for a target build.
set -euo pipefail
umask 077
here=$(realpath "$(dirname "$0")")
root=$1
mkdir "$root"
cp -a "$J/guest/src" "$root/src"
cd "$root/src"
patch --batch --forward --fuzz=0 -p1 < "$K/tools/kirkwood-sim/asym01/rxcopy/guest/RX-COUNT.patch"
cat >> lib/iov_iter.c <<'END'
EXPORT_SYMBOL_GPL(rxwatch);
EXPORT_SYMBOL_GPL(rxholes);
END
python3 -B - <<'PY'
from pathlib import Path
f=Path('net/sunrpc/svcsock.c')
s=f.read_text()
a='if (rx_write_shape(hdr, head, want - head))'
assert s.count(a)==1
s=s.replace(a,a+''' {
			static size_t seen;

			if (seen != head) {
				seen = head;
				pr_info("RXHEAD %zu\\n", head);
			}''').replace('else if (mode == 2)','} else if (mode == 2)')
f.write_text(s)
PY
bash "$here/../build.sh" "$root" guest
