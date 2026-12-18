#!/usr/bin/env python3
"""Exercise the packaged ARM ReadyMedia engine on loopback with synthetic content."""

import argparse
import concurrent.futures
import http.client
import json
import os
from pathlib import Path
import re
import shutil
import signal
import socket
import sqlite3
import struct
import subprocess
import tempfile
import time
import xml.etree.ElementTree as ET


def wait_until(check, timeout=18):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            if check():
                return
        except (OSError, sqlite3.Error):
            pass
        time.sleep(0.1)
    raise RuntimeError("ReadyMedia operation timed out")


def ffmpeg(*args):
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", *map(str, args)],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                   timeout=45)


def prepare(directory):
    picture = ["-f", "lavfi", "-i", "testsrc2=s=96x64:r=10"]
    ffmpeg(*picture, "-f", "lavfi", "-i", "sine=frequency=600",
           "-f", "lavfi", "-i", "sine=frequency=900",
           "-t", "1", "-map", "0:v", "-map", "1:a", "-map", "2:a",
           "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", "-movflags", "faststart", directory / "avc.mp4")
    ffmpeg(*picture, "-frames:v", "1", "-c:v", "mjpeg", "-threads", "1", directory / "photo.jpg")
    ffmpeg(*picture, "-t", "1", "-c:v", "libx265",
           "-x265-params", "pools=none:frame-threads=1", "-an", directory / "hevc.mkv")
    caption = directory / "avc.srt"
    caption.write_text("1\n00:00:00,000 --> 00:00:00,750\nTest captions\n", encoding="utf-8")
    ffmpeg(*picture, "-i", caption, "-t", "1", "-map", "0:v", "-map", "1:s",
           "-c:v", "libaom-av1", "-cpu-used", "8", "-threads", "1",
           "-c:s", "srt", directory / "av1.mkv")
    ffmpeg("-f", "lavfi", "-i", "sine=frequency=600", "-t", "1",
           "-c:a", "flac", directory / "sound.flac")
    ffmpeg("-i", directory / "avc.mp4", "-map", "0:v", "-c", "copy", directory / "transport.ts")
    large = directory / "large.mp4"
    shutil.copyfile(directory / "avc.mp4", large)
    offset = 2 ** 32 + 4096
    marker = b"Replay range offset above four GiB"
    with large.open("r+b") as output:
        output.seek(0, 2)
        free_box_size = offset + len(marker) - output.tell()
        output.write(struct.pack(">I4sQ", 1, b"free", free_box_size))
        output.seek(offset)
        output.write(marker)
    return offset, marker


def request_http(port, path, method="GET", body=None, headers=None):
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        connection.request(method, path, body=body, headers=headers or {})
        response = connection.getresponse()
        return response.status, dict(response.getheaders()), response.read()
    finally:
        connection.close()


def records(database):
    with sqlite3.connect("file:" + str(database) + "?mode=ro", uri=True) as db:
        return {Path(path).name: (idx, mime) for idx, path, mime in
                db.execute("SELECT id, path, mime FROM details WHERE path IS NOT NULL AND mime IS NOT NULL")}


def discover(port):
    request = (
        "M-SEARCH * HTTP/1.1\r\nHOST: 239.255.255.250:1900\r\n"
        "MAN: \"ssdp:discover\"\r\nMX: 1\r\nST: upnp:rootdevice\r\n\r\n"
    ).encode()
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        probe.bind(("127.0.0.1", 0))
        probe.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton("127.0.0.1"))
        probe.settimeout(4)
        probe.sendto(request, ("239.255.255.250", 1900))
        reply, peer = probe.recvfrom(4096)
    assert peer[0] == "127.0.0.1" and f"127.0.0.1:{port}/rootDesc.xml".encode() in reply


