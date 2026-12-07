# System build

`buildroot/` is the Buildroot external tree. It contains board and kernel configuration, package recipes, and the system overlay. See the [CESA backport register](../docs/cesa-backports.md) for kernel patch provenance. Buildroot 2025.02.20 and Linux 6.12.119 are pinned by the services build.

Run from the repository root on a Linux build host with the required [Buildroot host packages](https://buildroot.org/downloads/manual/manual.html#requirement).

```sh
sh buildroot/phase5/build-services.sh "$PWD/out/services" ts419
```

The TS-419P+ services build produces `zImage`, `kirkwood-ts419-6282.dtb`, `rootfs.cpio.gz`, and `SHA256SUMS` under `out/services/services_ts419-build/images/`. Replace `ts419` with `qemu` to build the ARM926 emulation profile. The QEMU profile produces a root filesystem suitable for the emulated board and cannot exercise the Kirkwood CESA hardware.

The production profile layers additional service builds, runtime configuration and hardware support on the services build. [Root filesystem assembly](full-system/build-ext4-root.sh) accepts optional build inputs for these components. Its `- -` key arguments leave SSH keys unenrolled. See the [release procedure](../docs/releasing.md) for packaging and corresponding source requirements.
