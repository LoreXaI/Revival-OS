"""Reproduce the two independent MEM-03 reviews from anonymous relative records."""
import gzip
import json
from pathlib import Path
from hashlib import sha256
from . import parity, score, stock, accounting, native, native_plan

DATA = Path(__file__).resolve().parents[5] / "wiki/docs/testing/evidence/mem03-close/v1"


def check(directory=DATA):
    def read(name):
        return json.loads((directory / name).read_bytes())

    def pinned(name, digest):
        if sha256((directory / name).read_bytes()).hexdigest() != digest:
            raise ValueError(f"{name} changed")
        return read(name)

    protocol = pinned("protocol-v1.json", "850d4e5a7acb6280ba36b54f58e9aa7f6cf4446086853ac3ce282afbdb805c97")
    prior = pinned("prior.json", "41f7c4efcbeb82f7d11850f443e3edbc6f00370acfe3ef0fea635bb9b388e98e")
    control = stock.report(read("aa.json"), protocol["AA"])
    accounts = accounting.report(read("aa.json"), read("exposure.json"))
    samples = json.loads(gzip.decompress((directory / "reader.json.gz").read_bytes()))
    results = parity.report(samples)
    errors = score.score(results, prior)
    for name, value in (("stock", control), ("accounts", accounts), ("measured", results), ("residuals", errors),
                        ("qd1", parity.first_depth(results)), ("native", native.evaluate()),
                        ("native-plan", native_plan.plan())):
        if value != read(name + ".json"):
            raise ValueError(f"{name} mismatch")
    return control, results, errors


if __name__ == "__main__":
    aa, xor, residuals = check()
    print("A/A over limits", aa["noisy"])
    for g in xor["groups"]:
        print(g["size_B"], g["reference"], g["median_pct"], g["passed"])
    print(len(residuals["rows"]), "forecast comparisons")
