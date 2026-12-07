# Preparing a release

## Reassembling an installation kit

RC25 is a source and documentation release. The [build and signing kit](../kit/README.md) assembles a Buildroot services base, USB image, matched boot and rescue pair, and a signed update from local inputs. Use the tagged sources and the [qualified RC25 components and evidence](evidence/v1.0-rc25/README.md) as the reference for the fully integrated firmware. A ready-to-install download still requires physical first-install qualification and the binary distribution review below.

1. **Build.** Use the pinned [TS-419P+ Buildroot profile](../buildroot/README.md). Select the qualified components and overlays for the target. For a first installation from QTS, assemble the matching [kernel and RootFS1 rescue pair](../wiki/docs/architecture/boot-recovery.md) and its modules.
2. **Assemble.** Build the USB root with the [ext4 assembly script](../buildroot/full-system/build-ext4-root.sh) and prepare the separate state partition. Use fresh device host keys and enroll the administrator's public key during provisioning.
3. **Sign.** For a system update, use [`usb-release-update.py plan`](../buildroot/full-system/usb-release-update.py) on an offline USB image to produce the manifest for the target layout, candidate and rollback. Sign `release.json` with the trusted Ed25519 release key and store the detached signature as `release.sig`. Use [`make-system-bundle.py`](../buildroot/full-system/swupdate/make-system-bundle.py) to sign the outer SWUpdate descriptor with the enrolled RSA release key.
4. **Verify.** Record SHA-256 for the final files. Use [`usb-release-update.py verify`](../buildroot/full-system/usb-release-update.py) to check signatures, images and layout. Test update and rollback on ARM926, then qualify first boot, provisioning and [recovery from QTS](../wiki/docs/flows/first-install.md) on the TS-419P+ before offering the kit for download. Complete the license checks below for the exact binaries.

## Build and evidence

Use a tagged source tree and record the exact build profile, toolchain, overlay inputs and app versions. Retain the component versions and test results for each artifact. Verify update and recovery using the exact images and use SHA-256 for artifact checksums.

Assemble distribution images from unprovisioned inputs. Use only the intended release trust anchors. Generate device host keys and enroll administrator credentials during provisioning. Keep signing keys, host keys, device enrollment records, disk serials, MAC addresses, and USB, RAID and filesystem identifiers in private device records. Use synthetic identifiers in examples and inspect the built filesystem before distribution.

## Buildroot legal information

Run the following from the repository root after configuring or building the TS-419P+ services profile described in [System build](../buildroot/README.md).

```sh
make -C "$PWD/out/services/buildroot-2025.02.20" \
  O="$PWD/out/services/services_ts419-build" \
  BR2_EXTERNAL="$PWD/buildroot" \
  BR2_DL_DIR="${REVIVAL_DL_DIR:-$PWD/out/services/dl}" legal-info
```

Read `legal-info/README`, the target and host manifests, and any warnings. Retain the exact source archives, configs, patches, build scripts and applicable license notices. Add the source and notices for the external toolchain, Buildroot itself, and the overlays and separately built applications. Review the complete set against the contents of the release and publish the applicable corresponding source with the binaries. [Buildroot's licensing guide](https://buildroot.org/downloads/manual/manual.html#legal-info)

The signed RC25 update is qualified for the lab TS-419P+. Its candidate and rollback images contain the device's SSH host private key and the enrolled administrator public key. The update manifest binds the images to the USB layout and identities and checks the starting root digest. Keep these artifacts with the device's private records. [RC25 qualification evidence](evidence/v1.0-rc25/README.md)

For distribution, reuse qualified components where applicable. Assemble unprovisioned inputs, enroll each device's own keys, and prepare compatible signed update and rollback images for the target installation. A first installation from QTS also needs the matching boot and rescue pair. Resolve the [SWUpdate license review](../THIRD_PARTY_NOTICES.md#binary-distribution-review) before distributing installable firmware.
