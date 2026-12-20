"""One real, offline rTorrent v1 recheck in the disposable ARM926 guest."""
import base64
import gzip
import hashlib
from pathlib import Path
import re
import runpy

from . import FIX

REFERENCE = runpy.run_path(str(Path(__file__).resolve().parents[4] /
                              "buildroot/full-system/test-rtorrent-hash.py"))
BLOCK = 65536
LENGTH = 384 * BLOCK + 16
TAIL = b'QK01-RECHECK-v1\n'
WORK = "/run/qkrt"


def fixture():
    # Build exactly the same bytes via independent commands in the guest.
    data = bytes(LENGTH-16) + TAIL
    pieces = REFERENCE["piece_digests"](data, BLOCK)
    info = {b"length": LENGTH, b"name": b"payload", b"piece length": BLOCK,
            b"pieces": b"".join(pieces), b"private": 1}
    torrent = REFERENCE["BENCODE"]({b"info": info, b"announce": b"http://127.0.0.1:1/announce"})
    return hashlib.sha256(data).hexdigest(), pieces, torrent


def prepare(ctx):
    digest, pieces, torrent = fixture()
    encoded = base64.b64encode(gzip.compress(torrent, mtime=0)).decode()
    expected = hashlib.sha256(torrent).hexdigest()
    result = ctx.sh(f"mkdir {WORK} && (cd {WORK} && dd if=/dev/zero of=payload bs=65536 count=384 && "
                    r"printf 'QK01-RECHECK-v1\n' >>payload && "
                    f"sha256sum payload | grep '^{digest}' && "
                    f"echo {encoded} | base64 -d | gunzip >fixture.torrent && "
                    f"sha256sum fixture.torrent | grep '^{expected}') && sha256sum /usr/bin/rtorrent")
    binary = re.search(r"(?m)^([a-f0-9]{64})  /usr/bin/rtorrent$", result)[1]
    FIX["put_text"](ctx.guest, WORK + "/fixture.rc", REFERENCE["CONFIG"])
    ctx.sh(f"chown -R revival:revival {WORK} && chmod 700 {WORK}")
    ctx.rt_info = dict(sha256=digest, torrent_sha256=expected, rtorrent_sha256=binary,
                       piece_B=BLOCK, file_B=LENGTH)
    ctx.rt_pieces = pieces


COUNT = r"""awk '/->file_list: Done chunk: index:/ {n++} END {print n+0}' hash.log"""


def start(ctx):
    ctx.sh(f"(cd {WORK} && rm -f hash.log && mkdir session && chown revival:revival session) && "
           "rtuid=$(id -u revival) && ! pidof rtorrent")
    raw = ctx.sh(f"(cd {WORK} && exec start-stop-daemon -S -c revival:revival -x /usr/bin/rtorrent "
                 f"-- -n -b 127.0.0.1 -O import=fixture.rc) </dev/null >{WORK}/out 2>&1 & rt=$!; "
                 f"(cd {WORK} && while ! grep -q -e '->file_list: Done chunk:' hash.log 2>/dev/null; do "
                 "kill -0 $rt || exit 1; sleep .002; done; "
                 'test /proc/$rt/exe -ef /usr/bin/rtorrent && '
                 """awk -v uid=$rtuid '$1=="Uid:" && $3==uid && uid>0 {yes=1} END{exit !yes}' """
                 f"/proc/$rt/status && echo QKRT_BEGIN $({COUNT}))", timeout=15)
    ctx.rt_start = int(re.search(r"(?m)^QKRT_BEGIN (\d+)$", raw)[1])
    return ctx.rt_start


def stop(ctx):
    raw = ctx.sh(f"(cd {WORK} && echo QKRT_STOP $({COUNT}) && "
                 "while ! grep -q -e '->download_list: Hash done.' hash.log; do "
                 "kill -0 $rt || exit 1; sleep .02; done) && kill -INT $rt && wait $rt && "
                 f"! pidof rtorrent && (cd {WORK} && test ! -e session/rtorrent.lock && "
                 f"sha256sum payload | grep '^{ctx.rt_info['sha256']}' && "
                 """awk '/->hash_queue: Passing index:/ {print "H",$(NF-3),$NF} """
                 """/->file_list: Done chunk:/ {print "A",$NF}' hash.log && """
                 "mv session session-$rt)", timeout=30)
    return verify(ctx.rt_info, ctx.rt_pieces, ctx.rt_start, raw)


def verify(info, pieces, before, raw):
    stops = re.findall(r"(?m)^QKRT_STOP (\d+)$", raw)
    if len(stops) != 1:
        raise ValueError("missing or duplicate stop sample")
    at_stop = int(stops[0])
    hashes = [(int(i), bytes.fromhex(h)) for i,h in
              re.findall(r"(?m)^H index:(\d+) ([0-9a-fA-F]{40})\.$", raw)]
    accepted = sorted(int(i) for i in re.findall(r"(?m)^A index:(\d+)\.$", raw))
    reports = re.findall(r"(?m)^[AH] ", raw)
    if (len(reports) != 2 * len(pieces) or sorted(hashes) != list(enumerate(pieces))
            or accepted != list(range(len(pieces)))):
        raise ValueError(f"piece verification failed: {len(hashes)} hashes, {len(accepted)} accepted")
    if not 0 < before < at_stop <= len(pieces):
        raise ValueError("invalid recheck interval")
    return dict(info, accepted_start=before, accepted_stop=at_stop, accepted_total=len(accepted),
                hash_count=len(hashes), progress=at_stop-before)
