#!/bin/sh
# Optional user-local Ubuntu tools, kept outside the desktop distribution.
# Run from manager/ with a directory of packages already downloaded via APT.
set -eu
dest="$PWD/dist/host-tools"
mkdir -p "$dest/bin"
for name in device-tree-compiler dropbear-bin libfdt1 libtomcrypt1 libtommath1; do
    set -- "$1" "$1/${name}_"*amd64.deb
    [ "$#" = 2 ]
    test "$(dpkg-deb -f "$2" Package)" = "$name"
    apt-cache show "$name" | grep -Fx "SHA256: $(sha256sum "$2" | cut -d' ' -f1)" >/dev/null
    dpkg-deb -x "$2" "$dest"
done
for name in dtc fdtget fdtput dropbearkey; do
    cat > "$dest/bin/$name" <<'WRAPPER'
#!/bin/sh
root=$(dirname "$(dirname "$0")")
LD_LIBRARY_PATH="$root/usr/lib/x86_64-linux-gnu" exec "$root/usr/bin/$(basename "$0")" "$@"
WRAPPER
    chmod 755 "$dest/bin/$name"
done
cat >dist/RevivalManager <<'RUN'
#!/bin/sh
root=$(cd "$(dirname "$0")" && pwd)
PATH="$root/host-tools/bin:$PATH" exec "$root/revival-manager/revival-manager" "$@"
RUN
chmod 755 dist/RevivalManager
