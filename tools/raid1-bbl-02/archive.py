"""Offline verifier for an administrator's exported JSON. Never writes to storage."""
import base64
import hashlib
import io
import json
from pathlib import Path
import re
import sys
import tarfile


def require(cond, message):
    if not cond:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def unique(items):
    result = dict(items)
    require(len(items) == len(result), "duplicate key")
    return result


def verify(doc):
    require(set(doc) == {"schema", "id", "base64"} and doc["schema"] == 1 and
            re.fullmatch("[0-9a-f]{32}", doc["id"]), "header")
    parts = doc["base64"]
    require(isinstance(parts, list) and 1 <= len(parts) <= 16, "parts")
    data = b""
    for part in parts:
        chunk = base64.b64decode(part, validate=True)
        require(len(data) % 4096 == 0 and 0 < len(chunk) <= 4096 and len(chunk) % 512 == 0, "chunk")
        data += chunk
    records = {}
    cursor = 0
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:") as tar:
        for name in ("intent", "services", "manifest", "role0.bin", "role1.bin"):
            info = tar.next()
            require(info and info.type == tarfile.REGTYPE and info.name == name and
                    info.mode == 0o600 and info.uid == info.gid == 0 and 0 < info.size <= 8192 and
                    info.offset == cursor and info.offset_data == cursor + 512, name)
            records[name] = tar.extractfile(info).read()
            cursor += 512 + ((info.size + 511)//512)*512
    require(data[cursor:] == bytes(1024), "unexpected trailer")
    job = json.loads(records["intent"], object_pairs_hook=unique)
    require(job["mode"] == "enable-bbl" and job["id"] == doc["id"] and
            job["services_sha256"] == sha(records["services"]) and job["mdadm"] == "4.3", "intent")
    require(records["services"].decode().split()[:3] ==
            [job[k] for k in ("array_uuid", "filesystem_uuid", "boot")], "policy")
    lines = records["manifest"].decode().splitlines()
    require(len(lines) == 3 and lines[0] == f"BBL1 {job['token']} {job['array_uuid']}", "manifest")
    key = b""
    for i, line in enumerate(lines[1:]):
        name, sectors, position, digest = line.split()
        require(name == f"role{i}.bin", "role")
        raw = records[name]
        require(len(raw) == 8192 and sha(raw) == digest, name)
        sb = raw[4096:]
        require(sb[16:32].hex() == job["array_uuid"].replace(":", "") and
                int.from_bytes(sb[144:152], "little") == int(position) == ((int(sectors)-16) & ~7)
                and sb[185:192] == bytes(7), "geometry")
        key += (int(sectors).to_bytes(8, "little") + sb[4:100] + sb[128:160] +
                sb[160:164] + sb[168:184] + bytes([i]))
    require(sha(key) == job["token"], "identity")
    return {"bytes": len(data), "sha256": sha(data), "files": len(records)}


if __name__ == "__main__":
    path = Path(sys.argv[1])
    require(path.is_file() and path.stat().st_size <= 100000, "input")
    print(json.dumps(verify(json.loads(path.read_bytes(), object_pairs_hook=unique))))
