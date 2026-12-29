# SPDX-License-Identifier: GPL-3.0-or-later
"""Build a test translation unit using ReadyMedia 1.3.3's exact Linux send_file."""
import hashlib
from pathlib import Path
import sys
src = Path(sys.argv[1]).read_bytes()
if hashlib.sha256(src).hexdigest() != '18475d6bcd5e60193722a0751395f4d4817658e6e8a2a453c0e4d36812c6bcb7':
    raise ValueError("unexpected upnphttp.c")
src=src.decode()
a=src.index('static void\nsend_file(')
b=src.index('static void\nstart_dlna_header',a)
fn=src[a:b]
assert src.count('send_file(')==3
assert src.count('send_file(h, fd, 0, size-1);')==1
assert src.count('send_file(h, sendfh, offset, last);')==1
new=fn.replace('off_t end_offset)','off_t end_offset, int eligible)')
anchor='\t\t\tret = sys_sendfile'
assert new.count(anchor)==1
new=new.replace(anchor,'''\t\t\tif (eligible) {
\t\t\t\tif (offset < 1048576 && send_size > 1048576 - offset)
\t\t\t\t\tsend_size = 1048576 - offset;
\t\t\t\telse if (offset >= 1048576) {
\t\t\t\t\t(void)posix_fadvise(sendfd, 0, 0, POSIX_FADV_SEQUENTIAL);
\t\t\t\t\teligible = 0;
\t\t\t\t}
\t\t\t}
'''+anchor)
src2=(src[:a]+new+src[b:]).replace('send_file(h, fd, 0, size-1);','send_file(h, fd, 0, size-1, 0);')
src2=src2.replace('send_file(h, sendfh, offset, last);','''send_file(h, sendfh, offset, last,
\t\t\t          h->req_command == EGet && !partial && !offset &&
\t\t\t          !(h->reqflags & FLAG_XFERBACKGROUND) &&
\t\t\t          total >= 2097152 && !strncmp(last_file.mime, "video/", 6));''')
Path('upnphttp.exp.c').write_text(src2)
Path('loops.h').write_text(fn.replace("send_file(","send_ref(")+new)
