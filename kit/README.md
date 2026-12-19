# Revival OS build and signing kit

The kit builds a TS-419P+ Buildroot **services base**, assembles an offline USB image, packages the direct kernel and rescue environment, and makes a signed system update for an existing installation. The fully integrated RC25 firmware uses additional overlays. See the [production root assembly](../buildroot/full-system/build-ext4-root.sh) for those inputs and the [RC25 evidence](../docs/evidence/v1.0-rc25/README.md) for the exact laboratory release.

The [firmware preview guide](../docs/releases/v1.0-rc25-preview.2.md) covers offline enrollment and assembly using the prebuilt LCD Net components. The preview has its own test scope and recovery requirements.

Each preview archive contains the firmware template built for its release tag. To include fixes from a later checkout, rebuild `root-template.ext4` with [`build-preview-template.sh`](../docs/releases/preview-build-inputs.md) and regenerate its checksum. The enrollment, USB assembly and signing commands use the resulting image and the target installation’s own identities and keys.

Run the tools from a Linux host with Python 3.12 or later and the [Buildroot build dependencies](../buildroot/README.md). Local assembly also uses `fakeroot`, `cpio`, `e2fsprogs`, `sfdisk`, `blkid`, `readelf`, `modinfo`, `openssl`, and `ssh-keygen`. Use a new directory under `out/` for each job and keep provisioned outputs with the device's private records. The kit works on image files. On-device installation and NOR programming are separate operations.

## Build and assemble

The root builder fetches the pinned services profile by default. To retain or reuse the build artifacts, use the existing Buildroot entry point and pass its verified `images/` directory.

```sh
sh buildroot/phase5/build-services.sh "$PWD/out/services" ts419
python3 kit/build-root.py out/services-root \
  --services-images out/services/services_ts419-build/images
```

`root.ext4` has fresh filesystem UUIDs and the expected state binding. It starts without enrolled SSH keys. Pass a device's Dropbear Ed25519 host key together with its administrator's Ed25519 public key to `build-root.py --host-key ... --authorized-key ...` to prepare an individual root. For a replacement root pass the incumbent `--root-uuid` and `--state-uuid`. Build metadata goes in `root-build.json`.

For stock U-Boot use the compact direct-services kernel. The services profile's standard `zImage` exceeds the 2 MiB NOR kernel slot. Supply the pinned `linux-6.12.119.tar.xz` from the Buildroot download cache, the ARMv5 toolchain's `host/bin`, and a TS-419P+ DTB for the target. For device-specific MACs use [the DTB preparation helper](../buildroot/full-system/kernel/prepare-stage-dtb.py) with `--inventory`, two verified Ethernet addresses with their PHY mappings, and `fdtget` and `fdtput`. Keep that inventory private.

```sh
bash kit/build-kernel.sh "$REVIVAL_LINUX_ARCHIVE" "$REVIVAL_ARM_HOST_BIN" \
  "$REVIVAL_TARGET_DTB" out/direct
python3 kit/build-root.py out/direct-root \
  --services-images out/services/services_ts419-build/images \
  --kernel-artifacts out/direct/kernel/artifacts \
  --host-key "$REVIVAL_DEVICE_HOST_KEY" --authorized-key "$REVIVAL_ADMIN_PUB"
REVIVAL_KERNEL_RELEASE="$(cat out/direct/kernel/include/config/kernel.release)"
python3 kit/assemble-usb.py out/direct-root/root.ext4 out/usb \
  --kernel-release "$REVIVAL_KERNEL_RELEASE"
```

The assembler checks the kernel module index, creates a clean 256 MiB state partition and verifies both partitions and GPT by readback. The explicit release selects the boot kernel when the root contains more than one module tree. `out/usb/assembly.json` records the generated identities and digests. The default disk image is 512 MiB. Use `--image-bytes` for the target's actual capacity when preparing a complete USB image so the backup GPT and signed layout agree. For initial boot use the provisioned direct root and a matching rescue pair.

## Add MD modules to an existing LCD root

For 1.91-rc1 r4, use the matching `lib/modules/<release>` directory extracted from an offline r3 root. The command accepts LCD Net or LCD Lab. Both use the unmodified public **LCD Net** `kernel/artifacts/linux.config` as a pinned input. Install host `kmod` for `depmod` and `modinfo`. Use a separate output per release.

```sh
release=6.12.119-lcd-net-revival-direct-services
bash kit/build-kernel.sh --raid-modules "$REVIVAL_LINUX_ARCHIVE" "$REVIVAL_ARM_HOST_BIN" \
  "$LCD_KIT/kernel/artifacts/linux.config" "$R3_ROOT/lib/modules/$release" out/raid-net
(cd out/raid-net/kernel/modroot && sha256sum -c ../SHA256SUMS)
```

