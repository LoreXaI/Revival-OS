"""Verify a versioned set of evidence through local MkDocs HTML links.

Usage: python3 wiki/verify-evidence.py SITE TOPIC VERSION
The page is testing/TOPIC.html. Attachments are under testing/evidence/TOPIC/VERSION.
No browser, server, socket or network access required.
"""
import argparse
from hashlib import sha256
from html.parser import HTMLParser
import json
from pathlib import Path
import re
from urllib.parse import urlsplit, unquote


def require(condition, message):
    if not condition:
        raise ValueError(message)


class Links(HTMLParser):
    def __init__(self, path):
        super().__init__()
        self.base = path.parent
        self.files = set()
        self.feed(path.read_text(encoding="utf-8"))
        self.close()

    def handle_starttag(self, tag, attrs):
        if tag != "a":
            return
        url = urlsplit(dict(attrs).get("href") or "")
        path = Path(unquote(url.path))
        if not (url.scheme or url.netloc or path.is_absolute()):
            self.files.add((self.base / path).resolve())


def verify(site, topic, version):
    for slug in (topic, version):
        require(re.fullmatch(r"[a-z0-9][a-z0-9._-]*", slug), "invalid slug")
    base = site.resolve() / "testing"
    page = base / (topic + ".html")
    require(page in Links(base / "index.html").files, "missing topic link")
    links = Links(page).files
    folder = base / "evidence" / topic / version
    manifest = json.loads((folder / "manifest.json").read_bytes())
    attachments = manifest["attachments"]
    require(manifest["topic"] == topic and manifest["version"] == version, "wrong edition")
    require(attachments and manifest["sources"] and manifest["reproduce"], "missing provenance")
    expected = set(attachments) | {"manifest.json", "SHA256SUMS.txt"}
    require(expected == {p.name for p in folder.iterdir()}, "incomplete or unexpected evidence")
    hashes = {}
    for name in sorted(expected):
        path = folder / name
        require(path in links and path.is_file() and not path.is_symlink(), f"missing local link {name}")
        data = path.read_bytes()
        require(data, f"empty attachment {name}")
        if path.suffix == ".json":
            json.loads(data)
        if name != "SHA256SUMS.txt":
            hashes[name] = sha256(data).hexdigest()
    require(all(hashes[n] == h for n, h in attachments.items()), "incorrect manifest digest")
    inventory = "".join(f"{h}  {n}\n" for n, h in hashes.items())
    require((folder / "SHA256SUMS.txt").read_text() == inventory, "incorrect checksums")
    print(f"OK {topic}/{version}, {len(expected)} local attachments in {site}")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("site", type=Path)
    cli.add_argument("topic")
    cli.add_argument("version")
    args = cli.parse_args()
    verify(args.site, args.topic, args.version)
