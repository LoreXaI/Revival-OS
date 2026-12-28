"""Guest-only evaluation. No change to either firmware recipe."""
import hashlib
from pathlib import Path
import subprocess as sp
import sys

here = Path(__file__).resolve().parent
recipe = here.parents[1] / "candidate-191/build.sh"
config = Path(sys.argv[2]).resolve()
out = Path(sys.argv[3]).resolve()
if out.exists() or out.is_symlink():
    raise ValueError("use a new guest directory")
if hashlib.sha256(recipe.read_bytes()).hexdigest() != "eb8e19d6ea5b954fbc3770688619ae40a2b1a71084ac1ae8f42ff534d14fe856":
    raise ValueError("recipe")
src = recipe.read_text().split("opt=(")[0]
src = src.replace("e6f1dd0846f208efe38330dc95c6bc0ce3b46c450e68a847b108ae424d547d06",
                  "da0aea5b6e0b6d62968af93788c2bab469319255c1dbda427b79514bf7f0c019")
src = src.replace("kbuild olddefconfig", """
bash "$here/../phy01/apply.sh" "$root/src"
python3 -B "$here/../phy01/sched/extend.py" "$root/src/drivers/md/md.c"
"$root/src/scripts/config" --file "$root/obj/.config" --enable SCHEDSTATS
kbuild olddefconfig
""")
src += """
grep -qx 'CONFIG_SCHED_INFO=y' "$root/obj/.config"
grep -qx 'CONFIG_SCHEDSTATS=y' "$root/obj/.config"
cmp <(grep -v 'CONFIG_SCHEDSTATS' "$config") <(grep -vE '^CONFIG_SCHED(STATS|_INFO)=' "$root/obj/.config")
kbuild zImage
"""
sp.run(["bash","-c",src,str(recipe),Path(sys.argv[1]).resolve(),config,out,"trial"],check=True)
