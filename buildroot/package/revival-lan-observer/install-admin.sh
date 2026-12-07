#!/bin/sh
# Stage the observer's authenticated administration overlay in a private image root.
set -eu
[ "$#" -eq 2 ] || { printf '%s\n' 'Usage: install-admin.sh STAGING_ROOT ARM_CC' >&2; exit 2; }
root=$(realpath -e -- "$1")
cc=$(realpath -s -- "$2")
here=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
repo=$(CDPATH='' cd -- "$here/../../.." && pwd)
test "$root" != / && test -x "$cc"
build=$(mktemp -d)
trap 'rm -r -- "$build"' EXIT
trap 'exit 1' HUP INT TERM
set -- -ljansson
if [ -n "${REVIVAL_CONFIG_JANSSON:-}" ]; then
    set -- -I"$REVIVAL_CONFIG_JANSSON/include" "$REVIVAL_CONFIG_JANSSON/lib/libjansson.a"
fi
"$cc" -std=c11 -O2 -Wall -Wextra -Werror -DREVIVAL_NATIVE_WEB \
    "$here/admin-broker.c" "$here/web-session.c" "$@" -lcrypto -lcrypt -o "$build/admin-broker"
"$cc" -std=c11 -O2 -Wall -Wextra -Werror "$here/web-session-cgi.c" -o "$build/web-session.cgi" -lcrypto
"$cc" -std=c11 -O2 -Wall -Wextra -Werror "$here/web-files-cgi.c" "$@" -o "$build/web-files.cgi" -lcrypto
"$cc" -std=c11 -O2 -Wall -Wextra -Werror "$here/web-certificate.c" -o "$build/web-certificate" -lcrypto
"$cc" -std=c11 -O2 -Wall -Wextra -Werror "$here/web-tls-identity.c" -o "$build/web-tls-identity" -lcrypto
"$cc" -std=c11 -O2 -Wall -Wextra -Werror "$here/admin-cgi.c" -o "$build/admin.cgi" -lcrypto
"$cc" -std=c11 -O2 -Wall -Wextra -Werror "$here/config-cgi.c" -o "$build/config.cgi" -lcrypto
"$cc" -std=c11 -O2 -Wall -Wextra -Werror "$here/management-cgi.c" -o "$build/management.cgi" -lcrypto
bins="admin-broker web-session.cgi web-files.cgi web-certificate web-tls-identity admin.cgi config.cgi management.cgi"
if [ "${REVIVAL_AMULE_RUNTIME:-0}" = 1 ]; then
    curl_opts=
    if [ -n "${REVIVAL_AMULE_CURL_SYSROOT:-}" ]; then
        curl_opts=$(realpath -e -- "$REVIVAL_AMULE_CURL_SYSROOT")
    fi
    "$cc" -std=c11 -O2 -Wall -Wextra -Werror \
        ${curl_opts:+--sysroot="$curl_opts"} \
        "$here/amule-gateway.c" "$@" -lcurl -lcrypto -o "$build/amule-gateway.cgi"
    bins="$bins amule-gateway.cgi"
fi
for bin in $bins; do
    readelf -h "$build/$bin" | grep -Eq 'Machine:[[:space:]]+ARM'
    install -D -m 0755 "$build/$bin" "$root/usr/libexec/revival-observer/$bin"
done
manager=$repo/buildroot/full-system/config
if [ -n "${REVIVAL_CONFIG_JANSSON:-}" ]; then
    jansson=$(realpath -e -- "$REVIVAL_CONFIG_JANSSON")
    "$cc" -std=c11 -O2 -Wall -Wextra -Werror -I"$here" -I"$jansson/include" \
        "$manager/revivalctl.c" "$jansson/lib/libjansson.a" -lcrypto -o "$build/revivalctl"
else
    "$cc" -std=c11 -O2 -Wall -Wextra -Werror -I"$here" "$manager/revivalctl.c" \
        -ljansson -lcrypto -o "$build/revivalctl"
    if [ ! -e "$root/usr/lib/libjansson.so.4" ]; then
        library=$("$cc" -print-sysroot)/usr/lib/libjansson.so.4
        readelf -h "$library" | grep -Eq 'Machine:[[:space:]]+ARM'
        install -D -m 0644 "$library" "$root/usr/lib/libjansson.so.4"
    fi
fi
readelf -h "$build/revivalctl" | grep -Eq 'Machine:[[:space:]]+ARM'
install -D -m 0755 "$build/revivalctl" "$root/usr/sbin/revivalctl"
install -D -m 0755 "$repo/buildroot/full-system/revival-system-update" "$root/usr/sbin/revival-system-update"
sh "$repo/buildroot/full-system/install-network-control.sh" "$root" "$cc" "${REVIVAL_CONFIG_JANSSON:-}"
sh "$repo/buildroot/full-system/access/install-access.sh" "$root" "$cc" "${REVIVAL_CONFIG_JANSSON:-}"
access=$repo/buildroot/full-system/access
"$cc" -std=c11 -O2 -Wall -Wextra -Werror -I"$here" \
    "$access/revival-files.c" "$access/file-operations.c" "$access/media-move.c" "$@" -o "$build/revival-files"
