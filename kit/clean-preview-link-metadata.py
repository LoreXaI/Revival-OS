#!/usr/bin/env python3
"""Clear unreferenced private build paths from the staged preview ELF files."""

import argparse
import os
from pathlib import Path
import runpy
import stat
import struct
import subprocess
import tempfile


ROOT = Path(__file__).resolve().parents[1]
regular = runpy.run_path(str(ROOT / "buildroot/full-system/usb-release-update.py"))["regular"]
FILES = (
    "usr/bin/rtorrent",
    "usr/lib/libtorrent.so.21.0.0",
    "usr/lib/libavahi-core.so.7.1.0",
    "usr/sbin/avahi-daemon",
    "usr/lib/revival/samba-cesa/libgnutls.so.30",
)
STRING_TAGS = {1, 14, 15, 29, 0x6FFFFEFA, 0x6FFFFEFB, 0x6FFFFEFC, 0x7FFFFFFD, 0x7FFFFFFF}


def version_names(section, definitions):
    offset = 0
    while True:
        if definitions:
            _, _, _, count, _, auxiliary, following = struct.unpack_from("<4H3I", section, offset)
        else:
            _, count, filename, auxiliary, following = struct.unpack_from("<2H3I", section, offset)
            yield filename
        if not count or auxiliary == 0:
            raise ValueError("unexpected ELF version entry")
        cursor = offset + auxiliary
        for index in range(count):
            if definitions:
                name, advance = struct.unpack_from("<2I", section, cursor)
            else:
                _, _, _, name, advance = struct.unpack_from("<I2H2I", section, cursor)
            yield name
            if bool(advance) != (index + 1 < count):
                raise ValueError("unexpected ELF version auxiliary chain")
            cursor += advance
        if not following:
            break
        offset += following


def sanitize(elf, prefixes):
    if elf[:7] != b"\x7fELF\x01\x01\x01" or struct.unpack_from("<H", elf, 18)[0] != 40:
        raise ValueError("expected a little-endian ARM ELF32")
    program_offset, section_offset = struct.unpack_from("<2I", elf, 28)
    program_size, program_count, section_size, section_count, name_table = struct.unpack_from("<5H", elf, 42)
    if (program_size, section_size) != (32, 40) or not 0 < name_table < section_count:
        raise ValueError("unexpected ELF table layout")
    programs = [struct.unpack_from("<8I", elf, program_offset + i * program_size) for i in range(program_count)]
    sections = [struct.unpack_from("<10I", elf, section_offset + i * section_size) for i in range(section_count)]

    def data(section):
        start, length = section[4:6]
        if start + length > len(elf):
            raise ValueError("ELF section extends beyond the file")
        return elf[start:start + length]

    names = data(sections[name_table])
    indexes = [i for i, section in enumerate(sections) if names[section[0]:].split(b"\0", 1)[0] == b".dynstr"]
    if len(indexes) != 1:
        raise ValueError("expected exactly one .dynstr section")
    string_index = indexes[0]
    string_table = sections[string_index]
    if string_table[1] != 3:
        raise ValueError("unexpected .dynstr section type")
    strings = data(string_table)
    if not strings or strings[0] != 0 or strings[-1] != 0:
        raise ValueError("invalid ELF string table")
    dynamic = [section for section in sections if section[1] == 6 and section[6] == string_index]
    dynamic_programs = [(program[1], program[4]) for program in programs if program[0] == 2]
    if len(dynamic) != 1 or dynamic_programs != [dynamic[0][4:6]]:
        raise ValueError("ELF loader and section tables disagree about the dynamic section")
    tags = list(struct.iter_unpack("<2I", data(dynamic[0])))
    if ([value for tag, value in tags if tag == 5] != [string_table[3]]
            or [value for tag, value in tags if tag == 10] != [len(strings)]):
        raise ValueError("ELF loader and section tables disagree about .dynstr")
    start = string_table[4]
    mapped = any(program[0] == 1 and program[1] <= start and start + len(strings) <= program[1] + program[4]
                 and program[2] + start - program[1] == string_table[3] for program in programs)
    if not mapped:
        raise ValueError(".dynstr is outside its expected load segment")

    references = {value for tag, value in tags if tag in STRING_TAGS}
    for section in sections:
        if section[6] != string_index or section == dynamic[0]:
            continue
        content = data(section)
        if section[1] == 11 and section[9] == 16:
            references.update(name for name, *_ in struct.iter_unpack("<3I2BH", content))
        elif section[1] in (0x6FFFFFFD, 0x6FFFFFFE):
            references.update(version_names(content, section[1] == 0x6FFFFFFD))
        else:
            raise ValueError("unrecognized ELF section references .dynstr")
    if any(offset >= len(strings) for offset in references):
        raise ValueError("ELF string offset outside .dynstr")

    result = bytearray(elf)
    count = 0
    offset = 0
    for entry in strings.split(b"\0"):
        end = offset + len(entry)
        if any(prefix in entry for prefix in prefixes):
            if any(offset <= reference < end for reference in references):
                raise ValueError("a private path is referenced by ELF metadata")
            # The entire unused string is removed. All offsets and terminators remain in place.
            result[start + offset:start + end] = bytes(len(entry))
            count += 1
        offset = end + 1
    if any(prefix in result[start:start + len(strings)] for prefix in prefixes):
        raise ValueError("private path remains in .dynstr")
    return bytes(result), count


def metadata(contents):
    with tempfile.TemporaryFile() as binary:
        binary.write(contents)
        binary.flush()
        fd = binary.fileno()
        return subprocess.check_output(
            ["readelf", "--wide", "--dynamic", "--dyn-syms", "--version-info", f"/proc/self/fd/{fd}"],
            pass_fds=(fd,), env=dict(os.environ, LC_ALL="C"),
        )


def clean(staging, prefixes):
    pending = []
    for name in FILES:
        path = staging / name
        try:
            path.lstat()
        except FileNotFoundError:
            continue
        if path.resolve(strict=True) != path:
            raise ValueError(f"expected a staging file without symlinks: {name}")
        with regular(path) as source:
            original = source.read()
            info = os.fstat(source.fileno())
        candidate, count = sanitize(original, prefixes)
        if count:
            if metadata(original) != metadata(candidate):
                raise ValueError(f"runtime metadata changed: {name}")
            pending.append((path, candidate, info, count))

    for path, candidate, info, count in pending:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as output:
            temporary = Path(output.name)
            try:
                output.write(candidate)
                output.flush()
                os.fchown(output.fileno(), info.st_uid, info.st_gid)
                os.fchmod(output.fileno(), stat.S_IMODE(info.st_mode))
                os.replace(temporary, path)
            finally:
                temporary.unlink(missing_ok=True)
        print(f"Cleared {count} unreferenced link strings from {path.relative_to(staging)}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("staging", type=Path, help="private working copy of the root filesystem")
    parser.add_argument("--prefix", action="append", required=True, help="local build directory prefix")
    args = parser.parse_args()
    staging = args.staging.resolve()
    if not staging.is_dir() or staging == Path("/"):
        parser.error("expected a staged copy of the preview root filesystem")
    if any(not prefix.startswith("/") or len(prefix) < 3 or "\0" in prefix for prefix in args.prefix):
        parser.error("each prefix must be an absolute directory prefix")
    try:
        clean(staging, [os.fsencode(prefix) for prefix in args.prefix])
    except (OSError, ValueError, struct.error, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Unable to clean preview link metadata: {error}\n")


if __name__ == "__main__":
    main()
