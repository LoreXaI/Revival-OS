# SYS-01 functional qualification

Run from `buildroot/full-system/storage-protection` on a Linux host. The tests
use temporary trees. Never invoke the installed power helper or source the
guest fragment on the host. Use Python with assertions enabled.

## Evaluator and adapters

Set HOST_JSON to a host Jansson prefix with include/ and lib/libjansson.a.
Set CC_ARM and ARM_JSON to the compiler and Jansson prefix of the same ARM
build. Set QEMU_ARM to the qemu-arm executable.

```sh
set -eu
d=$(mktemp -d)
cc -O2 -Wall -Wextra -Werror -std=c11 -I"$HOST_JSON/include" storage-protection.c "$HOST_JSON/lib/libjansson.a" -o "$d/host"
cc -O1 -g -Wall -Wextra -Werror -std=c11 -DSYS01_TEST -fsanitize=address,undefined -no-pie -I"$HOST_JSON/include" storage-protection.c "$HOST_JSON/lib/libjansson.a" -o "$d/paused"
"$CC_ARM" -static -O2 -Wall -Wextra -Werror -std=c11 -D_FILE_OFFSET_BITS=64 -I"$ARM_JSON/include" storage-protection.c "$ARM_JSON/lib/libjansson.a" -o "$d/arm"
python3 -B test-generation.py --barrier "$d/paused"
python3 -B test-generation.py "$d/host"
python3 -B test-generation.py "$QEMU_ARM" -cpu arm926 "$d/arm"
python3 -B test-policy-handoff.py "$d/host"
python3 -B test-policy-handoff.py "$QEMU_ARM" -cpu arm926 "$d/arm"
python3 -B test-generation-sampler.py "$d/host" "$QEMU_ARM" "$d/arm"
python3 -B test-storage-protection.py "$QEMU_ARM" -cpu arm926 "$d/arm"
python3 -B test-storage-protection-actions.py
python3 -B test-admission.py
(
  cd ..
  umask 022
  python3 -B test-storage-health.py
  python3 -B storage-events/test-storage-events.py
  python3 -B test-service-supervision.py
  python3 -B storage-layout/test-raid-boot.py
  python3 -B test-orderly-power.py
  python3 -B workload/test-launch.py "$BUILDROOT_2025_02_20"
)
```

Only the test build can stop at the calculation barrier. The parent waits for
a stopped child, queues new frames, then resumes or kills that child. The
ordinary host and ARM binaries use an independent owner of the actual file
lock. Neither test sends a power command. The service and power tests replace
the service manager, PIC and storage operations with local fixtures.

## Full ARM926 guest

Use QK-01 on `experimental/kirkwood-sim` at revision
`d1d2f8902da54a6354093b112bf0821f8fe4f8d3`. Its private prerequisites
include the verified H3 root named in the evidence manifest, guest kernel,
DTB, module and toolchain. Follow the isolated idle recipe in
`tools/kirkwood-sim/qk01/eth06/observer/idle`. Compose a fresh disposable
root with `compose.py --auto` (destination first). Replace only the following
paths in the unmounted guest copy with debugfs, then read back the bytes
and verify the filesystem with `e2fsck -fn`. Keep the stock QK synthetic
device and topology adapters.

| Guest directory | Sources relative to full-system |
| --- | --- |
| /usr/sbin | revival-storage-health, revival-supervise, revival-orderly-power, storage-events/revival-storage-events |
| /usr/libexec/revival | static ARM binary as storage-protection, storage-protection/storage-protection-actions, storage-layout/storage-raid-boot |
| /usr/lib/revival | storage-protection/storage-protection.sh (0644) |
| /usr/libexec/revival/config/adapters | storage-protection/protection-config as storage-protection |
| / | qk-init made from the generated init.sh up to but excluding `insmod /qk.ko`, followed by test-generation-guest.sh |

Use 0755 for the other listed targets. Start two independent copies using
`launch.sh BASE NEW_DESTINATION 3 60 36000 3`. QK attaches synthetic drives
and a private hub with one endpoint. There is no host interface. Run
`python3 -B test-generation-qk.py NEW_DESTINATION` for each output directory.
This checks the console assertions and reduces the four consecutive JSON
records from the guest. The full guest uses no test barrier, no power action,
and no external disk. Its RAM-only hot scenario uses a separate synthetic
uptime and identity. The two acquisition clients are tested separately via
their common C/C++ admission header, not as installed packages.

The public receipts can be checked without private images with
`python3 -B test-generation-qk.py ../../../wiki/docs/testing/evidence/sys-01-functional/v1/guest-*.json`.
This verifies accounting and the critical sequence. Verification of the
underlying guest console, firmware and original event digests requires the
private laboratory artifacts.
