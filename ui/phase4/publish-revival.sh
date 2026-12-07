#!/usr/bin/env bash
# Run on the PC. Collect one bounded sample through a fixed SSH command.
set -euo pipefail
if [[ $# != 5 || $EUID == 0 || ! $2 =~ ^[0-9]{1,5}$ ]] || (( 10#$2 < 1 || 10#$2 > 65535 )); then
    printf 'Usage: %s HOST PORT KNOWN_HOSTS IDENTITY PRIVATE_STATE_DIRECTORY\n' "$0" >&2
    exit 2
fi
here=$(cd -- "$(dirname -- "$0")" && pwd -P)
host=$1
port=$2
known_hosts=$(realpath -e -- "$3")
identity=$(realpath -e -- "$4")
state=$5
umask 077
mkdir -p -- "$state"
if [[ -L $state || ! -O $state || $(stat -c %a -- "$state") != 700 ]]; then
    printf '%s\n' 'Use an owner-only state directory (mode 0700).' >&2
    exit 1
fi
sample=$(mktemp -- "$state/.latest.XXXXXX")
trap 'rm -f -- "$sample"' EXIT
timeout 8s ssh -F /dev/null -T -p "$port" -i "$identity" \
    -o "UserKnownHostsFile=$known_hosts" -o GlobalKnownHostsFile=/dev/null \
    -o HostKeyAlias=revival-firstboot -o HostKeyAlgorithms=ssh-ed25519 \
    -o StrictHostKeyChecking=yes -o UpdateHostKeys=no -o BatchMode=yes \
    -o IdentitiesOnly=yes -o IdentityAgent=none -o ClearAllForwardings=yes \
    -o ConnectTimeout=4 -o PreferredAuthentications=publickey \
    -l root -- "$host" /usr/libexec/revival-telemetry --unprivileged \
    </dev/null | head -c 16385 > "$sample"
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$here" python3 - "$sample" <<'PY'
from pathlib import Path
import sys
from viewer import MAX_SNAPSHOT, validate_payload

wire = Path(sys.argv[1]).read_bytes()
if len(wire) > MAX_SNAPSHOT or not wire.endswith(b"\n"):
    raise SystemExit("Invalid or oversized telemetry snapshot.")
validate_payload(wire)
PY
mv -T -- "$sample" "$state/latest.json"
