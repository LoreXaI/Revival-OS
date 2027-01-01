"""Verifica il confronto pubblicato usando le durate delle 14 letture."""
import json
from fractions import Fraction
from pathlib import Path

HERE = Path(__file__).parent
runs = json.loads((HERE / "local.json").read_text())
decision = json.loads((HERE / "decision.json").read_text())


def series(run, modes, settings):
    rows = run["rows"]
    assert [row["mode"] for row in rows] == modes
    assert [row["md_KiB"] for row in rows] == settings
    speeds = []
    for row in rows:
        assert row["MiB"] == 264 and row["request_KiB"] == 128
        if row["mode"]:
            assert row["grants"] > 0
            assert row["no_growth_B"] == max(0, 264 * 2**20 - row["last_B"])
        else:
            assert "grants" not in row
        sectors = sum(member[2] for member in row["members"].values())
        assert sectors - 264 * 2048 == row["extra_sectors"]
        speed = Fraction(264 * 10**9, row["elapsed_ns"])
        assert float(speed) == row["MiB_s"]
        speeds.append(speed)
    return speeds


if not __debug__:
    raise SystemExit("Eseguire senza -O")
assert len(runs) == 4 and len(decision["orders"]) == 2
for i, modes in enumerate(([0, 3, 8, 0], [0, 8, 3, 0])):
    control = series(runs[3 * i], [0, 0, 0], [128, 512, 128])[1]
    measured = series(runs[i + 1], modes, [128] * 4)
    reference = (measured[0] + measured[-1]) / 2
    spread = abs(measured[0] - measured[-1])
    margin = control - reference
    expected = decision["orders"][i]
    ordered = [measured[0], measured[modes.index(3)], measured[modes.index(8)],
               measured[-1], control]
    assert list(map(float, ordered)) == expected["values"]
    for field, value in (("ref", reference), ("noise", spread), ("margin", margin)):
        assert abs(float(value) - expected[field]) < 1e-10
    assert margin <= spread and expected["separated"] is False
    print(modes, "MiB/s", round(float(margin), 3), "<=", round(float(spread), 3))
assert decision["grow"] == decision["compact"] == "margin_not_repeatable"
