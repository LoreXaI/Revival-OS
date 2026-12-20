# SPDX-License-Identifier: GPL-3.0-or-later
"""Construct a standalone laboratory TU from immutable, locally available inputs."""
from hashlib import sha256
from pathlib import Path
import subprocess
import sys

REV = "d6d3286878136ba77f5cbbb78daa9b6342ef4c23"
LAB = "138d4fc84636ec1a53ae347e3f36a475d4835ae0"
ROOT = Path(__file__).resolve().parent


def blob(rev, path, digest):
    data = subprocess.check_output(["git", "show", f"{rev}:{path}"], cwd=ROOT)
    if sha256(data).hexdigest() != digest:
        raise ValueError(path)
    return data.decode()


def once(text, old, new):
    if text.count(old) != 1:
        raise ValueError(old)
    return text.replace(old, new)


def generate(out):
    src = "buildroot/full-system/samba-s1/"
    for name, digest in (
        ("tx.h", "12bf82aae2165b1446a276f6dc22bdfb4d05d6eca9ae6dc846244417a4c36fd4"),
        ("format.h", "cc29e4da3c8b9281e09acf41b15720e70bfedede147559fe606b1d1f773f3d1e"),
    ):
        (out/name).write_text(blob(REV, src + name, digest))
    base = blob(REV, src+"tx.c", "8f3240bfb5c9b13c9d1b3a9596d053b2db6eb5293b36bb80f040bea9d4bc3d78")
    (out/"original.c").write_text(base)
    code = once(base, "malloc(workspace_bytes(t))", "allocate_workspace(workspace_bytes(t))")
    code = once(code, "free(w);", "release_workspace(w);")
    code = once(code, 'const char *ecb = "mv-ecb-aes", *cbc = "mv-cbc-aes";',
                'const char *ecb = DRIVER_ECB, *cbc = DRIVER_CBC;')
    # Separate the read-only, contiguous send view from private receive storage.
    code = once(code, "int fd, uint8_t *blocks, size_t bytes,",
                "int fd, uint8_t *input, uint8_t *blocks, size_t bytes,")
    code = once(code, "struct iovec data = {blocks, tx_size};",
                "struct iovec data = {input, tx_size};")
    code = once(code, "struct workspace *w, size_t n, bool cbc)",
                "struct workspace *w, uint8_t *input, size_t n, bool cbc)")
    code = once(code, "p->ecb, w->blocks, n, cbc ?", "p->ecb, input, w->blocks, n, cbc ?")
    code = once(code, "encrypt_blocks(t, p, w, bytes, false)",
                "encrypt_blocks(t, p, w, w->blocks, bytes, false)")
    code = once(code, "visit(t, &c, w->blocks + used, n, true);", """uint8_t *input = w->blocks;
        if (variant == DIRECT && !used && !(n % BLOCK) && c.i == 2 &&
            c.offset < t->v[2].iov_len && n <= t->v[2].iov_len - c.offset) {
            input = (uint8_t *)t->v[2].iov_base + c.offset;
            c.offset += n;
            if (c.offset == t->v[2].iov_len) {
                ++c.i;
                c.offset = 0;
            }
        } else {
            visit(t, &c, w->blocks + used, n, true);
        }""")
    code = once(code, "encrypt_blocks(t, p, w, block_round(used), true)",
                "encrypt_blocks(t, p, w, input, block_round(used), true)")
    (out/"tx.c").write_text(code)

    # Reuse the two budget checks and measurement snapshots from the native probe.
    probe = blob(LAB, "tools/smb-datapath/backend-close/native/probe.c",
                 "abefd06243c5ba0333703efc8618c622f6abd81f0402c609a063713ad41d3499")
    (out/"observe.h").write_text(probe[:probe.index("#define bind observed_bind")] +
                                probe[probe.index("struct snapshot {"):probe.index("\n}", probe.index("static uint64_t usec"))+3])
    test = blob(REV, "tools/smb-s1/test.c", "21c6837edf4f8887fb82c6a651e27ac04ef55223be9048114233cb2d849b2c23")
    body = test[test.index("struct fixture {"):test.index("static void intact")]
    body += test[test.index("static void oracle"):test.index("static void test_length")]
    body = once(body, "enum provider mode, ", "")
    body = once(body, "t->batch = batch;", "t->batch = BATCH;")
    body = once(body, "t->provider = mode;", "")
    body = once(body, "f->data = malloc(length - 80 + 1);",
                "void *payload = NULL;\n    CHECK(!posix_memalign(&payload, 64, length - 80 + 64));\n    f->data = payload;")
    body = body.replace("f->data + 1", "f->data + offset_B").replace("ref + batch", "ref + BATCH")
    (out/"fixture.h").write_text(test[test.index("#define CHECK"):test.index("\n", test.index("#define CHECK"))] + "\n" + body)
    (out/"headers.sha256").write_text(subprocess.check_output(
        ["git","show",REV+":tools/smb-s1/headers.sha256"], cwd=ROOT).decode())


if __name__ == "__main__":
    generate(Path(sys.argv[1]))
