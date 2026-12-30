#!/bin/bash
# Loopback guests only, prepared by the frozen RAID1 launcher. Not for a NAS.
set -euo pipefail
umask 077
here=$(cd "$(dirname "$0")" && pwd)
images=$(realpath -e "$1")
out=$(realpath -m "$2")
mkdir "$out" "$out/error" "$out/error/private"
: "$R" "$G"
test -z "$(printenv PYTHONOPTIMIZE || true)"
for image in baseline miss guarded fault; do
    (cd "$images/$image"; sha256sum --quiet -c SHA256SUMS)
done
guest_case() {
    test ! -f "$out/STOP"
    dest="$out/$1"
    kernel=$2
    shift 2
    if test "$kernel" = native; then
        python3 -B "$here/../error/stage.py" "$here/../../rxcopy/guest" "$dest" "$@"
        tag=native
    else
        python3 -B "$here/prepare.py" "$dest" "$images/$kernel" "$@"
        tag=d16
    fi
    (cd "$dest"; nice -n 19 python3 -B guest.py "run:$tag:up:write" >log 2>&1)
}
guest_case base1 baseline base
guest_case pair1 miss pair
guest_case mixed1 miss mixed
guest_case short1 miss small --short
guest_case guard1 guarded ext
guest_case fault1 fault fault
guest_case fault2 fault persist
guest_case error/private/v2 native low
guest_case error/private/v3 native observe
