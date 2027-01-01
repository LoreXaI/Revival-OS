#!/bin/bash
# Derive a private disk image from a trusted, unprovisioned Buildroot services archive.
set -euo pipefail
if [[ ( $# != 4 && $# != 5 ) || $EUID == 0 ]]; then
    printf 'Usage: %s ROOTFS_CPIO_GZ HOST_KEY AUTHORIZED_KEY NEW_EXT4_IMAGE [MODULE_RELEASE_DIR]\n' "$0" >&2
    printf '%s\n' 'Use - - to build an image with no enrolled SSH keys.' >&2
    exit 2
fi
archive=$(realpath -e -- "$1")
host_key=
authorized_key=
if [[ $2 != - || $3 != - ]]; then
    [[ $2 != - && $3 != - ]] || { printf '%s\n' 'Supply both SSH keys or use - -.' >&2; exit 2; }
    host_key=$(realpath -e -- "$2")
    authorized_key=$(realpath -e -- "$3")
fi
output=$(realpath -s -- "$4")
modules=
compat_modules=${REVIVAL_COMPAT_MODULES:-}
state_uuid=${REVIVAL_STATE_UUID:-}
root_uuid=${REVIVAL_ROOT_UUID:-}
observer_target=${REVIVAL_OBSERVER_TARGET:-}
observer_admin=${REVIVAL_OBSERVER_ADMIN:-}
rtorrent_target=${REVIVAL_RTORRENT_TARGET:-}
build_host=${REVIVAL_BUILD_HOST:-}
ca_bundle=${REVIVAL_CA_BUNDLE:-}
time_client=${REVIVAL_TIME_CLIENT:-}
dropbear_binary=${REVIVAL_DROPBEAR_BINARY:-}
thermal_qcontrol=${REVIVAL_THERMAL_QCONTROL:-}
cesa_libtorrent=${REVIVAL_CESA_LIBTORRENT:-}
cesa_torrent_opt_in=${REVIVAL_RTORRENT_CESA_OPT_IN:-0}
cesa_torrent_default=${REVIVAL_RTORRENT_CESA_DEFAULT:-0}
cesa_gnutls=${REVIVAL_CESA_GNUTLS:-}
cesa_skcipher=${REVIVAL_CESA_ALGIF_SKCIPHER:-}
cesa_samba_manifest=${REVIVAL_CESA_SAMBA_MANIFEST:-}
stable=${REVIVAL_STABLE:-0}
native_supervision=${REVIVAL_NATIVE_SUPERVISION:-0}
case "$native_supervision:$stable" in
    0:*|1:1) ;;
    *) printf '%s\n' 'REVIVAL_NATIVE_SUPERVISION must be 0 or 1 and requires the integrated profile when enabled.' >&2; exit 2 ;;
esac
stable_qcontrol=${REVIVAL_STABLE_QCONTROL:-}
stable_ethtool=${REVIVAL_STABLE_ETHTOOL:-}
lcd_qcontrol=${REVIVAL_LCD_QCONTROL:-}
discovery_target=${REVIVAL_DISCOVERY_TARGET:-}
wsdd_binary=${REVIVAL_WSDD2_BINARY:-}
swupdate_runtime=${REVIVAL_SWUPDATE_RUNTIME:-}
release_template=${REVIVAL_RELEASE_TEMPLATE:-0}
here=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
release_version=${REVIVAL_RELEASE_VERSION:-$(<"$here/../../VERSION")}
case "$cesa_torrent_opt_in" in
    0) ;;
    1)
        if [[ -z $observer_target || ! -f $cesa_libtorrent ]]; then
            printf '%s\n' 'REVIVAL_RTORRENT_CESA_OPT_IN=1 requires an integrated observer and the adapted ARM libTorrent.' >&2
            exit 2
        fi
        ;;
    *) printf '%s\n' 'REVIVAL_RTORRENT_CESA_OPT_IN must be 0 or 1.' >&2; exit 2 ;;