readelf -h "$build/revival-files" | grep -Eq 'Machine:[[:space:]]+ARM'
install -D -m 0755 "$build/revival-files" "$root/usr/libexec/revival/revival-files"
sh "$repo/buildroot/full-system/remote-access/install-remote-access.sh" "$root" "$cc" \
    "${REVIVAL_CONFIG_JANSSON:-}" ${REVIVAL_TELNET_BUSYBOX:+"$REVIVAL_TELNET_BUSYBOX"}
sh "$repo/buildroot/full-system/storage-layout/install-storage-layout.sh" "$root" "$cc" \
    "${REVIVAL_CONFIG_JANSSON:-}" "${REVIVAL_STORAGE_UTIL_LINUX:-}"
for schema in "$manager"/domains/*.json; do
    filename=${schema##*/}
    adapter=${filename%.json}
    install -D -m 0644 "$schema" "$root/usr/libexec/revival/config/domains/$filename"
    install -D -m 0755 "$manager/adapters/$adapter" "$root/usr/libexec/revival/config/adapters/$adapter"
done
sh "$manager/install-platform-config.sh" "$root"
install -D -m 0644 "$manager/data-policy.sh" "$root/usr/lib/revival/config-data-policy.sh"
install -D -m 0644 "$repo/buildroot/thermal-autonomy/stable/fan-policy.sh" "$root/usr/libexec/revival/thermal/fan-policy.sh"
if [ "${REVIVAL_MEDIA_RUNTIME:-0}" = 1 ]; then
    media=$repo/apps/media
    install -D -m 0644 "$media/domain.json" "$root/usr/libexec/revival/config/domains/media.json"
    install -D -m 0755 "$media/config-adapter" "$root/usr/libexec/revival/config/adapters/media"
    install -D -m 0644 "$media/config-policy.sh" "$root/usr/lib/revival/media-config-policy.sh"
    install -D -m 0644 "$media/defaults.tsv" "$root/etc/revival/media-defaults.tsv"
fi
install -D -m 0755 "$here/revival-observer" "$root/usr/sbin/revival-observer"
install -D -m 0755 "$here/S55revival-observer" "$root/etc/init.d/S55revival-observer"
install -D -m 0755 "$here/telemetry-cgi" "$root/usr/libexec/revival-observer/telemetry.cgi"
for file in lighttpd.conf lighttpd-web.conf; do
    install -D -m 0644 "$here/$file" "$root/usr/share/revival-observer/$file"
done
install -D -m 0644 "$here/web-access-policy.sh" "$root/usr/lib/revival/web-access-policy.sh"
install -D -m 0755 "$here/revival-web-provision" "$root/usr/sbin/revival-web-provision"
install -D -m 0755 "$here/revival-observer-auto" "$root/usr/libexec/revival-observer/revival-observer-auto"
install -D -m 0755 "$here/revival-web-listener" "$root/usr/sbin/revival-web-listener"
install -D -m 0755 "$here/revival-web-tls" "$root/usr/sbin/revival-web-tls"
if [ "${REVIVAL_WEB_AUTOSTART:-0}" = 1 ]; then
    install -d -m 0755 "$root/etc/revival"
    printf 'enabled\n' > "$root/etc/revival/web-autonomous"
    chmod 0644 "$root/etc/revival/web-autonomous"
fi
public=$root/usr/share/revival-observer/public
package_manager=0
media_runtime=0
[ ! -x "$root/usr/sbin/revival-apps" ] || package_manager=1
[ "${REVIVAL_MEDIA_RUNTIME:-0}" != 1 ] || media_runtime=1
sh "$here/render-index.sh" "$package_manager" "$media_runtime" >"$build/index.html"
install -D -m 0644 "$build/index.html" "$public/index.html"
install -D -m 0644 "$repo/ui/phase4/observer.js" "$public/observer.js"
install -D -m 0644 "$repo/ui/phase4/settings.js" "$public/settings.js"
install -D -m 0644 "$repo/ui/phase4/accounts.js" "$public/accounts.js"
install -D -m 0644 "$repo/ui/phase4/settings.css" "$public/settings.css"
install -D -m 0644 "$repo/ui/static/style.css" "$public/style.css"
for file in login.html login.js login.css files.js files.css share-permissions.js share-permissions.css; do
    install -D -m 0644 "$repo/ui/phase4/$file" "$public/$file"
done
