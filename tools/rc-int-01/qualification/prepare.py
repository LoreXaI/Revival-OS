"""Materialize the pinned XOR guest matrix outside Git, retaining the candidate's fixtures."""
import argparse
import hashlib
from pathlib import Path
import subprocess as sp

REPO = Path(__file__).resolve().parents[3]
XOR = "69f765eca8aa67ee07dc12d0590006484b780ba4"
ORIGIN = "tools/async-tx-dma/md/"


def blob(name):
    return sp.check_output(["git", "-C", REPO, "show", f"{XOR}:{ORIGIN}{name}"]).decode()


def replace(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f"unmatched fixture edit: {old}")
    return text.replace(old, new)


def main(out):
    target = out / ORIGIN
    target.mkdir(parents=True)
    for tree in ("buildroot", "docs"):
        (out / tree).symlink_to(REPO / tree)
    summary = replace(blob("summary.py"), 'sha(HERE / "matrix.py")',
                      'sha(HERE / ("base.py" if directory.name == "BASE" else "matrix.py"))')
    (target / "summary.py").write_text(summary)
    (target / "rescue-r4.patch").write_text(blob("rescue-r4.patch"))
    pair = replace(blob("build.sh"), "src=$lab/r4-root-md/lcd-lab/source",
                   'src=$(realpath "${4:?patched source}")')
    (target / "build.sh").write_text(pair)
    # No DMA subsystem on the original guest. Preserve its config and suffix.
    base = replace(pair, 'OFF) action=--disable;; ON) action=--enable;;', 'BASE) :;;')
    base = replace(base, '"$src/scripts/config" --file kernel/.config --enable DMADEVICES "$action" ASYNC_TX_DMA',
                   'cmp "$base" kernel/.config')
    base = replace(base, "DMADEVICES DMA_OF DMA_ENGINE MD", "MD")
    base = replace(base, "grep -qx '# CONFIG_ASYNC_TX_DMA is not set' kernel/.config",
                   'cmp "$base" kernel/.config')
    base = base.replace("-arm926-xor-lab", "-arm926-md-lab")
    (target / "base.sh").write_text(base)

    matrix = replace(blob("matrix.py"), 'root = lab / "r4-root-md/candidate.ext4"',
                     'root = Path(os.environ["TARGET_ROOT"]).resolve()')
    matrix = replace(matrix, 'ROOT = "65c00ffdad2cb00efa58563571c1eae24d9935d3dbcceafa3640c78368f345fc"',
                     'ROOT = os.environ["TARGET_SHA256"]')
    matrix = replace(matrix, 'choices=["OFF", "ON"]', 'choices=["BASE", "OFF", "ON"]')
    # The historical minimum free space applies to the host disk. Temporary
    # guest disks live on tmpfs with 256 MiB enough per VM.
    matrix = replace(matrix, 'tempfile.TemporaryDirectory(dir=profile)', 'tempfile.TemporaryDirectory()')
    (target / "matrix.py").write_text(matrix)
    matrix = matrix.replace("-arm926-xor-lab", "-arm926-md-lab")
    matrix = replace(matrix, 'test -d /sys/class/dma && test -z "$(ls -A /sys/class/dma)"',
                     'test ! -d /sys/class/dma')
    matrix = replace(matrix, 'test -z "$(ls -A /sys/class/dma)"', 'test ! -d /sys/class/dma')
    (target / "base.py").write_text(matrix)
    # Run only the signed prepare/install/rollback path. Both images are
    # exact builds with the same state and Samba formats as the r4 fixture.
    rescue = blob("rescue.sh")
    start = rescue.index('cp "$lab/1.91-rc1')
    end = rescue.index("trap ", start)
    rescue = rescue[:start] + """cp "$BASE_ROOT" incumbent.ext4
cp "$TARGET_ROOT" candidate.ext4
echo "$BASE_SHA256  incumbent.ext4" >SHA256SUMS
echo "$TARGET_SHA256  candidate.ext4" >>SHA256SUMS
""" + rescue[end:]
    rescue = rescue[:rescue.index("# Check the unmodified installer first")] + rescue[rescue.index("patch --batch"):]
    rescue = replace(rescue, "stock.log stock-verdict.log", "")
    (target / "rescue.sh").write_text(rescue)
    receipt = target / "files.sha256"
    receipt.write_text("".join(hashlib.sha256(p.read_bytes()).hexdigest() + "  " + p.name + "\n"
                               for p in sorted(target.iterdir()) if p.is_file()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    main(parser.parse_args().out)