esac
case "$cesa_torrent_default" in
    0) ;;
    1)
        if [[ $cesa_torrent_opt_in != 1 ]]; then
            printf '%s\n' 'REVIVAL_RTORRENT_CESA_DEFAULT=1 requires REVIVAL_RTORRENT_CESA_OPT_IN=1.' >&2
            exit 2
        fi
        ;;
    *) printf '%s\n' 'REVIVAL_RTORRENT_CESA_DEFAULT must be 0 or 1.' >&2; exit 2 ;;
esac
if [[ $release_template != 0 ]]; then
    [[ $release_template == 1 && -z $host_key && -z ${REVIVAL_SYSTEM_UPDATE_PUBLIC:-} &&
       -z ${REVIVAL_APP_SIGNER:-} && -n ${REVIVAL_SYSTEM_UPDATE_HELPER:-} ]] || {
        printf '%s\n' 'A firmware template requires the update helper and empty enrollment inputs.' >&2
        exit 2
    }
fi
if [[ -n ${REVIVAL_SYSTEM_UPDATE_HELPER:-} || -n ${REVIVAL_SYSTEM_UPDATE_PUBLIC:-} ]]; then
    [[ -n ${REVIVAL_SYSTEM_UPDATE_HELPER:-} && ( $release_template == 1 || -n ${REVIVAL_SYSTEM_UPDATE_PUBLIC:-} ) &&
       -n $swupdate_runtime && $stable == 1 && $observer_admin == 1 ]] || {
        printf '%s\n' 'System updates require the ARM helper, Ed25519 public key, SWUpdate and the stable administration profile.' >&2
        exit 2
    }
    REVIVAL_SYSTEM_UPDATE_HELPER=$(realpath -e -- "$REVIVAL_SYSTEM_UPDATE_HELPER")
    if [[ $release_template == 0 ]]; then
        REVIVAL_SYSTEM_UPDATE_PUBLIC=$(realpath -e -- "$REVIVAL_SYSTEM_UPDATE_PUBLIC")
        export REVIVAL_SYSTEM_UPDATE_PUBLIC
    fi
    export REVIVAL_SYSTEM_UPDATE_HELPER
fi
if [[ -n $swupdate_runtime || -n ${REVIVAL_APP_SIGNER:-} ]]; then
    [[ -n $swupdate_runtime && ( $release_template == 1 || -n ${REVIVAL_APP_SIGNER:-} ) &&
       $observer_admin == 1 && -n $state_uuid ]] || {
        printf '%s\n' 'The application manager requires the SWUpdate runtime, a public signing key, the native dashboard and persistent state.' >&2
        exit 2
    }
    swupdate_runtime=$(realpath -e -- "$swupdate_runtime")
    if [[ $release_template == 0 ]]; then
        REVIVAL_APP_SIGNER=$(realpath -e -- "$REVIVAL_APP_SIGNER")
        export REVIVAL_APP_SIGNER
    fi
fi
if [[ ${REVIVAL_MEDIA_RUNTIME:-0} == 1 ]]; then
    [[ -n $swupdate_runtime && $stable == 1 && $observer_admin == 1 ]] || {
        printf '%s\n' 'Revival Media requires the stable administration and application package profiles.' >&2
        exit 2
    }
fi
if [[ -n $discovery_target || -n $wsdd_binary ]]; then
    [[ -n $discovery_target && -n $wsdd_binary && -n $build_host ]] || {
        printf '%s\n' 'Discovery requires the ARM Avahi target, wsdd2 and Buildroot host tools.' >&2
        exit 2
    }
    discovery_target=$(realpath -e -- "$discovery_target")
    wsdd_binary=$(realpath -e -- "$wsdd_binary")
fi
if [[ $stable != 0 ]] && [[ $stable != 1 || $observer_admin != 1 ]]; then
    printf '%s\n' 'REVIVAL_STABLE=1 needs the integrated administrator profile.' >&2
    exit 2
