#!/bin/sh
set -eu

target=${1:?Usage: install-rtorrent-service.sh STAGED_ROOT}
[ "$#" -eq 1 ]
test -x "$target/usr/sbin/revival-rtorrent"
test -x "$target/usr/sbin/revival-raid-read-write"
here=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)

# Only rcS requests deferred start after a transient boot failure. Keep
# manual starts and ordinary recovery outside this opt-in.
init="$target/etc/init.d/rcS"
test -f "$init" && test -x "$init" && test ! -L "$init" || exit 1
base=fe972753ee864f1276a2242be93b45ef5854ce54ce828b0c68f51f833b92ae9f
patched=c202d087452aa5b47cf63732bd68257e89c74d440aa944b1a0e26026c60a17ce
digest=$(sha256sum < "$init")
case ${digest%% *} in
    "$base")
        next=$(mktemp "$init.XXXXXX")
        trap 'rm -f "$next"' EXIT
        patch --batch --fuzz=0 -o "$next" "$init" < "$here/rcS-rtorrent.patch"
        digest=$(sha256sum < "$next")
        test "${digest%% *}" = "$patched"
        chmod 0755 "$next"
        mv -f "$next" "$init"
        trap - EXIT
        ;;
    "$patched") ;;
    *) echo "Unexpected Buildroot rcS for rTorrent" >&2; exit 1 ;;
esac

install -D -m 0644 "$here/rtorrent-network.sh" "$target/usr/lib/revival/rtorrent-network.sh"
ln -sfn /usr/sbin/revival-rtorrent "$target/etc/init.d/S53revival-rtorrent"
