# Third-party notices

Revival OS applies [GPL-3.0-or-later](LICENSE) to its original userspace code where no file-specific license is stated. Imported source, package patches and assets retain their applicable licenses and notices. Check the original source at the version used by each build.

| Component | Licensing source |
| --- | --- |
| Linux 6.12.119 | GPL-2.0-only with the Linux syscall exception where specified. [Kernel license rules](https://docs.kernel.org/process/license-rules.html) |
| Buildroot 2025.02.20 | GPL-2.0-or-later. Package patches follow the licenses of the packages they modify. [Buildroot licensing](https://buildroot.org/downloads/manual/manual.html#legal-info) |
| BusyBox 1.37.0 | GPL-2.0-only and bundled component notices. [BusyBox license](https://busybox.net/license.html) |
| Samba 4.22.11 | GPL-3.0-or-later and file-specific library notices. [Samba license](https://www.samba.org/samba/devel/copyright.html) |
| OpenSSH 10.6p2 | BSD, ISC and other file-specific notices. [Portable OpenSSH license](https://github.com/openssh/openssh-portable/blob/V_10_6_P2/LICENCE) |
| Dropbear 2026.93 | MIT-style license with additional notices for bundled code. [Dropbear license](https://github.com/mkj/dropbear/blob/master/LICENSE) |
| aMule, ReadyMedia, rTorrent and Rakshasa libtorrent | Preserve upstream GPL notices, exceptions and component-specific terms with the exact source and build inputs for each app. See [the application recipes](apps/README.md). |

## Binary distribution review

The RC25 firmware reference used SWUpdate 2024.12.1 linked to OpenSSL 3.5.9. The pinned SWUpdate README states GPLv2, while the project's current README states a generic OpenSSL exception. Confirm the exception applies to the exact version and source used for public firmware, or select and qualify a version with applicable terms. OpenSSL 3.x uses Apache-2.0. [Pinned SWUpdate license](https://github.com/sbabic/swupdate/blob/2024.12.1/README.md#license) · [Current SWUpdate license](https://github.com/sbabic/swupdate/blob/master/README.md#license) · [OpenSSL license](https://openssl-library.org/source/license/)

The TS-419P+ services profile successfully generated `legal-info`. Its report flagged missing license capture for the local telemetry package and the external Bootlin toolchain, and it did not archive Buildroot itself. The full firmware also adds components during assembly. Collect those separately when preparing the corresponding source of a binary release. [Release procedure](docs/releasing.md)