fi
if [[ -n $observer_admin && ( $observer_admin != 1 || -z $observer_target ) ]]; then
    printf '%s\n' 'REVIVAL_OBSERVER_ADMIN=1 needs an integrated observer target.' >&2
    exit 2
fi
for uuid in "$state_uuid" "$root_uuid"; do
    if [[ -n $uuid && ! $uuid =~ ^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$ ]]; then
        printf '%s\n' 'Expected a lowercase ext4 UUID in REVIVAL_STATE_UUID or REVIVAL_ROOT_UUID.' >&2
        exit 2
    fi
done
if [[ -n $observer_target || -n $rtorrent_target || -n $build_host ]]; then
    if [[ -z $observer_target || -z $rtorrent_target || -z $build_host || -z $state_uuid || $# != 5 ]]; then
        printf '%s\n' 'An integrated release needs both package targets, Buildroot host tools, state UUID and matching kernel modules.' >&2
        exit 2
    fi
    observer_target=$(realpath -e -- "$observer_target")
    rtorrent_target=$(realpath -e -- "$rtorrent_target")
    build_host=$(realpath -e -- "$build_host")
    if [[ -n $ca_bundle ]]; then
        ca_bundle=$(realpath -e -- "$ca_bundle")
        grep -Fxq -- '-----BEGIN CERTIFICATE-----' "$ca_bundle"
    fi
    if [[ -n $time_client ]]; then
        time_client=$(realpath -e -- "$time_client")
        readelf -h "$time_client" | grep -Eq 'Machine:[[:space:]]+ARM'
    fi
    [[ $release_version =~ ^[0-9]+\.[0-9]+(-stable)?(-rc[0-9]+)?$ ]]
    test -x "$build_host/bin/patchelf"
    test -x "$build_host/bin/arm-linux-strip"
fi
if [[ $# == 5 ]]; then
    modules=$(realpath -e -- "$5")
fi
if [[ -n $compat_modules ]]; then
    test -n "$modules"
    compat_modules=$(realpath -e -- "$compat_modules")
fi
if [[ -n $dropbear_binary ]]; then
    dropbear_binary=$(realpath -e -- "$dropbear_binary")
    test -f "$dropbear_binary"
    readelf -h "$dropbear_binary" | grep -Eq 'Machine:[[:space:]]+ARM'
fi
if [[ -n $thermal_qcontrol ]]; then
    test -n "$state_uuid"
    thermal_qcontrol=$(realpath -e -- "$thermal_qcontrol")
    test -f "$thermal_qcontrol"
    readelf -h "$thermal_qcontrol" | grep -Eq 'Machine:[[:space:]]+ARM'
fi
if [[ -n $stable_qcontrol ]]; then
    [[ $stable == 1 && -n $thermal_qcontrol ]]
    stable_qcontrol=$(realpath -e -- "$stable_qcontrol")
    test -f "$stable_qcontrol"
    readelf -h "$stable_qcontrol" | grep -Eq 'Machine:[[:space:]]+ARM'
fi
if [[ -n $stable_ethtool ]]; then
    [[ $stable == 1 ]]
    stable_ethtool=$(realpath -e -- "$stable_ethtool")
    test -f "$stable_ethtool"
    readelf -h "$stable_ethtool" | grep -Eq 'Machine:[[:space:]]+ARM'
fi
if [[ -n $lcd_qcontrol ]]; then
    [[ $stable == 1 ]]
    lcd_qcontrol=$(realpath -e -- "$lcd_qcontrol")
    test -f "$lcd_qcontrol"
    readelf -h "$lcd_qcontrol" | grep -Eq 'Machine:[[:space:]]+ARM'
fi
if [[ -n $cesa_libtorrent ]]; then
    test -n "$rtorrent_target"
    cesa_libtorrent=$(realpath -e -- "$cesa_libtorrent")
    test -f "$cesa_libtorrent"
    readelf -h "$cesa_libtorrent" | grep -Eq 'Machine:[[:space:]]+ARM'
    readelf -d "$cesa_libtorrent" | grep -Fq 'Library soname: [libtorrent.so.21]'
fi
samba_s1=${REVIVAL_SAMBA_S1:-auto}
case "$samba_s1" in
    0) ;;
    auto)
        if [[ -z $cesa_gnutls || -z $discovery_target ]]; then samba_s1=0; fi
        ;;
    1)
        [[ -n $cesa_gnutls && -n $discovery_target ]] || {
            printf '%s\n' 'S1 requires the verified private Samba and discovery packages.' >&2
            exit 2
        }
        ;;
    *) printf '%s\n' 'REVIVAL_SAMBA_S1 must be auto, 0 or 1.' >&2; exit 2 ;;
