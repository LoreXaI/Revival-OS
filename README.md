# Revival OS

Revival OS brings a current Linux and Buildroot system to the QNAP TS-419P+. It includes a web dashboard, RAID and SMART monitoring, Samba, NFS, SFTP, a download station, and signed system updates with rollback.

The first source snapshot is **1.0-rc25**. The qualification record identifies the exact system image and the separate aMule 3.2.7 package tested on the TS-419P+. [Release notes](docs/releases/v1.0-rc25.md) · [Qualification evidence](docs/evidence/v1.0-rc25/README.md)

## Start here

- **Using a TS-419P+ with QTS?** See the [migration stages and prerequisites](wiki/docs/flows/first-install.md), the [Revival boot chain](wiki/docs/architecture/boot-recovery.md), and the [recovery choices](wiki/docs/flows/update-recovery.md#scegliere-il-percorso-di-recupero).
- **Already using Revival?** See [system updates and rollback](wiki/docs/flows/update-recovery.md) and the [kernel and driver maintenance notes](wiki/docs/architecture/kernel-maintenance.md).
- **Building and signing images locally?** Follow the [build and signing kit](kit/README.md) and check the [qualification status](wiki/docs/testing/release.md#stato-del-kit-pubblico).
- **Evaluating the hardware?** See [measured performance](wiki/docs/testing/performance.md) and [SMART, energy management and failure detection](wiki/docs/domains/preventive-storage.md).

**Release scope.** Source, build tools and the generic firmware preview are public. Prepare the preview offline with your own device keys. A ready-to-install release requires physical qualification from QTS through recovery on the TS-419P+. [Firmware preview and instructions](docs/releases/v1.0-rc25-preview.1.md) · [Release procedure](docs/releasing.md)

| Directory | Contents |
| --- | --- |
| [buildroot](buildroot/README.md) | Build profiles, kernel patches, services, dashboard packaging and update verification |
| [apps](apps/README.md) | Per-application integrations for aMule, ReadyMedia and rTorrent |
| [ui](ui/) | Dashboard assets and browser fixtures |
| [cesa](cesa/README.md) | Shared AF_ALG code and the Samba crypto integration |
| [recovery](recovery/) | Boot and recovery tooling used by the build and tests |
| [kit](kit/README.md) | Offline image assembly, per-device provisioning and signed update preparation |
| [docs](docs/) | Release notes, evidence and release procedure |
| [wiki](wiki/docs/index.md) | Project documentation in Italian, with architecture, workflows, and qualification evidence. [Build the wiki](wiki/README.md) |

Build the TS-419P+ or QEMU services profile using the [build instructions](buildroot/README.md). See the [release procedure](docs/releasing.md) for source and binary packaging.

Original Revival OS userspace code is distributed under [GPL-3.0-or-later](LICENSE), subject to file-specific licensing. [Upstream licenses and attribution](THIRD_PARTY_NOTICES.md)
