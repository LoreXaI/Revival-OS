#!/bin/bash
# Assemble the LCD Net firmware template from the prepared TS-419P+ build inputs.
set -euo pipefail
samba_s1=auto
case ${1:-} in
    --samba-s1) samba_s1=1; shift ;; # Retain the former explicit selection.
    --samba-s0) samba_s1=0; shift ;;
    --*) printf 'Unknown option: %s\n' "$1" >&2; exit 2 ;;
esac
if [[ $# != 2 ]]; then
    printf 'Usage: %s [--samba-s0|--samba-s1] PREPARED_BUILD_INPUTS NEW_TEMPLATE_EXT4\n' "$0" >&2
    exit 2
fi

inputs=$(realpath -e -- "$1")
repo=$(CDPATH='' cd -- "$(dirname -- "$0")/.." && pwd)
release=6.12.119-lcd-net-revival-direct-services
modules=$inputs/kernel/modroot/lib/modules/$release
check_modules=$repo/buildroot/full-system/kernel/check-raid-modules.py
python3 "$check_modules" --lcd-r4 "$modules"
for variable in "${!REVIVAL_@}"; do unset "$variable"; done
umask 077
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT

# The rTorrent target contains the web-enabled executable. Append its bridge and
# XML-RPC runtime to the services archive before assembling the ext4 root.
gzip -dc -- "$inputs/services/images/rootfs.cpio.gz" >"$work/services.cpio"
(
    cd "$inputs/rtorrent-web/root"
    sha256sum -c ../manifest.sha256
    # A previous bridge has a valid manifest of its own, but does not check
    # P4 admission immediately before an RPC. Tie the staged ELF to our tree.
    (
        cd "$repo"
        sha256sum apps/rtorrent/web/revival-torrents.cpp apps/rtorrent/cesa/created-files.h buildroot/full-system/storage-protection/admission.h
        cd "$inputs/rtorrent-web/root"
        sha256sum usr/sbin/revival-torrents
    ) >"$work/bridge.sha256"
    cmp "$work/bridge.sha256" ../bridge.sha256 || {
        echo 'Stale or missing rTorrent bridge receipt. Rebuild with apps/rtorrent/web/stage-arm.sh.' >&2
        exit 1
    }
    printf '%s\n' usr/sbin/revival-torrents usr/lib/libxmlrpc* |
        cpio --quiet --create --append --format=newc --owner 0:0 --file "$work/services.cpio"
)
install -D -m 755 "$inputs/samba/libsamba-util.so.0.0.1" "$work/samba/usr/lib/libsamba-util.so.0.0.1"
(
    cd "$work/samba"
    printf '%s\n' usr/lib/libsamba-util.so.0.0.1 |
        cpio --quiet --create --append --format=newc --owner 0:0 --file "$work/services.cpio"
)
gzip -n "$work/services.cpio"
mkdir "$work/target"
cp -a "$inputs/rtorrent/target/." "$work/target"
install -m 755 "$inputs/rtorrent-web/root/usr/bin/rtorrent" "$work/target/usr/bin/rtorrent"

environment=(
    REVIVAL_RELEASE_TEMPLATE=1
    "REVIVAL_SAMBA_S1=$samba_s1"
    "REVIVAL_ROOT_UUID=$(python3 -c 'import uuid; print(uuid.uuid4())')"
    "REVIVAL_STATE_UUID=$(python3 -c 'import uuid; print(uuid.uuid4())')"
    "REVIVAL_OBSERVER_TARGET=$inputs/observer/target"
    REVIVAL_OBSERVER_ADMIN=1
    "REVIVAL_RTORRENT_TARGET=$work/target"
    "REVIVAL_CESA_LIBTORRENT=$inputs/rtorrent/libtorrent-cesa.so"
    REVIVAL_RTORRENT_CESA_OPT_IN=1
    REVIVAL_RTORRENT_CESA_DEFAULT=1
    "REVIVAL_BUILD_HOST=$inputs/services/host"
    "REVIVAL_CONFIG_JANSSON=$inputs/jansson"
    "REVIVAL_STORAGE_UTIL_LINUX=$inputs/storage-util"
    "REVIVAL_AMULE_CURL_SYSROOT=$inputs/curl-sysroot"
    "REVIVAL_SWUPDATE_RUNTIME=$inputs/swupdate"
    "REVIVAL_SYSTEM_UPDATE_HELPER=$inputs/rescue-runtime/usb-release-rescue.arm"
    "REVIVAL_THERMAL_QCONTROL=$inputs/panel/fan/qcontrol"
    "REVIVAL_STABLE_QCONTROL=$inputs/panel/qcontrol-chassis"
    "REVIVAL_LCD_QCONTROL=$inputs/panel/qcontrol-lcd"
    "REVIVAL_STABLE_ETHTOOL=$inputs/panel/ethtool"
    "REVIVAL_DISCOVERY_TARGET=$inputs/discovery/avahi-target"
    "REVIVAL_WSDD2_BINARY=$inputs/discovery/wsdd2"
    "REVIVAL_CESA_GNUTLS=$inputs/samba/gnutls-ccm.so"
    "REVIVAL_CESA_ALGIF_SKCIPHER=$modules/kernel/crypto/algif_skcipher.ko"
    "REVIVAL_CESA_SAMBA_MANIFEST=$inputs/samba/inputs.sha256"
    REVIVAL_MEDIA_RUNTIME=1
    REVIVAL_AMULE_RUNTIME=1
    REVIVAL_WEB_AUTOSTART=1
    REVIVAL_STABLE=1
    REVIVAL_NATIVE_SUPERVISION=1
)
env "${environment[@]}" bash "$repo/buildroot/full-system/build-ext4-root.sh" "$work/services.cpio.gz" - - "$2" "$modules"
python3 "$check_modules" --lcd-r4 "$modules" --image "$2"
