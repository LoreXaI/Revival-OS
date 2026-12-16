# Preparing a release

Firmware and [Manager](../manager/README.md) use separate tags. Keep v1.90 tied to the [tested source](evidence/v1.90/README.md). For Manager use manager-vX.Y.Z, a package version matching the tag, a clean build, asset checksums and a separate release. Do not mark the desktop preview as the latest firmware release.

## Reassembling an installation kit

The [build and signing kit](../kit/README.md) on `main` provides the commands to assemble a Buildroot services base, USB image, matched boot and rescue pair, and a signed update from local inputs. The `v1.0-rc25` tag and its [qualification record](evidence/v1.0-rc25/README.md) identify the fully integrated laboratory release and its production overlays.

For Revival OS 1.90 use the source at `v1.90`. The root assembler reads the default version from [`VERSION`](../VERSION). Set `REVIVAL_RELEASE_VERSION` only when labelling an intentionally different build. [1.90 release notes](releases/v1.90.md)

1. **Build.** Use the pinned [TS-419P+ Buildroot profile](../buildroot/README.md). Select the qualified components and overlays for the target. For a first installation from QTS, assemble the matching [kernel and RootFS1 rescue pair](../wiki/docs/architecture/boot-recovery.md) and its modules.
2. **Assemble.** Build the USB root and separate state partition with the kit. Generate a device host key and enroll the administrator's public key during provisioning. Use the [ext4 assembly script](../buildroot/full-system/build-ext4-root.sh) when adding the production overlays.
3. **Sign.** Use [`kit/sign-update.py`](../kit/README.md#sign-an-update) with an offline image of the incumbent USB, the candidate root and the exact incumbent root for rollback. The tool signs the inner release manifest with Ed25519 and the outer SWUpdate descriptor with RSA. Both public keys must match the trust anchors for their respective roles on the installation.
4. **Verify.** Retain the kit's SHA-256 checksums and test update and rollback on ARM926 with the exact candidate and rollback images. Associate the test results with those image digests. [Kit qualification](../kit/README.md#qualification-and-distribution)

## Publishing installable firmware

Publish ready-to-install firmware only after testing the exact release images on the TS-419P+. Start from the declared QTS configuration and verify first boot into rescue, boot from USB, administrative access, update and rollback, and recovery back to QTS. Complete the license review for the exact components in the candidate before distribution. The historical RC25 results and the generic kit's emulation results document their respective test environments. [First installation from QTS](../wiki/docs/flows/first-install.md) · [Binary distribution review](../THIRD_PARTY_NOTICES.md#binary-distribution-review)

The [public firmware qualification plan](firmware-release-plan.md) defines the GitHub assets, per-device provisioning and physical acceptance steps.

The [firmware preview](releases/v1.0-rc25-preview.2.md) is a GitHub prerelease with a generic root template, boot and rescue inputs, and corresponding source. It documents the local and emulated qualification and identifies the physical tests still pending for a ready-to-install release. Users assemble the boot and rescue pair and enroll each device offline.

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

## Publication authority

[LoreXaI](https://github.com/LoreXaI) integrates changes and approves each release separately. Record the reviewed commit, protected tag, build run, platform, qualification scope and SHA-256 of every final file. Rebuild from the approved revision in a clean environment. Review the originating workflow and inputs before promoting any candidate. PR artifacts and passing tests alone cannot authorize publication. Create a new tag for a correction. Official tags cannot be moved or deleted.

For Windows follow the [signing policy](../manager/docs/code-signing.md). Verify the installer after signing and compute the published digest last. Identify unsigned previews explicitly. Keep project distribution approval, [catalog authorization](../manager/docs/adr/catalog.md) and each NAS owner's installation signature separate. Follow the [owner procedure](../manager/docs/adr/tuf-publication.md) for catalog changes under the fixed tag. Only renewal of unchanged, authenticated Targets can receive standing authorization. New releases, withdrawals and offline role renewals require explicit approval.
