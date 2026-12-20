#!/bin/bash
# New, private output. Never operate on a live filesystem or physical device.
set -euo pipefail
umask 077
here=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$here/../../.." && pwd)
r4=$(realpath -e "$1")
kernel=$(realpath -e "$2")
out=$(realpath -m "$3")
: "${KIT:?}" "${UTIL:?}" "${CC:?}" "${HEADERS:?}" "${PATCHELF:?}"
test -f "$r4"
test "$(sha256sum <"$r4"|cut -d' ' -f1)" = 65c00ffdad2cb00efa58563571c1eae24d9935d3dbcceafa3640c78368f345fc
test "$(sha256sum <"$PATCHELF"|cut -d' ' -f1)" = 11aaea069965f9a384f4d9c09ddf93fa99a9a3a634560a9e6efa726a60a75d7e
if [[ $# != 3 && ( $# != 4 || $4 != --r5 ) ]]; then exit 2; fi
mkdir "$out"
tmp=$(mktemp -d "$out/.stage-XXXXXXXX")
trap 'rm -rf -- "$tmp"' EXIT
cd "$tmp"
export PYTHONDONTWRITEBYTECODE=1
mkdir pre full
debugfs -R 'rdump / pre' "$r4" 2>pre.log
bash "$here/stage.sh" "$tmp/resident" "$tmp/pre"
build() {
    local id=$1
    shift
    python3 -B "$here/assemble.py" "$r4" "$out/$id.ext4" "$tmp/resident" "$@"
}
build S0
profiles=(X0 X1)
if [[ ${4-} == --r5 ]]; then profiles=(); fi
for id in "${profiles[@]}"; do
    (cd "$kernel/$id" && sha256sum --quiet -c SHA256SUMS)
    build "$id" --modules "$kernel/$id/modroot"
done
debugfs -R 'rdump / full' "$out/S0.ext4" 2>full.log
install_s1=$repo/buildroot/full-system/samba-s1/install.py
python3 -B "$install_s1" "$tmp/full" "$CC" "$PATCHELF" --headers "$HEADERS" --overlay "$tmp/s1" >overlay.sha256
cmp overlay.sha256 "$here/s1.sha256"
build S1 --overlay "$tmp/s1"
# Exercise the non-overlay installer with the service scripts as packaged.
cd full
install -m755 "$repo/buildroot/full-system/revival-smb-read-only" usr/sbin/
install -m755 "$repo/buildroot/full-system/discovery/revival-discovery" usr/sbin/
C_INCLUDE_PATH="$HEADERS" python3 -B "$install_s1" "$tmp/full" "$CC" "$PATCHELF"
sha256sum -c "$here/s1.sha256"
sha256sum -c usr/share/revival/samba-s1/SHA256SUMS
python3 -B "$repo/buildroot/full-system/workload/launch-audit.py" "$tmp/full" \
    --require-overlay storage --require-overlay media > "$out/launch-audit.log"
(cd "$out" && sha256sum *.ext4 *.json launch-audit.log >SHA256SUMS)