esac
if [[ -n $cesa_gnutls || -n $cesa_skcipher || -n $cesa_samba_manifest ]]; then
    [[ -n $cesa_gnutls && -n $cesa_skcipher && -n $build_host && -n $state_uuid && -n $modules ]] || {
        printf '%s\n' 'Samba CESA requires verified library and transport inputs and the integrated module tree.' >&2
        exit 2
    }
    cesa_gnutls=$(realpath -e -- "$cesa_gnutls")
    cesa_skcipher=$(realpath -e -- "$cesa_skcipher")
    if [[ -n $cesa_samba_manifest ]]; then
        cesa_samba_manifest=$(realpath -e -- "$cesa_samba_manifest")
    fi
fi
for tree in "$modules" "$compat_modules"; do
    if [[ -n $tree ]]; then
        release=$(basename -- "$tree")
        [[ $release =~ ^[0-9][a-zA-Z0-9_.+-]*$ && -s $tree/modules.dep ]]
    fi
done
if [[ -e $output || -L $output || ! -d $(dirname -- "$output") ]]; then
    printf '%s\n' 'Choose a new image file in an existing directory.' >&2
    exit 1
fi
if [[ -n $host_key ]]; then
    python3 - "$host_key" "$authorized_key" <<'PY'
from pathlib import Path
import re
import sys

host_key = Path(sys.argv[1]).read_bytes()
authorized_key = Path(sys.argv[2]).read_bytes().splitlines()
if len(host_key) != 83 or not host_key.startswith(b"\0\0\0\x0bssh-ed25519"):
    raise SystemExit("Expected a Dropbear Ed25519 host key.")
if len(authorized_key) != 1 or not re.fullmatch(rb"ssh-ed25519 [A-Za-z0-9+/=]+(?: [^\r\n]*)?", authorized_key[0]):
    raise SystemExit("Expected one authorized Ed25519 public key.")
PY
    ssh-keygen -lf "$authorized_key" >/dev/null
fi
umask 077
scratch=$(mktemp -d -- "$(dirname -- "$output")/.revival-ext4.XXXXXX")
trap 'rm -rf -- "$scratch"' EXIT
fakeroot -- bash -se -- "$archive" "$host_key" "$authorized_key" "$scratch" "$modules" "$here" \
    "$state_uuid" "$root_uuid" "$observer_target" "$rtorrent_target" "$build_host" "$release_version" \
    "$ca_bundle" "$time_client" "$compat_modules" "$dropbear_binary" "$thermal_qcontrol" "$cesa_libtorrent" \
    "$cesa_gnutls" "$cesa_skcipher" "$observer_admin" "$stable" "$stable_qcontrol" "$stable_ethtool" "$lcd_qcontrol" \
    "$discovery_target" "$wsdd_binary" "$swupdate_runtime" "$cesa_torrent_opt_in" "$cesa_torrent_default" \
    "$cesa_samba_manifest" "$release_template" "$samba_s1" "$native_supervision" <<'SCRIPT'
