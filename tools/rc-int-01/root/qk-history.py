"""Public record of all RC-INT-01 QK attempts including partial pairs."""
import json
from pathlib import Path
import runpy
import sys

reader = runpy.run_path(str(Path(__file__).with_name("qk-report.py")))
digest, read, require = (reader[k] for k in ("digest", "read", "require"))


def attempts(base):
    for i in range(6):
        path = base / f"q{i}"
        src = path / "src/tools/kirkwood-sim/qk01"
        config = json.loads((src / "inputs.json").read_bytes())
        root = config["sha256"]["root"]
        timeo = 50 if i == 4 else 5
        if i >= 4:
            require(f"grep 'timeo={timeo},'" in (src / "services.py").read_text(), "mount guard")
        pair = path / "pair"
        complete = (pair / "comparison.json").is_file()
        if complete:
            reader["inspect"](path, root)
        rows = []
        for run in sorted(pair.glob("r[12]")):
            failure, packet = run / "failure.json", run / "packet.json"
            require(failure.exists() != packet.exists(), "ambiguous result")
            artifact = failure if failure.exists() else packet
            result = read(artifact)
            row = dict(id=result["run"]["id"], replica=result["run"]["replica"],
                       evidence=artifact.name, sha256=digest(artifact))
            if failure.exists():
                row.update(phase=result["phase"], error=result["error"])
                log = path.with_suffix(".log").read_text()
                if "Input/output error" in log and "('limit'," in log:
                    row["diagnostic"] = "limit-nfs-io-error"
                else:
                    require("wait $qkpid" in log, "unknown failure")
                    row["diagnostic"] = "nfs-job-check-failed"
            else:
                row["requests"] = len(result["guest"]["events"])
            rows.append(row)
        require(len(rows) == 2 if complete else any("error" in r for r in rows), "missing run")
        yield dict(attempt=path.name, root_sha256=root, rev2=i >= 3, nfs_timeo_ds=timeo,
                   services_sha256=digest(src / "services.py"), paired=complete, records=rows)


if __name__ == "__main__":
    print(json.dumps(dict(fit_allowed=False, temporal_validation=False, source="emulated",
                          attempts=list(attempts(Path(sys.argv[1])))), indent=2, sort_keys=True))
