"""Write a versioned manifest of the public extracts, from committed tooling."""
from pathlib import Path
import subprocess as sp
import hashlib,json,sys
T=Path(__file__).resolve().parent
def sha(f):
    return hashlib.sha256(f.read_bytes()).hexdigest()
def git(*args):
    return sp.check_output(["git",*args],cwd=T,text=True).strip()
def manifest(root,commit):
    files=git("ls-tree","-r","--name-only",commit,"--",".").splitlines()
    sources={}
    for f in files:
        assert git("hash-object",f)==git("rev-parse",commit+":tools/r-ml-02/"+f),f
        sources[f]=sha(T/f)
    return dict(tool_commit=commit,source_sha256=sources,campaign="R-ML-02",version=1,
        base=git("rev-parse","877b5ef^{commit}"),physical=git("rev-parse","b79d163^{commit}"),
        selection=git("rev-parse","6592c76^{commit}"),method=git("rev-parse","9b23c44^{commit}"),
        private="out/lab-results/r-ml-02/{panels,replay,pause,safety,mixed,arm,back,second/timed,ramcontrol}",
        units="Monotonic guest ns in traces and observations, 512 B sectors, 100 Hz CPU ticks, MiB/s, summary latencies in ms except explicit ns/us",
        scope="Synthetic ARM926 Linux 6.12.119 256 MiB UP, two SCSI members. No NAS. Previous physical data only in bus.json. No SLAs inferred from TCG.",
        inputs="Raw console and boot hashes in samples, replay, gate, trace, mixed_samples, safety-samples, pause-samples, queue-samples and ram-samples. Physical extraction SHA in bus. ARM verification recipe and pins under arm.",
        run="bash tools/r-ml-02/verify.sh",limitations="Original console transcripts, executable images and host archives required to re-extract. Three truncated safety sessions and one truncated traced halt excluded.",
        sha256={f.name:sha(f) for f in sorted(root.iterdir()) if f.name not in ("manifest.json","SHA256SUMS.txt")})
if __name__=="__main__":
    root=Path(sys.argv[1])
    path=root/"manifest.json"
    if sys.argv[2]=="--check":
        doc=json.loads(path.read_text())
        if manifest(root,doc["tool_commit"])!=doc: raise ValueError("manifest")
    else:
        path.write_text(json.dumps(manifest(root,git("rev-parse",sys.argv[2]+"^{commit}")),indent=2,sort_keys=True)+"\n")
        (root/"SHA256SUMS.txt").write_text("".join(sha(f)+"  "+f.name+"\n" for f in sorted(root.iterdir()) if f.name!="SHA256SUMS.txt"))
