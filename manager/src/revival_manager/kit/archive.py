"""Private staging for digest-pinned Git archives and kit bundles."""

import hashlib
import re
import shutil
import tarfile
from pathlib import Path


def digest(path: Path) -> str:
    if path.is_symlink() or not path.is_file():
        raise ValueError("KIT_REGULAR_FILE_REQUIRED")
    value = hashlib.sha256()
    with path.open("rb") as stream:
        while block := stream.read(1024 * 1024):
            value.update(block)
    return value.hexdigest()


def unpack(
    path: Path,
    expected: str,
    folder: Path,
    limit: int,
    commit: str | None = None,
    *,
    allow_links=False,
):
    """Use a private copy to bind verification to the exact bytes extracted."""
    if not path.is_file() or path.is_symlink() or path.stat().st_size > limit:
        raise ValueError("KIT_INVALID_ARCHIVE")
    folder.mkdir(mode=0o700)
    copy = folder.with_suffix(".tar")
    shutil.copyfile(path, copy)
    if digest(copy) != expected:
        raise ValueError("KIT_DIGEST_MISMATCH")
    seen, links = set(), []
    with tarfile.open(copy, "r|*") as archive:
        if commit is not None and (
            not re.fullmatch("[0-9a-f]{40}", commit)
            or archive.pax_headers.get("comment") != commit
        ):
            raise ValueError("KIT_SOURCE_COMMIT_MISMATCH")
        for entry in archive:
            name = Path(entry.name)
            limit -= entry.size
            if (
                name.anchor
                or ":" in entry.name
                or ".." in name.parts
                or "\\" in entry.name
                or name in seen
                or len(seen) >= 100000
                or limit < 0
                or entry.size < 0
                or entry.issparse()
            ):
                raise ValueError("KIT_UNSAFE_ARCHIVE")
            seen.add(name)
            destination = folder / name
            if entry.isdir():
                destination.mkdir(mode=0o700, parents=True, exist_ok=True)
            elif entry.isfile():
                destination.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                with archive.extractfile(entry) as src, destination.open("xb") as dst:
                    shutil.copyfileobj(src, dst, 1 << 20)
                destination.chmod(0o700 if entry.mode & 0o111 else 0o600)
            elif (commit or allow_links) and entry.issym():
                # Git's Buildroot tree uses a relative link to a shared hash file.
                links.append((destination, entry.linkname))
            else:
                raise ValueError("KIT_UNSAFE_ARCHIVE")
    for destination, target in links:
        resolved = (destination.parent / target).resolve()
        if (
            Path(target).is_absolute()
            or not resolved.is_relative_to(folder.resolve())
            or not resolved.is_file()
        ):
            raise ValueError("KIT_UNSAFE_ARCHIVE")
        destination.symlink_to(target)
    copy.unlink()