Use the resulting `kernel/modroot/lib/modules/<release>` as the complete module tree for that release in a fresh staging directory. For an integrated LCD Net build, place it at that path in the prepared template inputs. The prepared boot kernel, rescue image and original r3 rollback root stay unchanged.

The build installs the [r4 MD patches](../kernel/README.md) in `md-mod.ko` alongside the additional drivers and dependency indices in p1. The core accounts for I/O started at tick zero and uses a fixed depth of 4 for explicit native MD checks on ARM32. Recovery, resync, repair and reshape keep the existing activity detector. Both LCD profiles disable module unloading and symbol versioning. The new core takes effect at cold boot.

The build checks the kernel image, RAID1 module, loader ABI, imported and exported symbols, and the original and updated MD core digests for the selected profile. Check any separately assembled p1 with the following command.

```sh
python3 buildroot/full-system/kernel/check-raid-modules.py --lcd-r4 \
  "out/raid-net/kernel/modroot/lib/modules/$release" --image "$CANDIDATE_ROOT"
```

See [1.91 module evidence](../docs/evidence/v1.91-rc1/storage-raid-modules.md) for the LCD Lab reconstruction limits and rollback implications.

## Package the rescue environment

Build the static ARMv5 BusyBox rescue profile with `--usb-maintenance` using the pinned `busybox-1.37.0.tar.bz2` from the Buildroot download cache. Provide a static ARMv5 Dropbear, an Ed25519 device host key in Dropbear format, and the administrator's SSH public key. Provide the [verified ARM rescue runtime](../buildroot/full-system/direct-rootfs1/pack.py) and the enrolled Ed25519 release public key. Build the host archive tool from the same kernel source.

```sh
bash buildroot/full-system/direct-rootfs1/build-busybox.sh \
  "$REVIVAL_BUSYBOX_ARCHIVE" buildroot/board/firstboot/busybox.config \
  "$REVIVAL_ARM_HOST_BIN/arm-linux-" out/rescue-busybox --usb-maintenance
cc -O2 out/direct/source/usr/gen_init_cpio.c -o out/direct/gen_init_cpio
python3 kit/pack-rescue.py \
  --usb-image out/usb/usb.img --kernel-build out/direct/kernel \
  --gen-init-cpio out/direct/gen_init_cpio --busybox out/rescue-busybox/busybox \
  --dropbear "$REVIVAL_STATIC_DROPBEAR" --host-key "$REVIVAL_DEVICE_HOST_KEY" \
  --authorized-key "$REVIVAL_ADMIN_PUB" --update-runtime "$REVIVAL_ARM_RESCUE_RUNTIME" \
  --release-key "$REVIVAL_ED25519_PUB" --output out/rescue
```

The tool reads the USB UUIDs, checks the root's p2 binding and module release, and audits the kernel and RootFS1 as a pair. It emits `revival-direct.uImage`, `RootFS1-stock.bin`, equivalent initramfs files, and `SHA256SUMS`. The rescue archives contain the provisioned identity. Use the [migration and recovery guide](../wiki/docs/flows/first-install.md) to understand the first-install and physical qualification stages.

### Check the NOR footprint offline

For the TS-419P+ lab starting from QTS 4.0.1 build 20130604, place the copied `/proc/mtd` table and two independently acquired complete 16 MiB NOR dumps in a private local directory. Run this on the build PC after assembling the rescue pair.

```sh
python3 kit/preflight-nor.py --mtd-map out/private/mtd.txt \
  --nor-first out/private/nor-first.bin --nor-second out/private/nor-second.bin \
  --rescue out/rescue
```

The JSON report gives the starting and expected SHA-256 for the complete NOR and each region. Keep these device-specific digests with the private captures. The previously qualified footprint replaces the first seven 256 KiB blocks of `mtd1` and all of `mtd2`. The last block of `mtd1` and the other four regions are preserved. The report uses only copied files. The physical procedure must separately establish the NAS model, starting firmware, provenance of the captures and the recovery route. Compare a fresh full readback with the expected digest before the first reboot. Run `python3 kit/test-preflight-nor.py` for the synthetic regression checks.

### Prepare the ARM maintenance runtime

Use an ARMv5 glibc cross-compiler with ARM OpenSSL and zlib in its sysroot. The services base alone does not provide the OpenSSL headers. Use matching ARM static builds of Jansson and libblkid. Set `ARM_CC` to the cross-compiler, `ARM_JANSSON` to the Jansson installation prefix, `ARM_BLKID_INCLUDE` to the parent of `blkid/blkid.h` and `ARM_BLKID_A` to the static libblkid archive.

