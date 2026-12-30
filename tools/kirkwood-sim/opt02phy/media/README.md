# OPT-02-PHY · ReadyMedia 1.3.3, isolated ARM transfer path

The `media` fixture binds IPv4 loopback on 8099 and accepts only `GET /big HTTP/1.1` or `HTTP/1.0`. Place a synthetic regular file at `/tmp/data/big` in the laboratory guest. Start `./media` without arguments, for example from /mnt. It emits `MEDIA READY` once. The server remains in the foreground until stopped with SIGTERM. Give it a drained stdout or redirect stdout to RAM. Use only in an isolated guest or in the private QEMU user test. The diagnostic fixture is for trusted loopback clients only.

Each connection has a dedicated worker with SIGPIPE ignored, as in the fork build. It accepts a GET with an optional single byte range (closed, open ended or suffix). The file length comes from fstat. Bad intervals and multiple ranges return 416. Response headers use MSG_MORE. Workers close connections after one response and receive SIGTERM on parent death. Data sockets use kernel defaults. The compact parser, header construction, child management and numeric observations belong to the fixture. The input file cannot be chosen by the client.

The Linux `sys_sendfile` implementation is imported from the original sendfile.h. The complete body of `send_file` is extracted byte-for-byte from upnphttp.c and its wrappers retain the original return value and errno. The server sends neither metadata nor paths to stdout. Log records are keyed by connection number, which counts accepted sockets including any readiness probes. Units are bytes. `SF` records carry initial offset, request, return, errno (zero on success) and updated offset, limited to the first eight attempts. `FALL` covers the first four fallback write attempts. `DONE` reports total bytes accepted by the socket, total sendfile attempts, number of fallback writes, last observed output errno and completeness of the producer. Input failure before a fallback write has no dedicated trace. Counts can differ from delivered client bytes on disconnect. Keep the receiver's byte oracle independent.

## Reproduce privately

In a fresh folder copy media.c, build.sh and test.py. CC is the absolute ARM Bootlin compiler path. UPNP points to the pinned ReadyMedia sources, prepared with the Revival patches. QEMU points to qemu-arm. On the C host these are set by sourcing out/r4-smb-copies/env.sh and passing the absolute path to out/priority-packages/final-source.

~~~sh
UPNP=/absolute/path/to/final-source sh build.sh
python3 -B test.py
~~~

The test generates a synthetic 264 MiB file and uses QEMU user prefix translation inside a temporary folder. Use a host without a real /tmp/data/big file. It checks every delivered byte, a closed interval beginning at offset 123, a suffix, an open interval, two 416 replies, cancellation after receiving 4096 bytes, and the next one-byte GET. Exact bytes queued at cancellation and error numbers vary. ARM user mode runs host TCP and sendfile. Neither the number of splice passes on Kirkwood nor physical throughput follows from that run. The media scanner, authorization, catalog, DLNA headers, endpoint discovery and process admission are outside the fixture. No permanent service changes.
