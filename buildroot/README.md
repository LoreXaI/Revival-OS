# System build

`buildroot/` is the Buildroot external tree. It contains board and kernel configuration, package recipes, and the system overlay. See the [CESA backport register](../docs/cesa-backports.md) for kernel patch provenance. Buildroot 2025.02.20 and Linux 6.12.119 are pinned by the services build.

Run from the repository root on a Linux build host with the required [Buildroot host packages](https://buildroot.org/downloads/manual/manual.html#requirement).

```sh
sh buildroot/phase5/build-services.sh "$PWD/out/services" ts419
```

The TS-419P+ services build produces `zImage`, `kirkwood-ts419-6282.dtb`, `rootfs.cpio.gz`, and `SHA256SUMS` under `out/services/services_ts419-build/images/`. Replace `ts419` with `qemu` to build the ARM926 emulation profile. The QEMU profile produces a root filesystem suitable for the emulated board and cannot exercise the Kirkwood CESA hardware.

The production profile layers additional service builds, runtime configuration and hardware support on the services build. [Root filesystem assembly](full-system/build-ext4-root.sh) accepts optional build inputs for these components. Its `- -` key arguments leave SSH keys unenrolled. See the [release procedure](../docs/releasing.md) for packaging and corresponding source requirements.

## Service launch and coverage checks

On both services profiles BusyBox init runs Buildroot’s unchanged `rcS` and `rcK`. Install a standard `/etc/init.d/SNNname` entry (two decimal digits) with its normal start and stop handlers. The entry and descendants inherit the caller’s Linux priorities. Buildroot sources `.sh` entries inside a subshell even without execute permission. Other entries must be executable. Manual start and restart inherit from their caller. Keep the existing rules that park generic network daemons in `/usr/lib/revival/manual-init` and the existing protection and recovery handlers.

For a separate deferrable job, have the service select its normal unprivileged identity first, then use `exec /usr/libexec/revival-work-exec background /absolute/worker [args...]` in that child. The helper replaces itself and uses [the shared CPU rule](full-system/workload/work-class.h) to request a nice value of at least +5. It never changes credentials or sets I/O priority. An unavailable priority API preserves inheritance and emits a diagnostic. Bad arguments and execution failure return 2 and 126 respectively. Keep the default for a mixed worker. Rolling back the service script and restarting restores ordinary inheritance for new launches. No marker or daemon survives the change. See the [package and workload contract](../docs/contracts/workload-policy.md).

Both profiles run [the audit](full-system/workload/launch-audit.py) after post-build installation. The ext4 assembler repeats it after all optional overlays. It checks the reviewed dispatchers, enumerates standard services automatically, and reports files and reasons for alternate startup, cron, device, network and observer CGI paths. Review each dispatcher digest against its source before accepting a change. The audit covers entry points in a trusted root. It cannot infer behavior inside arbitrary commands, interactive sessions, the kernel or an already-running process. Probe the actual worker when qualifying effects.

The audit checks optional hooks when installed. Network handlers must be executable regular files inside the image. Both Revival network event handlers source `/etc/revival/network-common`. The audit checks its digest, the login profile and the shell defaults installed for syslogd and seedrng. Review new files under `/etc/default` because init scripts can source them without execute permission. An ordinary service entry needs no registration.

Run these checks from the repository root after building the QEMU services profile. The host test needs BusyBox, a C compiler and the unpacked pinned Buildroot source. The optional guest test needs `debugfs`, `mkfs.ext4` and `qemu-system-arm`. It modifies only a temporary copy and boots without networking.

```sh
tests=buildroot/full-system/workload
output="$PWD/out/services/services_qemu-build"
python3 "$tests/test-launch.py" out/services/buildroot-2025.02.20
python3 "$tests/test-launch.py" out/services/buildroot-2025.02.20 \
    --images "$output/images" --arm-cc "$output/host/bin/arm-linux-gcc"
python3 "$tests/launch-audit.py" "$output/target"
python3 buildroot/full-system/test-service-supervision.py
```

The [firmware workflow](../.github/workflows/workload.yml) extracts and audits a TS-419P+ ext4 image assembled from the standard services archive without enrolled keys. The workflow omits the optional persistent state, administrator, application and storage automation overlays. A full build checks those inputs when [the assembler](full-system/build-ext4-root.sh) audits the merged tree immediately before creating ext4.

Base services images can ship BusyBox crond without a root crontab. The audit requires each reviewed cron job exactly once when its command or init script is present. The assembler also passes `--require-overlay storage` for `REVIVAL_STABLE=1` to require health sampling, event sampling and maintenance ticks. It adds `--require-overlay media` for `REVIVAL_MEDIA_RUNTIME=1` to require the Media tick. These flags catch missing jobs even if the entire corresponding overlay is absent.

For an extracted release, use the same flags as the build. Omit the Media flag for a stable image without Media.

```sh
python3 buildroot/full-system/workload/launch-audit.py UNPACKED_ROOT --require-overlay storage --require-overlay media
```

The ordinary service and its isolated child use the same test payload as the package tests. Negative fixtures cover direct respawn, modified dispatcher and supervisor, nonstandard init, cron, altered shell defaults, missing network functions, invalid hook paths and permissions, device hooks and unregistered CGI.
