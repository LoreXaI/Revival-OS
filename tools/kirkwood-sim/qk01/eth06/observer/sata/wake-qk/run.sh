#!/bin/bash
set -eu
umask 077
id=$1; shift
[[ $id =~ ^[a-z][a-z0-9-]*$ && $UID != 0 && ! -e $id ]] || exit 1
python3 -B compose.py "${P1_E08:-$ZB/firmware/final/S1.ext4}" "$J" "$T" "$K" "$PWD/input-$id" "$@"
bash "$J/launch.sh" "$PWD/input-$id" "$PWD/$id" 3 60 36000 3
rm "$PWD/input-$id/base.ext4"
