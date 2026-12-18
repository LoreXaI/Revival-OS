# Revival Media

Revival Media packages ReadyMedia for DLNA sharing. The runtime manages scan admission, service access and persistent index state.

`build-armv5.sh NEW_WORK_DIRECTORY BUILDROOT_2025_02_20` builds the engine for ARMv5. `stage-engine.py` stages the engine, runtime libraries and notices. The optional package uses the [application manager](../../buildroot/full-system/apps/README.md).

## Experimental scanner priority

To keep streaming at the normal service priority, build the engine including patches 0027 and 0028 and add `--workload scanner=background` to the Media bundle command. This requires a schema 2 manager. The trusted launcher sets a fixed environment entry for this selection. Existing admission checks, the service lock, HTTP workers and the transaction lifetime are unchanged. A previous engine ignores the hint.

The default scanner opens SQLite at the inherited priority and requests nice +15 in `start_scanner()`. Patch 0027 moves that request ahead of opening SQLite for the opted-in scanner child. Both paths preserve an inherited numeric nice above +15. Neither path requests I/O IDLE. The [physical comparison](../../docs/evidence/storage-native/readymedia-ioprio-physical.md) showed mixed latency effects and longer scan times. Linux may still derive an implicit I/O level from nice.

Patch 0028 closes a race between checking the scan and stop flags and entering the long SSDP wait. The server checks the flags with SIGUSR2, SIGTERM and SIGINT blocked, then atomically restores the previous mask for `pselect`. This lets the scheduler see the acknowledgement while it still holds the maintenance lock. To exercise both sides of the wait boundary, point `SOURCE` at a patched, configured MiniDLNA source directory and run `cc -I"$SOURCE" apps/media/test-scanner-wakeup.c -o /tmp/test-wakeup && /tmp/test-wakeup`.

Run both modes against the rebuilt tree with `python3 apps/media/test-engine.py QEMU_ARM SYSROOT PAYLOAD` and repeat with `--scanner-background`. The latter requires five scanner nice readbacks and checks that the server retains its original nice. Add `--sqlite-probe-cc ARM_CC` to both commands to build a temporary ARM probe. QEMU loads it into the test engine only. It samples the current task immediately upon entry to `sqlite3_open`, allowing the test to check five distinct scanner children separately from the serving process. Repeat the opted-in command with `nice -n 17` on an ordinary host to test a stricter inherited value. These loopback tests cover the catalog and concurrent Range responses. They do not measure scheduling gains on physical hardware.
