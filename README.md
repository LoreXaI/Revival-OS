# Revival OS

**1.91-rc2 · TS-419P+.** The installed H3 build (USB p1 `464d73db`, labelled RC1) completed the extended SMART test on both disks. RC2 changes only the release label. It includes [SMART-CORE, SMART-ADMIN and OPT-04 thermal policy](wiki/docs/testing/smart-final-01.md), [assisted RAID1 bad-block log setup](wiki/docs/testing/raid1-bbl-02.md), RAID1-BBL-01, LCD alerts and the SATA-01B device tree. Stable firmware remains 1.90. [Build and verification](wiki/docs/testing/h3-191.md) · [Changelog](wiki/docs/changelog.md) · [Physical eSATA checks still needed](wiki/docs/testing/sata-01-r.md#scheda) · [Archived branches](wiki/docs/testing/evidence/p4/installazione-96-v1/rami.csv)

[Code signing policy](manager/docs/code-signing.md) · [Test results and limits](manager/docs/candidate-0.4.md) · [Contributing](CONTRIBUTING.md) · [Report a security issue](SECURITY.md)

Revival OS brings a current Linux and Buildroot system to the QNAP TS-419P+. It includes a web dashboard, RAID and SMART monitoring, Samba, NFS, SFTP, a download station, and signed system updates with rollback.

## Downloads

[Guida ai file e archivio delle versioni](docs/releases/README.md)

| Product | Choose a file |
| --- | --- |
| **[Desktop Manager 0.4.1](https://github.com/LoreXaI/Revival-OS/releases/tag/manager-v0.4.1)** · preview | [Windows x64 · EXE](https://github.com/LoreXaI/Revival-OS/releases/download/manager-v0.4.1/RevivalManager-Setup.exe) · [Ubuntu 26.04 x64 · DEB](https://github.com/LoreXaI/Revival-OS/releases/download/manager-v0.4.1/revival-manager_0.4.1_amd64.deb) · [SHA256SUMS](https://github.com/LoreXaI/Revival-OS/releases/download/manager-v0.4.1/SHA256SUMS) |
| **Manager sources and guides** | [Manager source · TAR.GZ](https://github.com/LoreXaI/Revival-OS/releases/download/manager-v0.4.1/revival_manager-0.4.1.tar.gz) · [Python wheel](https://github.com/LoreXaI/Revival-OS/releases/download/manager-v0.4.1/revival_manager-0.4.1-py3-none-any.whl) · [Manuale italiano · PDF](https://github.com/LoreXaI/Revival-OS/releases/download/manager-v0.4.1/Revival-OS-Manager-IT.pdf) · [English manual · PDF](https://github.com/LoreXaI/Revival-OS/releases/download/manager-v0.4.1/Revival-OS-Manager-EN.pdf) · [Wiki italiana 0.3.0 · ZIP](https://github.com/LoreXaI/Revival-OS/releases/download/manager-v0.3.0/Revival-OS-1.90-Manager-0.3.0-wiki-it.zip) |
| **Firmware 1.90** · stable source | [Source archive](https://github.com/LoreXaI/Revival-OS/archive/refs/tags/v1.90.tar.gz) · [Release notes](https://github.com/LoreXaI/Revival-OS/releases/tag/v1.90) |
| **Firmware 1.91-rc2** · candidate | [Source tag](https://github.com/LoreXaI/Revival-OS/tree/v1.91-rc2) · [Qualification](https://github.com/LoreXaI/Revival-OS/blob/v1.91-rc2/wiki/docs/testing/smart-final-01.md) · No device image or TUF update |
| **Firmware 1.91-rc1 r4** · source preview | [Source archive and checksums](https://github.com/LoreXaI/Revival-OS/releases/tag/v1.91-rc1-r4) · [Kernel and storage qualification](docs/evidence/v1.91-rc1/storage-r4.md) |
| **Firmware 1.91-rc1 r2** · source preview | [Source archive and checksums](https://github.com/LoreXaI/Revival-OS/releases/tag/v1.91-rc1-r2) · [Test evidence](docs/evidence/v1.91-rc1/README.md) |
| **Firmware 1.91-rc1** · first preview | [Source archive and checksums](https://github.com/LoreXaI/Revival-OS/releases/tag/v1.91-rc1) · [Scope and tests](docs/releases/v1.91-rc1.md) |
| **Firmware kit** · experimental | [RC25 Preview 2](https://github.com/LoreXaI/Revival-OS/releases/tag/v1.0-rc25-preview.2) · [Assembly instructions](docs/releases/v1.0-rc25-preview.2.md) |

Use the desktop installer on your PC. **Windows Setup is unsigned.** Check the download origin and compare its SHA-256 with the published list. For the first install, confirm the installer digest through an independent trusted channel.

**Catalog verification.** Manager 0.4.1 includes the public TUF trust root. Targets 3 authorizes the `v1.91-rc1` and `v1.91-rc1-r2` source previews and retains the built-in checksums for stable `v1.90`. For revision 2, select `v1.91-rc1-r2` under experimental releases. The shared firmware label cannot distinguish an installed revision. The r4 source preview, RC25 and Manager releases are available directly on GitHub.

Open **Overview → NAS activity** to review SMART and RAID jobs. The dashboard controls scheduling. [Package review and compatibility](manager/docs/candidate-0.4.md)

Manager 0.4.1 can send a signed system update to Revival for verification and install an application package after a separate review and approval. The maintenance reboot remains in the NAS dashboard. These operations were tested against a local HTTPS server. The [Windows lab checks](manager/docs/candidate-0.3.md) covered WSL 2 and a virtual disk. Physical USB writing remains experimental.

[Windows and WSL 2](manager/docs/windows.md) · [Manager releases](https://github.com/LoreXaI/Revival-OS/releases?q=manager-v) · [Latest stable firmware](https://github.com/LoreXaI/Revival-OS/releases/latest) · [All releases](https://github.com/LoreXaI/Revival-OS/releases)

**[Revival OS 1.90](https://github.com/LoreXaI/Revival-OS/releases/tag/v1.90)** is the stable source release. The signed update from RC25 to 1.90 passed on a physical TS-419P+. The booted root matched the candidate, both GPT copies were preserved and RAID1 returned healthy. [Hardware results](docs/evidence/v1.90/README.md) · [Release notes](docs/releases/v1.90.md)

| On the NAS · Revival OS | On your PC · Revival OS Manager |
| --- | --- |
| [![Dashboard with example storage and network data](wiki/docs/images/dashboard-1.90.png)](wiki/docs/domains/dashboard.md) | [![Manager showing the dated TS-419P+ lab results](manager/docs/screenshots/hardware.png)](manager/README.md) |
| [Explore the dashboard](wiki/docs/domains/dashboard.md) with example telemetry | [Identify your NAS and prepare files](manager/README.md) |

## Start here

- **Using a TS-419P+ with QTS?** See the [migration stages and prerequisites](wiki/docs/flows/first-install.md), the [Revival boot chain](wiki/docs/architecture/boot-recovery.md), and the [recovery choices](wiki/docs/flows/update-recovery.md#scegliere-il-percorso-di-recupero).
- **Already using Revival?** See [system updates and rollback](wiki/docs/flows/update-recovery.md) and the [kernel and driver maintenance notes](wiki/docs/architecture/kernel-maintenance.md).
- **Building and signing images locally?** Follow the [build and signing kit](kit/README.md) and check the [qualification status](wiki/docs/testing/release.md#stato-del-kit-pubblico).
- **Evaluating the hardware?** See [measured performance](wiki/docs/testing/performance.md) and [SMART, energy management and failure detection](wiki/docs/domains/preventive-storage.md).

**Choose the matching inputs.** The 1.90 tag contains source and tools. The [generic firmware kit](docs/releases/v1.0-rc25-preview.2.md) belongs to preview 2. Manager can prepare that kit offline. The separate [1.90 build procedure](docs/releasing.md) requires matching sources and overlays. Keep device keys and personal images local.

## Repository map

| Directory | Contents |
| --- | --- |
| [manager](manager/README.md) | Desktop app, CLI, device profiles, release verification, tests and packaging |
| [buildroot](buildroot/README.md) | Build profiles, kernel patches, services, dashboard packaging and update verification |
| [apps](apps/README.md) | Per-application integrations for aMule, ReadyMedia and rTorrent |
| [ui](ui/) | Dashboard assets and browser fixtures · [Design](docs/design.md) |
| [architecture](architecture/phase4/) | First-boot audit shared with the kit |
| [cesa](cesa/README.md) | Shared AF_ALG code and the Samba crypto integration |
| [recovery](recovery/) | Boot and recovery tooling used by the build and tests |
| [kit](kit/README.md) | Offline image assembly, per-device provisioning and signed update preparation |
| [docs](docs/README.md) | Release notes, evidence and release procedure |
| [wiki](wiki/docs/index.md) | Project documentation in Italian, with architecture, workflows, and qualification evidence. [Build the wiki](wiki/README.md) |

Build the TS-419P+ or QEMU services profile using the [build instructions](buildroot/README.md). See the [release procedure](docs/releasing.md) for source and binary packaging.

Original Revival OS userspace code is distributed under [GPL-3.0-or-later](LICENSE), subject to file-specific licensing. [Upstream licenses and attribution](THIRD_PARTY_NOTICES.md)