set -euo pipefail
archive=$1
host_key=$2
authorized_key=$3
scratch=$4
modules=$5
here=$6
state_uuid=$7
root_uuid=$8
observer_target=$9
rtorrent_target=${10}
build_host=${11}
release_version=${12}
ca_bundle=${13}
time_client=${14}
compat_modules=${15}
dropbear_binary=${16}
thermal_qcontrol=${17}
cesa_libtorrent=${18}
cesa_gnutls=${19}
cesa_skcipher=${20}
observer_admin=${21}
stable=${22}
stable_qcontrol=${23}
stable_ethtool=${24}
lcd_qcontrol=${25}
discovery_target=${26}
wsdd_binary=${27}
swupdate_runtime=${28}
cesa_torrent_opt_in=${29}
cesa_torrent_default=${30}
cesa_samba_manifest=${31}
release_template=${32}
samba_s1=${33}
native_supervision=${34}
mkdir "$scratch/root"
cd "$scratch/root"
gzip -dc -- "$archive" | cpio --quiet --extract --make-directories --unconditional --no-absolute-filenames

# Require the Revival service profile and the known Buildroot inittab contract.
test -x etc/init.d/S40revival-network
test -x usr/libexec/sftp-server
grep -Fxq '::sysinit:/bin/mount -o remount,rw /' etc/inittab
sh "$here/install-network.sh" "$scratch/root"
sed -i '\|^::sysinit:/bin/mount -o remount,rw /$|d' etc/inittab
sed -i '\|^/dev/root[[:space:]]|d' etc/fstab
# Earlier services archives rely on creating the Samba mountpoint at runtime.
install -d -o 0 -g 0 -m 0755 srv srv/revival srv/revival/data
if [[ -n $state_uuid ]]; then
    sh "$here/install-state.sh" "$scratch/root"
    sh "$here/install-rtc-time.sh" "$scratch/root"
    install -D -m 0755 "$here/revival-raid-read-only" usr/sbin/revival-raid-read-only
    sh "$here/install-raid-startup.sh" "$scratch/root"
    install -D -m 0755 "$here/revival-log-snapshot" usr/sbin/revival-log-snapshot
    install -D -m 0644 "$here/syslogd.conf" etc/default/syslogd
    install -D -m 0755 "$here/revival-smb-read-only" usr/sbin/revival-smb-read-only
    install -D -m 0644 "$here/config/data-policy.sh" usr/lib/revival/config-data-policy.sh
    install -D -m 0755 "$here/S52revival-smb" etc/init.d/S52revival-smb
    install -D -m 0644 "$here/smb-read-only.conf" etc/revival/smb-read-only.conf
    if [[ $release_template == 0 ]]; then
        printf '%s\n' "$state_uuid" >etc/revival/state-uuid
        chmod 0644 etc/revival/state-uuid
    fi
fi

if [[ -n $thermal_qcontrol ]]; then
    thermal="$here/../thermal-autonomy"
    install -D -m 0755 "$thermal_qcontrol" usr/libexec/revival/thermal/qcontrol
    install -D -m 0755 "$thermal/thermal-checkpoint.sh" usr/libexec/revival/thermal/thermal-checkpoint.sh
    install -D -m 0644 "$thermal/qcontrol-fan.lua" usr/libexec/revival/thermal/qcontrol-fan.lua
    install -D -m 0755 "$thermal/thermal-service.sh" usr/sbin/revival-thermal
    install -D -m 0755 "$thermal/S36revival-thermal" etc/init.d/S36revival-thermal
    if [[ -n $stable_qcontrol ]]; then
        install -D -m 0755 "$stable_qcontrol" usr/libexec/revival/thermal/qcontrol-chassis
        install -m 0755 "$thermal/stable/thermal-checkpoint.sh" usr/libexec/revival/thermal/thermal-checkpoint.sh
        install -m 0755 "$thermal/stable/thermal-service.sh" usr/sbin/revival-thermal
        install -m 0755 "$thermal/stable/S36revival-thermal" etc/init.d/S36revival-thermal
        install -m 0755 "$thermal/stable/fan-guardian.sh" usr/libexec/revival/thermal/fan-guardian.sh
        install -m 0644 "$thermal/stable/fan-sensors.sh" "$thermal/stable/fan-policy.sh" usr/libexec/revival/thermal/
    fi
