"""Private archive to anonymous S1V1 streams. No connection or device."""
import hashlib
import json
from pathlib import Path
import sys


def sha(b):
    return hashlib.sha256(b).hexdigest()


def need(condition):
    if not condition:
        raise ValueError("archive mismatch")


def extract(base, out):
    attempt = base/"attempt"
    manifest = (attempt/"manifest.json").read_bytes()
    need(sha(manifest) == "cafe25ba3aa86e2b6f15a8a7296dae464756e16452e2fbb5a8003d9e647733ff")
    files = json.loads(manifest)
    need(len(files)==11 and all(sha((attempt/k).read_bytes())==v for k,v in files.items()))
    gate = json.loads((attempt/"gate.json").read_bytes())
    admission = (base/"admission.json").read_bytes()
    need(sha(admission)==gate["admission_sha256"])
    need(gate["ordered_profiles"]==["ram","tx"])
    need(sha(Path(__file__).with_name("PINS").read_bytes())==gate["kit_sha256"])
    need(gate["elf_sha256"]=="f22480ee478244cb67b45268f9fe83c9a25f89d811da9e45a09e3324c82cade7")
    cesa = json.loads(admission)["cesa"]
    need(cesa["nfs_max_block_size"]=="65536")
    proof = dict(manifest_sha256=sha(manifest), admission_sha256=sha(admission),
                 elf_sha256=gate["elf_sha256"], pins_sha256=gate["kit_sha256"],
                 drivers=cesa["drivers"], nfs_max_block_size_B=65536)
    contents = {}
    for mode in ["ram","tx"]:
        p=attempt/mode
        raw=(p/"stdout").read_bytes()
        lines=raw.splitlines(keepends=True)
        stream=b"".join(x for x in lines if x.startswith((b"S1V1 ",b"ROW ",b"NS ",b"DONE ")))
        need(stream and stream in raw and raw.endswith(b"MEM04C_POST scope_absent\n"))
        result=json.loads((p/"result.json").read_bytes())
        rpc=json.loads((p/"rpc.json").read_bytes())
        need(rpc["rc"]==0 and rpc["issue"] is None and not (p/"stderr").read_bytes())
        need(all(result["start"][k]==result["end"][k] for k in ("blocks","services")))
        drivers=[x.decode().split() for x in lines if x.startswith(b"cesa_driver ")]
        need(drivers==cesa["drivers"]*2)
        need({x[1] for x in drivers}=={"mv-cbc-aes","mv-ecb-aes"})
        need(all(x[3:]==["skcipher","marvell_cesa","passed"] for x in drivers))
        irq=[x.decode().split() for x in lines if x.startswith(b"cesa_irq ")]
        need(len(irq)==2 and all(x[1]=="38:" and x[3]=="f1030000.crypto" for x in irq))
        counts=[int(x[2]) for x in irq]
        need(counts[1]-counts[0]==result["cesa_irq_delta"]==(7056 if mode=="tx" else 0))
        proof[mode]=dict(irq38=counts,stdout_sha256=sha(raw),stream_sha256=sha(stream),
                         services_and_io_unchanged=True,scope_absent=True,rc=0)
        contents[mode+".txt"]=stream
    out.mkdir()
    for name,value in contents.items():
        (out/name).write_bytes(value)
    (out/"proof.json").write_text(json.dumps(proof,indent=2)+"\n")


if __name__=="__main__":
    extract(Path(sys.argv[1]), Path(sys.argv[2]))
