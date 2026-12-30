#!/bin/bash
set -euo pipefail
. "$(dirname "$0")/env.sh"
dest="$1"
mkdir "$dest"
"$CC" -O2 -Wall -Wextra -Werror -D_FILE_OFFSET_BITS=64 -static "$(dirname "$0")/control.c" -o "$dest/control.arm"
cd "$J/target/obj"
for i in vmlinux fs/nfsd/nfsd.ko net/sunrpc/sunrpc.ko; do
    b="$dest/${i##*/}"
    "${CROSS_COMPILE}nm" -S "$i" > "$b.nm"
    "${CROSS_COMPILE}objdump" -dr "$i" | awk '/^[0-9a-f]+ <.*>:/ {p=($0~/ <(memcpy|__memcpy|generic_perform_write|shmem_rx_|svc_tcp_read_msg|svc_tcp_recvfrom|rx_write_shape|nfsd_vfs_write|nfsd_write|rxpage_|revival_rx_vector|_copy_to_iter|copy_folio_from_iter_atomic)/)}p' > "$b.asm"
    test -s "$b.asm"
done
cd "$dest"
sha256sum * >SHA256SUMS
