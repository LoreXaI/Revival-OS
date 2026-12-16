# Storage decision and evidence

Initial source reference `3bd438603ced520cfe1af2efac16a7857638f925`. The ongoing firmware work was left intact. The kit owns GPT layout, root and state checks, and assembly. No firmware source or third-party writer ships with this backend.

## Host contract

Use the native [lsblk tree](https://man7.org/linux/man-pages/man8/lsblk.8.html) on Linux and [Get-Disk](https://learn.microsoft.com/en-us/powershell/module/storage/get-disk) with Get-Partition on Windows. The latter can omit dynamic disks. Inventory is advisory. Every physical row remains blocked for ordinary use. Missing metadata, existing partitions, nested mounts, a different serial at the same path or an incompatible capacity invalidate selection. Keep the output private because it may contain serial numbers and mount paths.

`capture` preserves an existing regular image as a new file. `verify` checks an independent digest. `simulate` takes the kit directory, a new file and a separately approved USB SHA-256. It checks the assembly record and full image, streams the copy, flushes it, reopens it and verifies every byte before publishing by hard link. Use a private local directory on a filesystem supporting hard links, such as ext4 or NTFS. A pre-existing path always wins. On I/O failure inspect any surviving destination independently. There is no automatic retry. A matching digest proves byte equality only. Unknown images can be preserved without qualifying them for installation. No formatting, resizing, partial restore or p1 update is implemented here.

## Linux lab boundary

The separate source-only module `python -m revival_manager.storage.linux_lab --help` describes the experimental entry point. The desktop and ordinary CLI do not call it. Use only after specific maintainer authorization with disposable, dedicated media, a verified kit assembly and an independent approved digest. The operator must already have access to that specific disk. It refuses root, non-interactive use and unsupported hosts. It does not change permissions or install a privileged service.

Target selection requires a unique USB serial, explicit model and path, matching capacity and 512-byte logical sectors, no mounts, partitions or holders. The lab helper pins an [exclusive block descriptor](https://man7.org/linux/man-pages/man2/open.2.html), checks sysfs topology and [kernel disk sequence](https://github.com/torvalds/linux/blob/master/include/uapi/linux/fs.h), and requires direct I/O. It stages the approved image privately. It refuses any nonzero byte on the medium and verifies a fresh complete backup before requesting typed consent bound to serial and disk sequence. It checks the original again before writing, flushes, rereads directly and checks identity again. Reserve space for two complete images in the backup directory. If access or a kernel feature is unavailable, stop.

A failed write, disconnect, interrupted run or missing final readback leaves the outcome uncertain. Preserve the backup and record, isolate the medium and perform independent read-only assessment before any further operation. No automatic eject or recovery. A process killed abruptly cannot record its own failure. This helper has no protection against a hostile peer with equivalent raw disk permissions. Run only on an isolated lab host. This is a whole-media experiment and cannot be used for in-service media, persistent state, NAS storage or data disks.

## Windows lab boundary

The separate interactive entry point is `python -m revival_manager.storage.windows_lab --help` on x86-64 Windows. It takes the standard preparation's `output/usb` directory, a new local backup filename, the exact approved serial and an independently checked image SHA-256. It checks the sibling `report.json`, the kit's `assembly.json` and the complete staged image. Use only a trusted build, private directories on a local NTFS volume and sufficient space for two complete images. The helper does not request elevation or change device policy. An authorized technician needs raw disk access in a separate console. Keep the desktop unelevated.

The helper accepts only a unique, healthy, online USB disk reporting RAW partition style, zero partitions, no mounts, exact byte capacity and 512-byte logical sectors. It rejects disk zero, system and boot disks, clustered, offline and read-only devices. It opens the corresponding device [without sharing](https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-createfilew) and uses [unbuffered, aligned transfers](https://learn.microsoft.com/en-us/windows/win32/fileio/file-buffering) and write-through. The Windows [storage descriptor](https://learn.microsoft.com/en-us/windows/win32/api/winioctl/ns-winioctl-storage_device_descriptor) must confirm removable USB, matching serial, device number and geometry. A missing stable GUID, conflicting device identifiers or unsupported media-change counter stops the procedure.

The medium must contain exclusively zero bytes. The entire backup is read back before interactive confirmation using the serial and a fresh random challenge. The original, identity, media-change count, backup and image are checked again before the first write. The same open handle is used for flushing, rereading the entire disk and comparing SHA-256. No automatic dismount, formatting, eject or retry. A missing final report or `RECOVERY_REQUIRED` calls for independent inspection. Even successful readback cannot establish persistence after removal or NAS boot. A controller that omits required identity fields is unsupported.

`tests/unit/test_windows_lab.py` simulates selection, hotplug, conflicting identity, changed contents, wrong reports, rejected consent, write and flush failures, and corrupted readback. The [isolated VHDX job](../../../.github/workflows/manager-usb.yml) exercises only the lower-level transport on a new temporary 64 MiB image. It uses [GetVirtualDiskPhysicalPath](https://learn.microsoft.com/en-us/windows/win32/api/virtdisk/nf-virtdisk-getvirtualdiskphysicalpath), the Windows inventory and a native bus check to require the exact file-backed device. The physical helper rejects this virtual bus. No virtual test authorizes physical writes or verifies USB behavior.

## External reuse audit

Sizes below are bytes of tracked files in the examined checkouts, excluding Git history. They measure source footprint, not installed package size. The probes were local to this audit.

| Candidate and pinned source | Capability and failure behavior | Cost, tests and decision |
| --- | --- | --- |
| [Raspberry Pi Imager](https://github.com/raspberrypi/rpi-imager/tree/59702384339f6096b9b84c98935384564a705fd1/src) · 23,180,453 | `cli.cpp` uses `--cli --sha256 HASH SRC DST`, verifies by default and exits on error. No independent backup command or serial-bound confirmation. C++ IPrivilegedWriter offers readChunk, writeChunk, syncDevice and eject with explicit results. Linux polkit, Windows UAC and macOS XPC paths depend on build and deployment. | Apache-2.0 on CLI, proto and tested backend files. Qt, protobuf, CMake and separate dependency licenses. Upstream CTest plus isolated trial below. Best candidate for a future signed helper. A bridge and privileged packaging still require qualification. |
| [Etcher SDK 10.3.1](https://github.com/balena-io-modules/etcher-sdk/tree/7d66d403ee238c37f7c0fdcb7b7be841ee45412d/lib) · 34,449,663 | BlockDevice reads and writes, allowing capture to be composed. multi-write.decompressThenFlash defaults verification off. Check onFail per destination. Caller supplies raw permissions on Linux, Windows and macOS. | Apache-2.0, Node, 30 direct runtime dependencies and native modules. npm test available. Additional runtime and backup policy make integration expensive. |
| [Drivelist 12.0.2](https://github.com/balena-io-modules/drivelist/tree/a616aa9875956ecf1a546cf1d2480ff281e54d2b/lib) · 765,837 | list() enumerates on Windows, Linux and macOS. No media read, backup, write, verification or elevation. Linux JSON transform infers system status from removability and virtual flags. Treat errors and missing fields as blocked. | Apache-2.0, Node 18+, four direct dependencies and native build. npm test includes lsblk fixtures. Adds a runtime without removing host protection checks. |
| [Rufus](https://github.com/pbatard/rufus/tree/639936e1b91c41d7a066c7c118d898d7a4662d6c/src) · 19,051,119 | Windows GUI, administrator manifest. format.c WriteDrive and vhd.c SaveImage support writing and image export. Errors reach UI and logs. No independently callable Manager readback contract established. | GPL-3.0-or-later on those files. Win32, Visual Studio or MinGW. Windows build and dedicated media tests pending. Reference only, no reusable cross-platform backend identified. |

### Reproduce the Imager trial

Use an empty private working directory and a clean checkout at the pinned revision. Set `src` to its absolute src directory and `manager` to this Manager directory. The Linux x86-64 trial used protobuf 3.21.12, Catch2 3.7.1 and C++20 with no devices, elevation or installed service.

```bash
protoc -I"$src/privileged_io" --cpp_out=. "$src/privileged_io/proto/imager.proto"
g++ -std=c++20 -pthread -I. -I"$src" proto/imager.pb.cc \
  "$src/privileged_io/backends/in_process_test.cpp" \
  "$manager/tests/integration/storage/imager_probe.cpp" -lprotobuf -o probe
./probe
PYTHONPATH="$manager/src" python3 -c 'from pathlib import Path; import hashlib; from revival_manager.storage import verify; print(verify(Path("scratch/synthetic.img"), hashlib.sha256(b"*"*4096).hexdigest()))'
sed '/^TEST_CASE("InProcessTestBackend: factory/,$d' "$src/test/privileged_writer_inprocess_test.cpp" > local.cpp
g++ -std=c++20 -pthread -I. -I"$src" proto/imager.pb.cc \
  "$src"/privileged_io/backends/{in_process_test,fault_injecting}.cpp \
  local.cpp "$src/test/privileged_writer_fault_test.cpp" \
  -lCatch2Main -lCatch2 -lprotobuf -o spike
./spike
```

The Manager independently verified all 4,096 bytes. Nine upstream cases passed including injected I/O failure. The two factory tests were excluded to avoid linking physical backends. Other candidates were inspected only.

## A06 evidence and outstanding qualification

On Linux x86-64 Python 3.14.4 the following 22 cases passed. The integration case invokes the kit on a synthetic root, then compares the full 512 MiB image and p1/p2 digests. Native inventories are fixtures. The lab protocol uses temporary regular files with synthetic identity. No physical or Windows operation was performed.

```bash
python3 -m pytest -q manager/tests/unit/test_storage.py manager/tests/unit/test_linux_lab.py manager/tests/integration/test_storage_kit.py
```

The Windows addition brings the local Linux suite to 58 passing storage cases with Python 3.12.14, including 36 Win32 simulations. Reproduce from the repository root with `python -m pytest -q manager/tests/unit/test_windows_lab.py manager/tests/unit/test_storage.py manager/tests/unit/test_linux_lab.py manager/tests/integration/test_storage_kit.py`.

[Windows Server 2025 run 49700856363](https://github.com/LoreXaI/Revival-OS/actions/runs/49700856363/job/153097571409) passed on commit `7027928`. A single virtual disk metadata handle remained open while Windows resolved the exact VHDX device three times. The 64 MiB zero-filled backup had SHA-256 `3b6a07d0d404fab4e23b6d34bc6696a6a312dd92821332385e5af7c01c421351`. Direct write, flush and two readbacks, including one after reopening the device, matched the synthetic image SHA-256 `d9992069b8f46c3f6aa94d8651a3c52c8f007f44b256c2782329afa276b3fa6d`. DiskPart detached the VHDX. Each run generates new random payload bytes. This evidence covers the transport only. USB metadata, media-change counters, operator confirmation and hotplug require a separate physical test.

Before enabling hardware use, obtain dedicated authorization and record host, exact release, kit digest, model, serial, topology and backup. Confirm rejection of mounted, occupied, nonblank, wrong and swapped devices without writing. On isolated blank media check exclusive opening, direct I/O, full backup, final digest after reconnection, partition hashes and interrupted-write handling. Repeat host inventory and file tests on native Windows. The separate Windows lab helper still requires physical qualification. No conclusion about NAS boot follows from these checks.