def browse(port, names):
    browse_request = (
        b'<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"><s:Body>'
        b'<u:Browse xmlns:u="urn:schemas-upnp-org:service:ContentDirectory:1">'
        b'<ObjectID>0</ObjectID><BrowseFlag>BrowseDirectChildren</BrowseFlag>'
        b'<Filter>*</Filter><StartingIndex>0</StartingIndex><RequestedCount>30</RequestedCount>'
        b'<SortCriteria></SortCriteria></u:Browse></s:Body></s:Envelope>'
    )
    status, _, reply = request_http(port, "/ctl/ContentDir", "POST", browse_request, {
        "Content-Type": "text/xml; charset=utf-8",
        "SOAPAction": '"urn:schemas-upnp-org:service:ContentDirectory:1#Browse"',
    })
    assert status == 200 and reply
    content = ET.fromstring(reply).find(".//Result").text
    assert content and all(name in content for name in names)
    assert all(derivative not in content for derivative in ("/Resized/", "/Thumbnails/", "/AlbumArt/"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("qemu", type=Path)
    parser.add_argument("sysroot", type=Path)
    parser.add_argument("payload", type=Path)
    parser.add_argument("--trace", type=Path)
    parser.add_argument("--sqlite-probe-cc", type=Path,
                        help="cross-compiler for an ARM test probe at sqlite3_open")
    parser.add_argument("--scanner-background", action="store_true",
                        help="exercise the schema 2 launcher setting on a rebuilt engine")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="revival-media-engine-") as workdir:
        work = Path(workdir)
        library, cache = work / "media", work / "db"
        library.mkdir()
        cache.mkdir()
        marker_offset, marker_data = prepare(library)
        outsider = work / "outside.mp4"
        shutil.copyfile(library / "avc.mp4", outsider)
        (library / "link.mp4").symlink_to(outsider)
        (library / "Incomplete").mkdir()
        shutil.copyfile(library / "avc.mp4", library / "Incomplete" / "incomplete.mp4")
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as allocate:
            allocate.bind(("127.0.0.1", 0))
            port = allocate.getsockname()[1]
        config, pid = work / "minidlna.conf", work / "minidlna.pid"
        state = work / "minidlna.pid.scan"
        catalog = cache / "files.db"
        config.write_text(
            f"port={port}\nnetwork_interface=lo\nfriendly_name=Revival Media Test\nmedia_dir={library}\n"
            f"db_dir={cache}\ninotify=no\nroot_container=B\nstrict_dlna=no\nwide_links=no\n"
        )
        command = [
            str(args.qemu.resolve()), "-cpu", "arm926", "-L", str(args.sysroot.resolve()),
            "-E", f"LD_LIBRARY_PATH={args.payload.resolve() / 'lib'}",
            str(args.payload.resolve() / "bin/minidlnad"), "-S", "-f", str(config), "-P", str(pid),
        ]
        if args.sqlite_probe_cc:
            probe = work / "test-sqlite-priority.so"
            source = Path(__file__).with_name("test-sqlite-priority.c")
            subprocess.run([args.sqlite_probe_cc, "-marm", "-march=armv5te", "-shared", "-fPIC",
                            "-Wall", "-Wextra", "-Werror", source, "-ldl", "-o", probe],
                           check=True, timeout=30)
            command[1:1] = ["-E", f"LD_PRELOAD={probe}"]
        if args.trace:
            command.insert(1, "-strace")
        command[1:1] = (["-E", "REVIVAL_SCANNER=background"] if args.scanner_background
                        else ["-U", "REVIVAL_SCANNER"])

        def scan(server, revision, expected):
            server.send_signal(signal.SIGUSR2)
            ready = f"{revision} idle {expected}"
            try:
                wait_until(lambda: state.read_text().strip() == ready)
            except RuntimeError as error:
                raise RuntimeError(f"Expected {ready}, found {state.read_text().strip()}") from error

        trace = args.trace if args.trace else work / "trace.log"
        with trace.open("wb") as log:
            server = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT)
            try:
                wait_until(lambda: request_http(port, "/rootDesc.xml")[0] == 200)
                serving_nice = os.getpriority(os.PRIO_PROCESS, server.pid)
                assert state.read_text().strip() == "0 idle 0 0 0" and not records(catalog)
                discover(port)
                scan(server, 1, "1 5 1")
                entries = records(catalog)
                assert set(entries) == {"avc.mp4", "hevc.mkv", "av1.mkv", "sound.flac", "transport.ts", "large.mp4", "photo.jpg"}, entries
                browse(port, ["avc", "hevc", "av1", "sound", "transport", "photo"])
                status, _, captions = request_http(port, "/Captions/" + str(entries["avc.mp4"][0]) + ".srt")
                assert status == 200 and captions == (library / "avc.srt").read_bytes()
                for name, (identifier, mime) in entries.items():
                    expected_type = {".flac": "audio/", ".jpg": "image/"}.get(Path(name).suffix, "video/")
                    assert mime.startswith(expected_type)
                    file = library / name
                    start = marker_offset if name == "large.mp4" else 0
                    end = start + len(marker_data) - 1
                    status, headers, body = request_http(port, f"/MediaItems/{identifier}", headers={"Range": f"bytes={start}-{end}"})
                    with file.open("rb") as original:
                        original.seek(start)
                        wanted = original.read(len(marker_data))
                    assert status == 206 and body == wanted, (name, status, headers)
                    assert headers["Content-Range"] == f"bytes {start}-{end}/{file.stat().st_size}", headers
                small = (library / "avc.mp4").read_bytes()
                media_path = f"/MediaItems/{entries['avc.mp4'][0]}"
                vlc_headers = {"User-Agent": "VLC/3.0.24 LibVLC/3.0.24", "Accept-Language": "en_US"}
                for spec, first, last in (
                    ("0-", 0, len(small)-1), ("0-0", 0, 0), ("-17", len(small)-17, len(small)-1),
                    ("2-184467440737095516160", 2, len(small)-1), ("-184467440737095516160", 0, len(small)-1),
                ):
                    status, headers, body = request_http(
                        port, media_path, headers={**vlc_headers, "Range": "bytes=" + spec},
                    )
                    assert status == 206 and body == small[first:last+1], (spec, status, headers)
                    assert headers["Content-Range"] == f"bytes {first}-{last}/{len(small)}", headers
                for spec in (f"{len(small)}-", "-0", "7-2", "184467440737095516160-"):
                    status, headers, body = request_http(port, media_path, headers={"Range": "bytes=" + spec})
                    assert status == 416 and not body
                    assert headers["Content-Range"] == f"bytes */{len(small)}"
                assert request_http(port, media_path, headers={"Range": "bytes=0;7"})[0] == 400
                status, headers, body = request_http(port, media_path, headers={"Range": "bytes=0-0,2-3"})
                assert status == 200 and body == small and "Content-Range" not in headers
                status, headers, body = request_http(port, media_path, "HEAD", headers={"Range": "bytes=-1"})
                assert status == 200 and not body and headers["Content-Length"] == str(len(small))
                with concurrent.futures.ThreadPoolExecutor(2) as transfers:
                    def stream(name):
                        return request_http(port, f"/MediaItems/{entries[name][0]}")[2] == (library / name).read_bytes()
                    assert all(transfers.map(stream, ["avc.mp4", "hevc.mkv"]))
                late_caption = library / "hevc.srt"
                late_caption.write_bytes((library / "avc.srt").read_bytes())
                caption_url = f"/Captions/{entries['hevc.mkv'][0]}.srt"
                scan(server, 2, "1 5 1")
                assert records(catalog) == entries
                status, _, text = request_http(port, caption_url)
                assert status == 200 and text == late_caption.read_bytes()
                fallback = library / "hevc.smi"
                fallback.write_text("<SAMI><BODY>Subtitle fallback</BODY></SAMI>")
                late_caption.unlink()
                scan(server, 3, "1 5 1")
                status, _, text = request_http(port, caption_url)
                assert status == 200 and text == fallback.read_bytes()
                fallback.unlink()
                late_caption.symlink_to(library / "avc.srt")
                (library / "hevc.other.srt").write_text("A different stem")
                scan(server, 4, "1 5 1")
                assert records(catalog) == entries
                assert request_http(port, caption_url)[0] == 404
                (library / "hevc.mkv").rename(library / "renamed.mkv")
                (library / "av1.mkv").unlink()
                scan(server, 5, "1 4 1")
                indexed = records(catalog)
                assert "renamed.mkv" in indexed and "hevc.mkv" not in indexed and "av1.mkv" not in indexed
                assert os.getpriority(os.PRIO_PROCESS, server.pid) == serving_nice
            finally:
                server.terminate()
                server.wait(timeout=12)
        assert not pid.exists(), "an orderly stop must remove the daemon PID file"
        trace_data = trace.read_text(errors="replace")
        scanner_open_nice = None
        if args.sqlite_probe_cc:
            samples = re.findall(r"test sqlite3_open pid=(\d+) parent=(\d+) nice=(-?\d+)", trace_data)
            daemon = [int(value) for pid, _, value in samples if int(pid) == server.pid]
            assert daemon and set(daemon) == {serving_nice}, samples
            children = [(pid, int(value)) for pid, parent, value in samples if int(parent) == server.pid]
            scanner_open_nice = max(15, serving_nice) if args.scanner_background else serving_nice
            assert len({pid for pid, _ in children}) == 5, samples
            assert all(value == scanner_open_nice for _, value in children), samples
        if args.scanner_background:
            assert trace_data.count(f"background scanner nice={max(15, serving_nice)}") == 5
        else:
            assert "background scanner" not in trace_data
        if args.trace:
            assert "sendfile64(" in trace_data or "sendfile(" in trace_data
        print(json.dumps({"scan": [1, 2, 3, 4, 5], "formats": sorted(entries), "http_ranges": len(entries),
                          "large_seek": marker_offset, "concurrent_streams": 2, "ssdp": True,
                          "range_forms": "closed, open, suffix, clipped, 416, invalid, multiple, HEAD",
                          "sendfile_trace": bool(args.trace), "outside_link_excluded": True,
                          "scanner_background": args.scanner_background, "serving_nice": serving_nice,
                          "scanner_sqlite_open_nice": scanner_open_nice,
                          "late_subtitles_added_replaced_removed": True}))


if __name__ == "__main__":
    main()