fi

if [[ -n $dropbear_binary ]]; then
    test ! -L usr/sbin/dropbear
    install -m 0755 "$dropbear_binary" usr/sbin/dropbear
fi

if [[ -L etc/dropbear ]]; then
    [[ $(readlink etc/dropbear) == /var/run/dropbear ]]
    rm -- etc/dropbear
fi
test ! -L root/.ssh
if [[ -n $host_key ]]; then
    install -D -o 0 -g 0 -m 0600 "$host_key" etc/dropbear/host_key
    install -D -o 0 -g 0 -m 0600 "$authorized_key" root/.ssh/authorized_keys
else
    install -d -o 0 -g 0 -m 0700 etc/dropbear root/.ssh
    rm -f -- etc/dropbear/host_key root/.ssh/authorized_keys
fi
chmod 0700 etc/dropbear root root/.ssh
# The slot remains read-only. A reusable seed belongs on the future system state volume.
install -d -o 0 -g 0 -m 0755 etc/default
printf '%s\n' 'SEEDRNG_ARGS="--seed-dir=/run/seedrng --skip-credit"' >etc/default/seedrng

for tree in "$modules" "$compat_modules"; do
    [[ -n $tree ]] || continue
    destination="lib/modules/$(basename -- "$tree")"
    test ! -e "$destination"
    mkdir -p "$destination"
    tar --exclude=./build --exclude=./source --owner=0 --group=0 -C "$tree" -cf - . |
        tar -C "$destination" -xf -
done

if [[ -n $cesa_gnutls ]]; then
    samba_options=()
    if [[ -n $cesa_samba_manifest ]]; then
        samba_options+=(--lcd-net-manifest "$cesa_samba_manifest")
    fi
    python3 "$here/install-samba-cesa.py" "$scratch/root" "$cesa_gnutls" "$cesa_skcipher" "$build_host/bin/patchelf" "${samba_options[@]}"
fi

if [[ -n $discovery_target ]]; then
    python3 "$here/discovery/install-discovery.py" "$scratch/root" "$discovery_target" "$wsdd_binary" \
        "$build_host/bin/patchelf" "$build_host/bin/arm-linux-strip" "$build_host/bin/arm-linux-gcc"
fi

