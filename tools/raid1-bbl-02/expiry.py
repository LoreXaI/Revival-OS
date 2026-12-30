"""Simulate slow validation on disposable ARM926 media."""
import os, sys, shutil, tempfile, runpy
from pathlib import Path
here = Path(__file__).resolve().parent
sys.path.insert(0, str(here/"md"))
boot = runpy.run_path(str(here/'md/guest.py'))['boot']
lab, v, p1, dest, seed, extra = map(Path, sys.argv[1:])
os.umask(0o077)
prefix = (here/'job.sh').read_text().split('case "$scenario" in\n    resume|silent)')[0]
assert 'req=' in prefix and 'opt01.synthetic' in prefix
script = prefix + r"""
file=/run/revival-storage-layout/plan.json
mv "$bin/storage-bbl-meta" "$bin/meta-original"
cat >"$bin/storage-bbl-meta" <<'STUB'
#!/bin/sh
if test "$1" = plan; then
    touch /run/recheck-entered
    sleep 6
fi
exec /usr/libexec/revival/meta-original "$@"
STUB
chmod 755 "$bin/storage-bbl-meta"
end=$(($(cut -d. -f1 /proc/uptime) + 5))
sed -i "s/\"deadline\":[0-9]*/\"deadline\":$end/" "$file"
chmod 600 "$file"
if echo "{$req,\"backup\":true}" | $layout commit >/tmp/result; then
    echo EXPIRED-ACCEPTED
    exit 70
fi
cat /tmp/result
grep -q 'scaduto' /tmp/result
test -e /run/recheck-entered
test ! -e "$state/storage-layout-job.json"
test ! -e "$state/storage-layout-hold"
test ! -e "$state/storage-layout-integrity-pending"
(cd "$data" && sha256sum -c /mnt/payload.sha)
echo EXPIRED-REFUSED
"""
with tempfile.TemporaryDirectory() as work:
    k = Path(work)/'tools'
    shutil.copytree(extra, k)
    (k/'scenario').write_text('expiry\n')
    s = Path(work)/'case.sh'
    s.write_text(script)
    boot(lab,v,p1,dest,s,seed,k)
    assert 'EXPIRED-REFUSED' in (dest/'console').read_text().splitlines()
