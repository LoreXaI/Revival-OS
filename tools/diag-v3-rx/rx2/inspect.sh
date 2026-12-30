#!/bin/bash
set -euo pipefail
umask 077
here=$(dirname "$(realpath -e "$0")")
. "$here/../env.sh"
dest=$1
mkdir "$dest"
"$CC" -O2 -Wall -Wextra -Werror -D_FILE_OFFSET_BITS=64 -static "$here/control.c" -o "$dest/control.arm"
cd "$N/target/obj"
files=(vmlinux fs/nfsd/nfsd.ko net/sunrpc/sunrpc.ko fs/ext4/ext4.ko drivers/net/ethernet/marvell/mv643xx_eth.o)
for i in "${files[@]}"; do
    cmp "$i" "$N/replica/obj/$i"
    b="$dest/${i##*/}"
    "${CROSS_COMPILE}nm" -S "$i" > "$b.nm"
    "${CROSS_COMPILE}objdump" -dr "$i" | awk '/^[0-9a-f]+ <.*>:/ {p=($0~/ <(memcpy|__memcpy|generic_perform_write|shmem_rx_|svc_tcp_read_msg|svc_tcp_recvfrom|rx_write_shape|nfsd_vfs_write|nfsd_write|rxpage_|revival_|_copy_to_iter|copy_folio_from_iter_atomic|ext4_da_write_begin|rxext_|rxq_|mv643xx_eth_poll|rx_)/)}p' > "$b.asm"
    test -s "$b.asm"
done
sha256sum "${files[@]}" > "$dest/objects.txt"
cd "$dest"
sha256sum *.asm *.nm control.arm objects.txt >SHA256SUMS