if [[ -n $observer_target ]]; then
    observer_options=()
    if [[ $observer_admin == 1 ]]; then observer_options+=(--native-observer); fi
    python3 "$here/install-release-packages.py" "$scratch/root" "$observer_target" "$rtorrent_target" \
        "$build_host/bin/patchelf" "$build_host/bin/arm-linux-strip" "${observer_options[@]}"
    if [[ -n $cesa_libtorrent ]]; then
        target=usr/lib/libtorrent.so.21.0.0
        test -f "$target" && test ! -L "$target"
        install -m 0755 "$cesa_libtorrent" "$target"
        if [[ $stable != 1 || $cesa_torrent_opt_in == 1 ]]; then
            if [[ $cesa_torrent_default == 1 ]]; then
                printf '%s\n' mv-sha1-default >etc/revival/rtorrent-cesa-driver
            else
                printf '%s\n' mv-sha1 >etc/revival/rtorrent-cesa-driver
            fi
            chmod 0644 etc/revival/rtorrent-cesa-driver
        fi
    fi
    if [[ $stable == 1 && $cesa_torrent_opt_in == 0 ]]; then rm -f -- etc/revival/rtorrent-cesa-driver; fi
    observer_source="$here/../package/revival-lan-observer"
    install -m 0755 "$observer_source/revival-observer" usr/sbin/revival-observer
    install -D -m 0755 "$observer_source/S55revival-observer" etc/init.d/S55revival-observer
    install -m 0644 "$observer_source/lighttpd.conf" usr/share/revival-observer/lighttpd.conf
    # An existing observer target may still contain the pre-CGI adapter.
    # Always pair the wrapper with the implementation from this checkout.
    observer_cc="$(dirname -- "$observer_target")/host/bin/arm-linux-gcc"
    "$observer_cc" -O2 -std=c11 -Wall -Wextra -Werror "$here/../../ui/phase4/telemetry.c" \
        -o "$scratch/revival-telemetry"
    readelf -h "$scratch/revival-telemetry" | grep -Eq 'Machine:[[:space:]]+ARM'
    install -m 0755 "$scratch/revival-telemetry" usr/libexec/revival-telemetry
    install -m 0755 "$observer_source/telemetry-cgi" usr/libexec/revival-observer/telemetry.cgi
    if [[ $observer_admin == 1 ]]; then
        sh "$observer_source/install-admin.sh" "$scratch/root" "$observer_cc"
        if [[ -n $swupdate_runtime ]]; then
            sh "$here/swupdate/install-staged.sh" "$swupdate_runtime" "$scratch/root"
            sh "$here/apps/install-app-manager.sh" "$scratch/root" "${REVIVAL_APPS_ARM_CC:-$observer_cc}"
            sed -i 's/data-package-manager="no"/data-package-manager="yes"/' \
                "$scratch/root/usr/share/revival-observer/public/index.html"
            if [[ -n ${REVIVAL_SYSTEM_UPDATE_HELPER:-} ]]; then
                sh "$here/install-system-update.sh" "$scratch/root" \
                    "$REVIVAL_SYSTEM_UPDATE_HELPER" "${REVIVAL_SYSTEM_UPDATE_PUBLIC:--}"
            fi
            if [[ ${REVIVAL_AMULE_RUNTIME:-0} == 1 ]]; then
                sh "$here/../../apps/amule/install-amule-runtime.sh" "$scratch/root" "$observer_cc"
            fi
        fi
    fi
    install -D -m 0755 "$here/revival-rtorrent" usr/sbin/revival-rtorrent
    install -D -m 0755 "$here/revival-nfs-read-only" usr/sbin/revival-nfs-read-only
    install -D -m 0755 "$here/revival-raid-read-write" usr/sbin/revival-raid-read-write
    install -D -m 0755 "$here/S38revival-raid-read-write" etc/init.d/S38revival-raid-read-write
    install -D -m 0755 "$here/S53revival-nfs" etc/init.d/S53revival-nfs
    ln -sfn revival-smb-read-only usr/sbin/revival-smb-read-write
    ln -sfn revival-nfs-read-only usr/sbin/revival-nfs-read-write
    sh "$here/install-rtorrent-service.sh" "$scratch/root"
    install -D -m 0644 "$here/rtorrent.rc" etc/revival/rtorrent.rc
    install -d -o 0 -g 0 -m 0755 srv/revival/torrents
    if [[ -n $ca_bundle ]]; then
        install -d -o 0 -g 0 -m 0755 etc/ssl etc/ssl/certs
        install -m 0644 "$ca_bundle" etc/ssl/certs/ca-certificates.crt
    fi
    if [[ -n $time_client ]]; then
        install -D -m 0755 "$time_client" usr/libexec/revival/time/busybox
        install -D -m 0755 "$here/revival-time-sync" usr/sbin/revival-time-sync
    fi
    printf '%s\n' "$release_version" >etc/revival/release
    chmod 0644 etc/revival/release
