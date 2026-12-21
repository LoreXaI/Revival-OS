set -eu
[ "$#" = 1 ]
dest="$1"
mkdir "$dest"
work=$(mktemp -d)
trap 'rm -f -- "$work"/bank[0-3].bin "$work"/bank[01].txt "$work"/events.txt; rmdir "$work"' EXIT
base=$PWD
for n in 4096 16384 32768 65536;do
for ring in 0 1;do
  (cd "$work"; "$QEMU" -cpu arm926 "$base/test-arm" "$n" "$ring"
  python3 -B "$base/cross.py" "$n" "$ring") >"$dest/$n-$ring.txt"
  head -1 "$dest/$n-$ring.txt"
done
done
