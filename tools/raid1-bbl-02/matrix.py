"""Preserve the 12+2 BBL01 controls, add an on-image metadata observation."""
from pathlib import Path
import sys

source = Path(__file__).resolve().parents[1] / "raid1-bbl-01"
sys.path.insert(0, str(source))
from g13 import one, require, sha

script = source / "matrix.py"
require(sha(script) == "ac4b18ab581ce7749d444e8909314aaacf3cb09dd31bc15ed0b8f59b71331b02", "matrix")
text = one(script.read_text(), 'for disk in $parts; do mdadm --examine "$disk"; done',
           '''for disk in $parts; do mdadm --examine "$disk"; done
        /usr/libexec/revival/storage-bbl-meta plan $parts - >/tmp/witness
        echo RESERVE "$(cat /tmp/witness)"
        grep -q '^ready ' /tmp/witness''')
text = one(text, '    b.write(target/"result.json",row)', '''        require(t.count("RESERVE ready ") == 1, "both reservations")
        row["reserve"]="ready"
    b.write(target/"result.json",row)''')
exec(compile(text, str(script), "exec"))
