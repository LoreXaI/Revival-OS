"""Instrumented, temporary, non-networked ARM926 sessions."""
from pathlib import Path
import os
import subprocess as sp
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "r-ml-01"))
from boot import base, orig, sha

class CompleteHalt(base.pexpect.spawn):
    # The base runner checks the complete marker, so wait for all its bytes.
    def expect(self, pattern, *args, **kwargs):
        if isinstance(pattern, list) and "System halted" in pattern:
            pattern = ["System halted instead" if s=="System halted" else s for s in pattern]
        return super().expect(pattern, *args, **kwargs)


def replace(s, old, new):
    if s.count(old) != 1:
        raise ValueError(old)
    return s.replace(old, new)


def setup(folder, p, tag, mode, case, work):
    image, _ = orig(folder, p, tag, mode, case, work)
    k = folder / "kit"
    for ext, dest in ((".ko", "raid1.ko"), (".note", "note")):
        file = tree / (tag + ext)
        base.check(sha(file) == pins[file.name], file.name)
        (k / dest).write_bytes(file.read_bytes())
    (k / "expected").write_text(sha(k / "raid1.ko") + "  raid1.ko\n")
    for name in ("helpers.sh", "under.sh", "safety.sh"):
        (k / name).write_bytes((HERE / name).read_bytes())
    sp.run([p["cc"], "-O2", "-Wall", "-Wextra", "-Werror", "-static",
            HERE / "pressure.c", "-o", k / "pressure"], check=True)
    file = k / "guest.sh"
    script = replace(file.read_text(), 'if test "$mode" = functional; then\n',
                     '. /mnt/helpers.sh\nsetpool 2 0\nif test "$mode" = functional; then\n')
    file.write_text(script)
    file = k / "functional.sh"
    script = replace(file.read_text(), 'echo idle > "$md/sync_action"\nwait_done',
                     'echo idle > "$md/sync_action"\nwait_done\nobserve cancelled')
    script = replace(script, 'echo "MISMATCH ', 'observe "multi-$op"\n    echo "MISMATCH ')
    file.write_text(script + "\n. /mnt/safety.sh\n")
    file = k / "recover.sh"
    file.write_text(replace(file.read_text(), "clean_check check",
                            "observe recovery\nclean_check check\nobserve rebuilt"))
    file = k / "fault.sh"
    file.write_text(replace(file.read_text(), "echo FAULT-EIO",
                            "observe error\necho FAULT-EIO") + "\nobserve retry\n")
    manifest = {f.name: sha(f) for f in sorted(k.iterdir()) if f.name != "checks"}
    (k / "checks").write_text("".join(f"{h}  {n}\n" for n,h in manifest.items()))
    image.unlink()
    sp.run(["mkfs.ext4", "-qF", "-d", k, image, "16M"], check=True, stdout=sp.DEVNULL)
    return image, manifest


if __name__ == "__main__":
    os.umask(0o077)
    lab, tree, out = [Path(p).resolve() for p in sys.argv[1:4]]
    work = lab / "lab-results/raid1-opt-01/c"
    pins = {k:v for v,k in (line.split() for line in (HERE/"pins.sha256").read_text().splitlines())}
    base.check(os.getpriority(os.PRIO_PROCESS, 0) == 19 and os.sched_getaffinity(0) <= {6,7}, "cpu")
    base.check(str(tree).startswith("/tmp/") and out.is_relative_to(lab / "lab-results/r-ml-02/safety"), "scope")
    p = base.inputs(lab, work)
    p["kernel"] = tree / "linux/arch/arm/boot/zImage"
    base.check(sha(p["kernel"]) == pins["arch/arm/boot/zImage"], "kernel")
    base.setup = setup
    base.pexpect.spawn = CompleteHalt
    for request in sys.argv[4:]:
        tag, mode = request.split("-")
        base.check(tag in ("REF","C4","LDMIA") and mode in ("functional","fault0","fault1"), "profile")
        base.check(not any((d/"STOP").exists() for d in (work, work/"pacing", out, out.parent, out.parent.parent)), "stop")
        base.boot(p, base.CASES[1], tag, mode, out / request, work)
