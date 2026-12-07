#!/usr/bin/env python3
"""Exercise the ReadyMedia log pipe past two rotations and a write failure."""

from pathlib import Path
import subprocess
import tempfile


HERE = Path(__file__).resolve().parent
LIMIT = 128 * 1024


with tempfile.TemporaryDirectory(prefix="revival-media-log-") as directory:
    work = Path(directory)
    log = work / "start.log"
    previous = work / "start.log.1"
    fixture = work / "fixture.c"
    fixture.write_text(f"""
#define LOG "{log}"
#define main media_enter_main
#include "{HERE / 'enter.c'}"
#undef main
#include <sys/wait.h>

int main(void)
{{
    umask(077);
    char buffer[8192];
    ssize_t count;
    int input = dup(STDIN_FILENO);
    if (input < 0)
        return 1;
    capture_log();
    while ((count = read(input, buffer, sizeof(buffer))) > 0) {{
        for (ssize_t offset = 0; offset < count;) {{
            ssize_t n = write(STDOUT_FILENO, buffer + offset, (size_t)(count - offset));
            if (n <= 0)
                return 1;
            offset += n;
        }}
    }}
    if (count < 0 || close(STDOUT_FILENO) || close(STDERR_FILENO))
        return 1;
    int status;
    return wait(&status) <= 0 || status;
}}
""")
    binary = work / "send"
    subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror", str(fixture), "-o", str(binary)], check=True)
    retained = b"2" * LIMIT + b"recent output\n"
    subprocess.run([binary], input=b"0" * LIMIT + b"1" * LIMIT + retained, check=True, timeout=5)
    assert previous.read_bytes() + log.read_bytes() == retained
    assert previous.stat().st_mode & 0o777 == log.stat().st_mode & 0o777 == 0o600

    log.unlink()
    previous.unlink()
    previous.mkdir()
    subprocess.run([binary], input=b"x" * (LIMIT * 3), check=True, timeout=5)
    assert log.stat().st_size == LIMIT
    assert previous.is_dir()
print("PASS ReadyMedia two-generation cap, recent bytes, private modes and drain on rotation failure")