fi
audit_options=()
if [[ $stable == 1 ]]; then
    audit_options+=(--require-overlay storage)
    sh "$here/install-storage-health.sh" "$scratch/root" "$observer_cc"
    sh "$here/install-storage-automation.sh" "$scratch/root" "$observer_cc"
    if [[ -n ${REVIVAL_SMART_VERIFIER:-} ]]; then
        sh "$here/smart-admin/install.sh" "$scratch/root" "$observer_cc" "$REVIVAL_SMART_VERIFIER"
    fi
    sh "$here/workload/install-work-exec.sh" "$scratch/root" "$observer_cc"
    if [[ ${REVIVAL_MEDIA_RUNTIME:-0} == 1 ]]; then
        audit_options+=(--require-overlay media)
        media_sysroot=$("$build_host/bin/arm-linux-gcc" -print-sysroot)
        sh "$here/../../apps/media/install-media-runtime.sh" "$scratch/root" "$observer_cc" "${REVIVAL_CONFIG_JANSSON:-}" "$media_sysroot"
    fi
    if [[ $native_supervision == 1 ]]; then
        native_pin=$(sh "$here/install-supervision.sh" "$scratch/root" "$observer_cc")
        audit_options+=(--native-supervisor-sha256 "$native_pin")
    else
        sh "$here/install-supervision.sh" "$scratch/root"
    fi
    sh "$here/install-orderly-power.sh" "$scratch/root"
    if [[ -n $lcd_qcontrol ]]; then
        sh "$here/../thermal-autonomy/lcd/install-lcd.sh" "$scratch/root" "$lcd_qcontrol"
    fi
    if [[ -n $stable_ethtool ]]; then
        install -D -m 0755 "$stable_ethtool" usr/libexec/revival/chassis/ethtool
        install -D -m 0755 "$here/../thermal-autonomy/revival-wol" usr/sbin/revival-wol
    fi
fi
if [[ $release_template == 1 ]]; then
    for path in etc/revival/{state-uuid,app-signers.pem,usb-release-signers.pem} \
                etc/dropbear/host_key root/.ssh/authorized_keys; do
        [[ ! -e $path && ! -L $path ]]
    done
    rm -f -- usr/lib/libstdc++.so.*-gdb.py
    python3 "$here/../../kit/clean-preview-link-metadata.py" "$scratch/root" \
        --prefix /home/ --prefix /tmp/ --prefix /dev/shm/
    samba_manifest=usr/share/revival/samba-cesa/SHA256SUMS
    if [[ -f $samba_manifest ]]; then
        private_gnutls=usr/lib/revival/samba-cesa/libgnutls.so.30
        sha256sum -- "$private_gnutls" >"$samba_manifest.new"
        awk -v file="$private_gnutls" '$2 != file' "$samba_manifest" >>"$samba_manifest.new"
        mv -- "$samba_manifest.new" "$samba_manifest"
        sha256sum -c "$samba_manifest"
    fi
    printf '1\n' >etc/revival/firmware-template
    chmod 0644 etc/revival/firmware-template
fi
if [[ $samba_s1 != 0 ]]; then
    s1_options=()
    if [[ $release_template == 1 ]]; then s1_options+=(--template); fi
    if [[ $samba_s1 == auto ]]; then s1_options+=(--auto); fi
    python3 -B "$here/samba-s1/install.py" "$scratch/root" "$build_host/bin/arm-linux-gcc" "$build_host/bin/patchelf" "${s1_options[@]}"
    if [[ $samba_s1 == 1 || -e usr/share/revival/samba-s1/SHA256SUMS ]]; then
        sha256sum -c usr/share/revival/samba-s1/SHA256SUMS
    fi
fi
# Check the actual merged root, including overlays installed after Buildroot.
python3 "$here/workload/launch-audit.py" "$scratch/root" "${audit_options[@]}"
fs_options=()
if [[ -n $root_uuid ]]; then
    fs_options+=(-U "$root_uuid")
fi
truncate -s 128M "$scratch/root.ext4"
root_label=revival-root
if [[ $observer_admin == 1 ]]; then
    root_label=revival-smb-v2
fi
mke2fs -q -F -t ext4 -L "$root_label" "${fs_options[@]}" -d "$scratch/root" "$scratch/root.ext4"
SCRIPT
ln -T -- "$scratch/root.ext4" "$output"
sha256sum -- "$output"