```sh
set -eu
umask 077
REVIVAL_ARM_RESCUE_RUNTIME="$PWD/out/rescue-runtime"
mkdir "$REVIVAL_ARM_RESCUE_RUNTIME"
"$ARM_CC" -std=c11 -O2 -Wall -Wextra -Werror \
  -I"$ARM_JANSSON/include" -I"$ARM_BLKID_INCLUDE" \
  buildroot/full-system/usb-release-rescue.c \
  "$ARM_JANSSON/lib/libjansson.a" "$ARM_BLKID_A" -lcrypto -lz \
  -o "$REVIVAL_ARM_RESCUE_RUNTIME/usb-release-rescue.arm"
for library in ld-linux.so.3 libc.so.6 libatomic.so.1 libgcc_s.so.1 libcrypto.so.3 libz.so.1; do
  source=$("$ARM_CC" -print-file-name="$library")
  test -f "$source"
  install -m 755 "$source" "$REVIVAL_ARM_RESCUE_RUNTIME/$library"
done
(cd "$REVIVAL_ARM_RESCUE_RUNTIME" && sha256sum usb-release-rescue.arm *.so.* > SHA256SUMS)
```

## Sign an update

Use an offline image of the incumbent USB, a candidate p1, and its exact incumbent p1 as rollback. Use the exact kernel release in service. Supply the Ed25519 private key for the inner manifest and the RSA private key for the outer SWUpdate descriptor, together with the independently trusted public keys enrolled for those roles. For the noninteractive command use PEM keys stored in a private local directory.

For a new installation, generate the two signing pairs before enrolling their public keys. For an existing installation, use the keys already enrolled for it. Keep the private keys off the NAS.

```sh
umask 077
mkdir -m 700 out/keys
openssl genpkey -algorithm ED25519 -out out/keys/release.pem
openssl pkey -in out/keys/release.pem -pubout -out out/keys/release.pub.pem
openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:3072 -out out/keys/swupdate.pem
openssl pkey -in out/keys/swupdate.pem -pubout -out out/keys/swupdate.pub.pem
```

```sh
python3 kit/sign-update.py \
  --before out/usb/usb.img \
  --candidate out/candidate/root.ext4 --rollback out/direct-root/root.ext4 \
  --kernel-release "$REVIVAL_KERNEL_RELEASE" \
  --ed25519-key "$REVIVAL_ED25519_KEY" --ed25519-public-key "$REVIVAL_ED25519_PUB" \
  --rsa-key "$REVIVAL_RSA_KEY" --rsa-public-key "$REVIVAL_RSA_PUB" \
  --output out/signed-update
(cd out/signed-update && sha256sum -c SHA256SUMS)
```

The signer checks layout, filesystems, the incumbent root, the two key pairs and the signed outputs before publishing the local directory via Linux `renameat2`. The resulting `system-update.swu` requires a Revival installation with the matching SWUpdate verifier and trust anchors. For the base services profile, retain the resulting images and manifest as build artifacts and use the system's [release assembly procedure](../docs/releasing.md) to integrate runtime update support.

## Qualification and distribution

The kit was checked with a clean TS-419P+ Buildroot services build and freshly generated test keys. The compact Linux 6.12.119 image used 1,651,204 bytes of the 2 MiB NOR kernel slot. The paired RootFS1 archive used 5,727,191 bytes of the 9 MiB slot before zero padding. The generated USB image passed partition and filesystem readback. The ARM SWUpdate binary accepted the signed bundle in check mode under QEMU user emulation.

Run `python3 kit/test-assemble-usb.py` and `python3 kit/test-sign-update.py` for the host checks, including invalid keys and changed bundle contents. The [ARM926 rescue test](../buildroot/full-system/test-usb-release-rescue-qemu.py) passed a separate synthetic update and rollback after simulated damage to p1. The test checks the restored disk against the original byte for byte.

Before distributing installable firmware, qualify the exact images and recovery path on the intended hardware. The telemetry recipe collects the repository license through [`make legal-info`](../docs/releasing.md#buildroot-legal-information). Collect the Buildroot archive, Bootlin runtime sources and notices, and the inputs for the app and overlay inventory separately. Complete the binary distribution review for the selected SWUpdate and OpenSSL combination. [Public firmware qualification plan](../docs/firmware-release-plan.md) · [Third-party notices](../THIRD_PARTY_NOTICES.md#binary-distribution-review)
