"""Two-phase fit and locked OOD evaluation. No external dependencies."""
import argparse
import hashlib
import json
from pathlib import Path

from audit import census, sensitivity
from model import fit, readable
from pilot import HERE, PLAN, encode
from score import fraction, hashes, load, scores, write


def pin(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sources():
    return {f.name:pin(f) for f in sorted(HERE.glob("*.py"))} | {"split.json":pin(HERE/"split.json")}


def save(path, data):
    path.write_text(encode(data)+"\n")


def train(out, k5, sim06):
    save(out/"census.json", census(k5))
    save(out/"sensitivity.json", sensitivity(sim06))
    train_rows = load(out,"train")
    validation = load(out,"validation")
    if hashes(train_rows) & hashes(validation):
        raise ValueError("cross-split trace reuse")
    curve = []
    for quarter in (1, 2, 4):
        subset = fraction(train_rows, quarter)
        model = fit(subset)
        report = list(scores(model, validation))
        curve.extend(dict(train_pct=25*quarter, n_train=len(subset), fixed=model["fixed"], **r)
                     for r in report if r["group"] == "all")
    write(out/"curve.tsv", curve)
    write(out/"validation.tsv", report)
    write(out/"train.tsv", list(scores(model, train_rows)))
    save(out/"model.json", model)
    (out/"tree.txt").write_text("\n".join(readable(model["tree"]))+"\n")
    lock = dict(source=sources(), inputs=PLAN, model_sha256=pin(out/"model.json"),
                training=pin(out/"train.jsonl"), validation=pin(out/"validation.jsonl"),
                trace_hashes=sorted(hashes(train_rows+validation)))
    save(out/"lock.json", lock)
    print(pin(out/"lock.json"))


def test(out, expected):
    if pin(out/"lock.json") != expected:
        raise ValueError("lock mismatch")
    lock = json.loads((out/"lock.json").read_text())
    if (lock["source"] != sources() or lock["model_sha256"] != pin(out/"model.json")
            or lock["training"] != pin(out/"train.jsonl")
            or lock["validation"] != pin(out/"validation.jsonl")):
        raise ValueError("code, models or input changed after fit")
    model = json.loads((out/"model.json").read_text())
    rows = load(out, "test")
    if hashes(rows) & set(lock["trace_hashes"]):
        raise ValueError("held-out traces already seen")
    write(out/"test.tsv", list(scores(model, rows)))
    save(out/"manifest.json", dict(source=sources(), protocol=pin(HERE/"PROTOCOL.md"),
                                  lock=expected, plan=PLAN,
                                  file_hashes={name:pin(out/name) for name in [
                                      "train.jsonl","validation.jsonl","test.jsonl","train.tsv",
                                      "validation.tsv","test.tsv","curve.tsv","model.json",
                                      "tree.txt","sensitivity.json","census.json","lock.json"]}))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    t = commands.add_parser("fit")
    t.add_argument("out", type=Path)
    t.add_argument("k5", type=Path)
    t.add_argument("sim06", type=Path)
    e = commands.add_parser("test")
    e.add_argument("out", type=Path)
    e.add_argument("lock")
    args = parser.parse_args()
    if args.command == "fit":
        train(args.out, args.k5, args.sim06)
    else:
        test(args.out, args.lock)


if __name__ == "__main__":
    main()
