#!/bin/sh
# Install only the verified CLI and its private libraries into a staged root.
set -eu

if [ "$#" -ne 2 ]; then
    printf 'Usage: %s SWUPDATE_RUNTIME STAGED_ROOT\n' "$0" >&2
    exit 2
fi
runtime=$(realpath -e -- "$1")
root=$(realpath -e -- "$2")
[ -d "$runtime" ] && [ -d "$root" ] && [ "$root" != / ]
destination=$root/usr/libexec/revival/swupdate
[ ! -e "$destination" ] && [ ! -L "$destination" ]
case "$(realpath -m -- "$destination")" in "$root"/*) ;; *) exit 1 ;; esac

libraries="libconfig.so.11 libcrypto.so.3 libjson-c.so.5 libubootenv.so.0 libyaml-0.so.2"
files="bin/swupdate swupdate.config"
for library in $libraries; do files="$files lib/$library"; done
(
    cd "$runtime"
    [ -f SHA256SUMS ] && [ ! -L SHA256SUMS ]
    for path in $files; do
        [ -f "$path" ] && [ ! -L "$path" ]
        record=$(awk -v file="$path" '$2==file && NF==2 && length($1)==64 && $1~/^[0-9a-f]+$/ {
            print; found++
        } END {exit found!=1}' SHA256SUMS)
        printf '%s\n' "$record" | sha256sum --strict -c -
    done
)
for option in SSL_IMPL_OPENSSL SIGNED_IMAGES HASH_VERIFY SIGALG_RAWRSA LIBCONFIG BOOTLOADER_DEFAULT_NONE; do
    grep -Fxq "CONFIG_$option=y" "$runtime/swupdate.config"
done
if grep -Eq '^CONFIG_(RAW|ARCHIVE|MTD|SCRIPTS|LUA|WEBSERVER|SURICATTA|DOWNLOAD|UBOOT|SIGALG_CMS)=y$' "$runtime/swupdate.config"; then
    printf 'Unexpected SWUpdate handler or transport enabled\n' >&2
    exit 1
fi

check_abi() {
    local file=$1 header attributes dynamic
    header=$(readelf -W -h "$file")
    printf '%s\n' "$header" | grep -Eq 'Class:[[:space:]]+ELF32$'
    printf '%s\n' "$header" | grep -Eq 'Data:.*little endian'
    printf '%s\n' "$header" | grep -Eq 'Machine:[[:space:]]+ARM$'
    printf '%s\n' "$header" | grep -Eq 'Flags:.*Version5 EABI'
    attributes=$(readelf -W -A "$file")
    printf '%s\n' "$attributes" | grep -Eq 'Tag_CPU_arch: v5TEJ?$'
    if printf '%s\n' "$attributes" | grep -Eq 'Tag_ABI_VFP_args: VFP registers'; then return 1; fi
    dynamic=$(readelf -W -d "$file")
    if printf '%s\n' "$dynamic" | grep -Eq '\((RPATH|RUNPATH)\)'; then return 1; fi
    printf '%s\n' "$dynamic" | sed -n 's/.*(NEEDED).*\[\([^]]*\)\].*/\1/p' |
        while IFS= read -r need; do
            case "$need" in
                ld-linux.so.3|libc.so.6|libm.so.6|libatomic.so.1|libz.so.1)
                    [ -f "$root/lib/$need" ] || [ -f "$root/usr/lib/$need" ] || exit 1
                    ;;
                *)
                    case " $libraries " in *" $need "*) ;; *) exit 1 ;; esac
                    ;;
            esac
        done
}
check_abi "$runtime/bin/swupdate"
readelf -W -l "$runtime/bin/swupdate" | grep -Fq '[Requesting program interpreter: /lib/ld-linux.so.3]'
version=$(strings "$runtime/bin/swupdate" | awk '
    $0=="SWUpdate v2024.12.1 (Buildroot 2025.02.20)" { legacy=1 }
    $0=="SWUpdate v2026.12" { current=1 }
    END {
        if (legacy+current!=1) exit 1
        print legacy ? "2024.12.1" : "2026.12"
    }
')
for library in $libraries; do check_abi "$runtime/lib/$library"; done

install -d -m 0755 "$destination/lib"
install -m 0755 "$runtime/bin/swupdate" "$destination/swupdate"
for library in $libraries; do
    if [ "$library" = libcrypto.so.3 ] &&
        cmp -s -- "$runtime/lib/$library" "$root/usr/lib/$library"; then
        continue
    fi
    install -m 0644 "$runtime/lib/$library" "$destination/lib/$library"
done
printf 'SWUpdate %s · Buildroot 2025.02.20 · signed local verification\n' "$version" >"$destination/release"
chmod 0644 "$destination/release"
