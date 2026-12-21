#!/bin/sh
set -eu
[ -r /proc/qk_idle ] && [ -f /qk.ko ] || exit 1
mkdir -p /proc/fs/nfsd /var/lib/nfs/rpc_pipefs /run/nfs
mount -t nfsd nfsd /proc/fs/nfsd
rpcbind
rpc.nfsd -H 127.0.0.1 -V 3 -t -U 2
exec rpc.mountd -F -p 20048 -V 3 -u
