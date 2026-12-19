"""Replay a trusted ARM object build. Does not touch kernel sources."""
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent/"c0"))
from verify_arm import compiler_command, track_original_locations

T0 = "CONFIG_MV643XX_ETH_T0"


def verify(tmp, build, base, generated):
    config = (build/".config").read_text().splitlines()
    if not {"CONFIG_ARM=y", "CONFIG_MV643XX_ETH=y", "CONFIG_SYSFS=y"} <= set(config):
        raise ValueError("use the ARM LCD build")
    tracked = tmp/"normalized"/base.name
    tracked.parent.mkdir(exist_ok=True)
    track_original_locations(base, generated, tracked)
    # Compile ON with the same basename and path length as the reference.
    # __FILE__ text otherwise changes the object size independently of T0.
    timed = tmp/"active"/base.name
    timed.parent.mkdir()
    timed.write_bytes(generated.read_bytes())
    for c0 in (False, True):
        for mode, src in (("original", base), ("off", tracked), ("on", timed)):
            obj = tmp/f"c0-{int(c0)}-{mode}.o"
            cmd = compiler_command(build, src, obj, enabled=c0)
            if mode == "on":
                cmd.insert(-4, "-D"+T0)
            subprocess.run(cmd, check=True, cwd=build)
            nm = subprocess.check_output([cmd[0].removesuffix("gcc")+"nm", str(obj)], text=True)
            if ((" t0_slots" in nm) != (mode == "on") or
                    (" ktime_get" in nm) != (mode == "on") or
                    (" mv643xx_c0_names" in nm) != c0):
                raise ValueError("symbol check failed")
            subprocess.run([cmd[0].removesuffix("gcc")+"size", obj], check=True)
            if mode == "original":
                baseline = obj.read_bytes()
            if mode == "off" and baseline != obj.read_bytes():
                raise ValueError("OFF object differs after line normalization")
