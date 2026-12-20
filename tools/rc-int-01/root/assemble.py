"""Build pinned r4 derivatives offline, then check every staged file by extraction."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess as sp
import tempfile

HERE = Path(__file__).resolve().parent
R4 = "65c00ffdad2cb00efa58563571c1eae24d9935d3dbcceafa3640c78368f345fc"
MODULES = "lib/modules/6.12.119-lcd-lab-revival-direct-services"
S0 = set((HERE / "s0.paths").read_text().splitlines())
CLOCK = "1797724800"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def inventory(folder):
    result = {}
    for p in sorted(folder.rglob("*")):
        name = str(p.relative_to(folder))
        if p.is_symlink():
            result[name] = ("link", os.readlink(p))
        elif p.is_file():
            result[name] = ("regular", sha(p))
    return result


def extract(image, out):
    out.mkdir()
    proc = sp.run(["debugfs", "-R", "rdump / .", image], cwd=out, check=True,
                  text=True, capture_output=True)
    for line in proc.stderr.splitlines():
        require(line.startswith("debugfs ") or "while changing ownership" in line
                or "while creating special file" in line, line)
    return inventory(out)


def write(image, entries, temp):
    commands = []
    parents = {str(Path(name).parent) for name in entries}
    for path in sorted(parents):
        if path.endswith("/samba-s1"):
            commands.extend([f"mkdir /{path}", f"set_inode_field /{path} mode 040755"])
    for i, (path, entry) in enumerate(entries.items()):
        src, mode, old = entry
        require(re.fullmatch(r"[a-zA-Z0-9_+./-]+", path) and ".." not in path, path)
        local = f"object-{i}"
        (temp / local).symlink_to(src)
        if old is not None:
            commands.append("rm /" + path)
        commands.extend([f"write {local} /{path}", f"set_inode_field /{path} mode 010{mode:04o}"])
        for attr in ("atime", "mtime", "ctime", "crtime"):
            commands.append(f"set_inode_field /{path} {attr} @{CLOCK}")
    proc = sp.run(["debugfs", "-w", "-f", "-", image], cwd=temp, text=True, check=True,
                  input="\n".join(commands)+"\n", capture_output=True)
    require(len(proc.stderr.splitlines()) == 1, proc.stderr)
    sp.run(["e2fsck", "-fn", image], check=True, stdout=sp.DEVNULL)
    for path, (_, mode, _) in entries.items():
        data = sp.check_output(["debugfs", "-R", "stat /"+path, image], text=True,
                               stderr=sp.DEVNULL)
        require(f"Mode:  {mode:04o}" in data and "User:     0   Group:     0" in data
                and "Links: 1 " in data and "Type: regular" in data, path)


def build(r4, out, stage, modules=None, overlay=None):
    out = out.absolute()
    require(sha(r4) == R4 and r4.stat().st_size == 128 << 20, "wrong base")
    require(not out.exists() and not out.is_symlink(), "new output required")
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        temp = Path(tmp)
        before = extract(r4.resolve(), temp/"base")
        expected = before.copy()
        delta = {}
        for folder in [stage, *([modules] if modules else [])]:
            files = inventory(folder)
            if folder == modules:
                names = {p for p in before if p.startswith(MODULES+"/")}
                require(len(names) == 63 and set(files) == names, "incomplete module set")
            for name, value in files.items():
                previous = before.get(name)
                if value == previous:
                    continue
                require(value[0] == "regular" and (previous is None or previous[0] == "regular"), name)
                target = temp/"base"/name
                src = (folder/name).resolve(strict=True)
                mode = stat.S_IMODE((target if previous else src).stat().st_mode)
                require(mode in (0o644, 0o755, 0o600), name)
                delta[name] = src, mode, previous
                expected[name] = value
            if folder == stage:
                require(set(delta) == S0, f"unexpected resident delta {set(delta) ^ S0}")
        if overlay:
            require(not modules, "XOR requires unchanged S0")
            pins = {name: ("regular", digest) for digest, name in
                    (line.split() for line in (HERE/"s1.sha256").read_text().splitlines())}
            require(len(pins) == 5 and inventory(overlay) == pins, "S1 overlay drift")
            for name in sorted(pins):
                src = overlay/name
                old = before.get(name)
                require(name not in delta and (old is None) == ("/samba-s1/" in name), name)
                mode = 0o644 if name.endswith("/SHA256SUMS") else 0o755
                require(stat.S_IMODE(src.stat().st_mode) == mode, name)
                delta[name] = src.resolve(strict=True), mode, old
                expected[name] = pins[name]
        image = temp/"system.ext4"
        shutil.copyfile(r4, image)
        write(image, delta, temp)
        actual = extract(image, temp/"verify")
        require(expected == actual, "readback mismatch")
        audit = HERE.parents[2]/"buildroot/full-system/workload/launch-audit.py"
        sp.run(["python3", "-B", audit, temp/"verify", "--require-overlay", "storage",
                "--require-overlay", "media"], check=True, stdout=sp.DEVNULL)
        require(sha(r4) == R4, "input drift")
        report = dict(base=R4, sha256=sha(image), size=image.stat().st_size,
                      regular_and_link_count=len(actual),
                      changes={name:dict(old=old[1] if old else None, mode=oct(mode),
                                         sha256=actual[name][1]) for name, (_, mode, old) in delta.items()})
        with out.with_suffix(".json").open("x") as f:
            json.dump(report, f, indent=2, sort_keys=True)
            f.write("\n")
        os.link(image, out)
        print(out.name, report["sha256"], len(delta))


if __name__ == "__main__":
    os.umask(0o077)
    os.environ.update(LC_ALL="C", E2FSPROGS_FAKE_TIME=CLOCK)
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("r4", "out", "stage", "--modules", "--overlay"):
        parser.add_argument(name, type=Path)
    build(**vars(parser.parse_args()))
