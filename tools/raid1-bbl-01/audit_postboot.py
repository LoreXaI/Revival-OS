"""Offline repair of the H3 passive audit. No transport or firmware changes."""
from hashlib import sha256
from pathlib import Path
import re
import sys

ORIGINAL = "c0e6b7495d5c5246ef9e211e4afd332bcd07cd8b5c8000a03689b33e8da80d9c"
OLD = r"""printf 'md '; cat /sys/block/md0/md/{array_state,sync_action,degraded} 2>/dev/null | tr '\n' ' '; printf '\n'"""

# Read each attribute exactly once. Never infer clean from cached-status.
MD = r"""md_fields=
for attr in array_state sync_action degraded; do
    if ! {
        IFS= read -r value && [ -n "$value" ] &&
        ! IFS= read -r extra && [ -z "$extra" ]
    } <"/sys/block/md0/md/$attr"; then
        printf 'md read failed: %s\n' "$attr" >&2
        exit 65
    fi
    case "$attr:$value" in
        degraded:*[!0-9]*|*:*[!a-z0-9_-]*)
            printf 'md invalid: %s\n' "$attr" >&2
            exit 65 ;;
    esac
    md_fields="$md_fields $value"
done
printf 'md%s\n' "$md_fields"
""".rstrip()


def render(original):
    if sha256(original).hexdigest() != ORIGINAL:
        raise ValueError("unexpected passive audit")
    if original.splitlines().count(OLD.encode()) != 1:
        raise ValueError("unexpected MD collection")
    return original.replace(OLD.encode(), MD.encode(), 1)


def md_detail(rows):
    lines = [row for row in rows if row == "md" or row.startswith("md ")]
    match = re.fullmatch(r"md ([a-z0-9_-]+) ([a-z0-9_-]+) ([0-9]+)", lines[0]) if len(lines) == 1 else None
    if not match:
        raise ValueError("missing, ambiguous or malformed MD record")
    state, action, degraded = match.groups()
    return dict(array_state=state, sync_action=action, degraded=int(degraded))


if __name__ == "__main__":
    sys.stdout.buffer.write(render(Path(sys.argv[1]).read_bytes()))
