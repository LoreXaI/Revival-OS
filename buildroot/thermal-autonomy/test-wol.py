#!/usr/bin/env python3
"""Exercise Wake-on-LAN control against an offline hardware fixture."""

from pathlib import Path
import subprocess
import tempfile


SCRIPT = Path(__file__).resolve().with_name("revival-wol")


def executable(path, script):
    path.write_text(script)
    path.chmod(0o700)


with tempfile.TemporaryDirectory(prefix="revival-wol-") as temp:
    work = Path(temp)
    dt = work / "compatible"
    dt.write_bytes(b"qnap,ts419\0marvell,kirkwood\0")
    (work / "mode").write_text("d\n")
    (work / "driver").write_text("mv643xx_eth\n")
    (work / "phy").write_text("0\n")
    (work / "supported").write_text("pg\n")
    executable(work / "ethtool", f"""#!/bin/sh
set -eu
cd '{work}'
case "$#" in
    1)
        test "$1" = eth0
        printf 'PHYAD: %s\nSupports Wake-on: %s\nWake-on: %s\n' \
            "$(cat phy)" "$(cat supported)" "$(cat mode)"
        ;;
    2) test "$*" = '-i eth0'; printf 'driver: %s\n' "$(cat driver)" ;;
    4)
        test "$1:$2:$3" = '-s:eth0:wol'
        printf '%s\n' "$4" >> writes
        if [ ! -e ignore ]; then printf '%s\n' "$4" > mode; fi
        ;;
    *) exit 1 ;;
esac
""")
    script = SCRIPT.read_text()
    for source, dest in (("/usr/libexec/revival/chassis/ethtool", "ethtool"),
                         ("/sys/firmware/devicetree/base/compatible", "compatible"),
                         ("/run/revival-wol.lock", "lock")):
        script = script.replace(source, str(work / dest))
    executable(work / "wol", script.replace('$(id -u)', '0'))

    def call(action, code=0, part="", port="eth0"):
        result = subprocess.run([work / "wol", action, port], capture_output=True, text=True, timeout=3)
        assert result.returncode == code and part in (result.stdout + result.stderr), result

    call("status", part="mode=d poweroff=unverified")
    assert not (work / "writes").exists()
    call("arm", part="mode=g poweroff=unverified")
    call("arm", part="mode=g poweroff=unverified")
    call("disarm", part="mode=d poweroff=unverified")
    call("arm", code=1, part="two onboard", port="lo")
    call("poweroff", code=2, part="Usage:")
    (work / "phy").write_text("1\n")
    call("arm", code=1, part="unexpected PHY")
    (work / "phy").write_text("0\n")
    (work / "driver").write_text("other\n")
    call("arm", code=1, part="expected the Kirkwood")
    (work / "driver").write_text("mv643xx_eth\n")
    (work / "supported").write_text("p\n")
    call("arm", code=1, part="magic packet mode unsupported")
    (work / "supported").write_text("pg\n")
    dt.write_bytes(b"another,board\0marvell,kirkwood\0")
    call("arm", code=1, part="expected TS-419")
    assert (work / "writes").read_text() == "g\nd\n"

    dt.write_bytes(b"qnap,ts419\0marvell,kirkwood\0")
    (work / "ignore").touch()
    call("arm", code=1, part="PHY did not confirm")
    assert (work / "writes").read_text() == "g\nd\ng\n"
print("PASS WoL status is read-only, config is scoped, idempotent and verified by PHY readback")
