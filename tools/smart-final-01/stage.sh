#!/bin/sh
# Run at the root of the experimental worktree. Only create a new lab tree.
set -eu
umask 077
: "${CC:?}" "${XCC:?}" "${JA:?}"
test "$#" = 4
dest=$1
adaptive=$2
builtin=$3
verifier=$4
mkdir "$dest"
dest=$(realpath "$dest")
h=buildroot/full-system
u=buildroot/package/revival-lan-observer
sh ui/phase4/stage-smart-final.sh "$dest/ui"
for mode in normal passive; do
    mkdir "$dest/$mode"
    power=0
    if [ "$mode" = passive ]; then power=1; fi
    REVIVAL_POWER_NATIVE=$power sh "$h/install-storage-health.sh" "$dest/$mode" "$CC"
done
sh "$h/storage-maintenance/install-storage-maintenance.sh" "$dest/normal" "$CC"
# Reference for OPT alone: stock shell lifecycle, same sampler installation.
mkdir "$dest/ref"
git archive 0e5b5064 -- buildroot/full-system | tar -xf - -C "$dest/ref"
mkdir "$dest/stock"
sh "$dest/ref/$h/install-storage-health.sh" "$dest/stock" "$CC"
for mode in core builtin opt combined admin; do mkdir "$dest/$mode"; done
for elf in smartctl smartd; do
    install -Dm755 "$builtin/$elf" "$dest/builtin/usr/sbin/$elf"
    install -Dm755 "$adaptive/$elf" "$dest/core/usr/sbin/$elf"
done
cp -a "$dest/ui/usr" "$dest/core"
for f in usr/sbin/revival-storage-maintenance usr/sbin/revival-storage-health usr/libexec/revival/health-compat.sh; do
    (cd "$dest/normal" && cp --parents -p "$f" "$dest/core")
done
for f in usr/sbin/revival-storage-health-c usr/lib/revival/storage-smart.sh; do
    (cd "$dest/normal" && cp --parents -p "$f" "$dest/opt")
done
for f in fan-sensors.sh thermal-checkpoint.sh; do
    mode=644; if [ "$f" = thermal-checkpoint.sh ]; then mode=755; fi
    install -Dm$mode "buildroot/thermal-autonomy/stable/$f" "$dest/opt/usr/libexec/revival/thermal/$f"
done
sh "$h/smart-admin/install.sh" "$dest/admin" "$XCC" "$verifier"
d=$dest/admin/usr/libexec/revival-observer
mkdir -p "$d"
"$XCC" -std=c11 -O2 -Wall -Wextra -Werror -s -DREVIVAL_NATIVE_WEB \
    "$u/admin-broker.c" "$u/web-session.c" "$JA/lib/libjansson.a" -lcrypto -lcrypt -o "$d/admin-broker"
"$XCC" -std=c11 -O2 -Wall -Wextra -Werror -s "$u/management-cgi.c" -lcrypto -o "$d/management.cgi"
chmod 755 "$d/"*
for layer in core opt admin; do cp -a "$dest/$layer/." "$dest/combined/"; done
cp -a "$dest/combined" "$dest/native"
for f in usr/libexec/revival/storage-power usr/sbin/revival-storage-health-c; do
    (cd "$dest/passive" && cp --parents -p "$f" "$dest/native")
done
# Minimal, bootable recovery layer. Also the only file in the sealing overlay.
install -Dm755 "$dest/normal/usr/sbin/revival-storage-maintenance" "$dest/pause/usr/sbin/revival-storage-maintenance"
