#!/bin/bash
# New tree only, guest ARM926, build from the frozen 03B originals.
set -euo pipefail
umask 077
export R=$(git rev-parse --show-toplevel)
p="$R/out/worktrees/raid1-read-03/tools/raid1-read-03b"
m="$R/out/lab-results/raid1-read-03/c-b"
dest=$(realpath -m "$1")
mkdir "$dest"
cd "$dest"
echo "e1872d28de88aa201bcb129b4cac69f1147de271d9a8b08e8eb344d4755e7f0d  $p/build.sh" | sha256sum -c -
cp -as "$m/micro/source" source
cp "$m/micro/original."{c,h} .
echo '67f98e7975d80b6eb526b40e71ea26962e7e05278d9f2637dfb641dea7d52db5  original.h
415f9bad3f240660c62eb7add90a77862431bdda54dc3c4512a36c68f2bda147  original.c' | sha256sum -c -
cp --remove-destination original.c source/mm/readahead.c
cp --remove-destination original.h source/include/linux/fs.h
cp -L source/mm/fadvise.c clean.c
cp --remove-destination clean.c source/mm/fadvise.c
case "$2" in
  trial) patch -d source -p1 --fuzz=0 < "$R/kernel/grow512-191/grow512.patch" ;;
  ref) ;;
  *) exit 2 ;;
esac
export SOURCE="$dest/source" RA_JOBS=6
nice -n 19 bash "$p/build.sh" "$dest/kernel" guest "$m/guest/obj/.config"
sha256sum kernel/native source/{mm/readahead.c,include/linux/fs.h}
