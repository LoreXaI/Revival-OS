"""Offline verifier for an administrator's exported JSON. Never writes to storage."""
import base64
import hashlib
import io
import json
from pathlib import Path
import re
import struct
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


def saved_member(raw, role, sectors):
    """Check the pre-update 1.0 image independently of the manifest digests."""
    sb = raw[4096:]
    def num(at, size=4):
        return int.from_bytes(sb[at:at+size], "little")

    count = num(220)
    require(2 <= count <= 1920 and num(160) < count, "member index")
    covered = sb[:216] + bytes(4) + sb[220:256+2*count]
    total = sum(v[0] for v in struct.iter_unpack("<I", covered + bytes(-len(covered) % 4)))
    require(num(216) == ((total & 0xffffffff) + (total >> 32)) & 0xffffffff, "MD checksum")
    roles = struct.unpack_from(f"<{count}H", sb, 256)
    require(roles[num(160)] == role and sorted(r for r in roles if r != 65535) == [0, 1],
            "member roles")
    require(num(0) == 0xa92b4efc and num(4) == 1 and not num(8, 8) and
            num(72) == 1 and not num(76) and not num(88) and num(92) == 2 and
            not num(96) and not num(124) and not num(128, 8) and
            128 <= sectors <= (2**63-1)//512 and
            10 <= num(80, 8) <= num(136, 8) <= num(144, 8) and
            num(80, 8) % 2 == 0 and num(80, 8) <= num(144, 8)-8 and
            num(164) == 0 and sb[184:192] == bytes(8) and num(200, 8) and
            num(208, 8) == 2**64-1 and sb[224:256] == bytes(32) and
            any(sb[16:32]) and any(sb[168:184]) and
            raw[:4096] in (bytes(4096), b"\xff"*4096), "legacy metadata")
    return sb[16:96], sb[200:216], roles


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
            require(info.offset_data + info.size <= len(data), "truncated archive")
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
    members = []
    for i, line in enumerate(lines[1:]):
        name, sectors, position, digest = line.split()
        require(name == f"role{i}.bin", "role")
        raw = records[name]
        require(len(raw) == 8192 and sha(raw) == digest, name)
        sb = raw[4096:]
        members.append(saved_member(raw, i, int(sectors)))
        require(sb[16:32].hex() == job["array_uuid"].replace(":", "") and
                int.from_bytes(sb[144:152], "little") == int(position) == ((int(sectors)-16) & ~7)
                and sb[185:192] == bytes(7), "geometry")
        key += (int(sectors).to_bytes(8, "little") + sb[4:100] + sb[128:160] +
                sb[160:164] + sb[168:184] + bytes([i]))
    require(members[0] == members[1] and
            records["role0.bin"][4096+168:4096+184] != records["role1.bin"][4096+168:4096+184], "pair")
    require(sha(key) == job["token"], "identity")
    return {"bytes": len(data), "sha256": sha(data), "files": len(records)}


if __name__ == "__main__":
    path = Path(sys.argv[1])
    require(path.is_file() and path.stat().st_size <= 100000, "input")
    print(json.dumps(verify(json.loads(path.read_bytes(), object_pairs_hook=unique))))
