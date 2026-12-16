# Third-party notices

## Desktop Manager 0.2.0

Original [Manager](manager/README.md) code is licensed under [GPL-3.0-or-later](manager/LICENSE). The desktop and NAS have separate release processes. Firmware, user identities, WSL distributions and local build tools are excluded from the desktop packages.

| Artifact | Components and notices |
| --- | --- |
| Python wheel | Project code, assets, public release digests, signed demonstration data and project license. Runtime dependencies are declared in [pyproject.toml](manager/pyproject.toml). The source distribution also includes the installer recipes and LGPL text. |
| Ubuntu package | Uses system Qt, PySide6, Python and other distribution packages. Includes upstream Python source for python-tuf 7.0.1 (MIT or Apache-2.0) and jsonschema 4.26.0 (MIT). Their licenses are in the respective `.dist-info/licenses` directories under `/usr/lib/revival-manager`. The project license is in `/usr/share/doc/revival-manager/copyright`. |
| Windows installer | Includes the Python runtime, dynamically loaded Qt, PySide6 Essentials, Shiboken and Python dependencies. The [build recipe](manager/tools/freeze.py) installs the project `LICENSE`, [Python terms](https://docs.python.org/3/license.html) in `notices/Python.txt`, Qt identification and source references in `notices/Qt.txt`, `notices/LGPL-3.0.txt`, and available license, notice and SPDX files from installed wheel metadata. |

The 0.2.0 test build used PySide6 Essentials and Shiboken 6.12.1. Their package metadata lists LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only. Check [Qt for Python licensing](https://doc.qt.io/qtforpython-6/licenses.html) and [Qt third-party components](https://doc.qt.io/qt-6/licenses-used-in-qt.html) for the actual modules and plugins included. Compatible shared libraries can be replaced under `_internal`. The discovery component uses [zeroconf](https://pypi.org/project/zeroconf/0.154.1/) (LGPL-2.1-or-later). See [catalog dependencies](manager/docs/adr/catalog.md) for additional versions and licenses. The [storage review](manager/docs/adr/storage.md) describes external candidates evaluated separately. Their writers are excluded from the desktop package.

Preserve applicable [Inno Setup notices](https://jrsoftware.org/files/is/license.txt) and review the [PyInstaller exception](https://pyinstaller.org/en/stable/license.html). The frozen build collects notices from the build environment, which can include development tools and omit native dependencies. Before redistribution, reconcile the executable, plugins and native libraries with those notices, record exact versions and hashes, and provide corresponding source, modifications and build instructions as applicable. Keep source access available alongside downloads. Follow the [Qt redistribution guidance](https://www.qt.io/development/open-source-lgpl-obligations). An upstream URL or a passing installer test alone cannot establish license compliance.

## Firmware and NAS software

Revival OS applies [GPL-3.0-or-later](LICENSE) to its original userspace code where no file-specific license is stated. Imported source, package patches and assets retain their applicable licenses and notices. Check the original source at the version used by each build.

| Component | Licensing source |
| --- | --- |
| Linux 6.12.119 | GPL-2.0-only with the Linux syscall exception where specified. [Kernel license rules](https://docs.kernel.org/process/license-rules.html) |
| Buildroot 2025.02.20 | GPL-2.0-or-later. Package patches follow the licenses of the packages they modify. [Buildroot licensing](https://buildroot.org/downloads/manual/manual.html#legal-info) |
| GNU C Library in Bootlin ARMv5 glibc 2024.05-1 | Preserve the license notices and source at the Bootlin-pinned revision. [Bootlin glibc source](https://toolchains.bootlin.com/downloads/releases/sources/glibc-2.39-74-g198632a05f6c7b9ab67d3331d8caace9ceabb685/) |
| GCC 13.3.0 runtime in Bootlin ARMv5 glibc 2024.05-1 | Include the corresponding GCC sources, Bootlin patches and license notices, including the GCC Runtime Library Exception where applicable. [Bootlin GCC sources and patches](https://toolchains.bootlin.com/downloads/releases/sources/gcc-final-13.3.0/) · [GCC Runtime Library Exception](https://www.gnu.org/licenses/gcc-exception-3.1.html) |
| BusyBox 1.37.0 | GPL-2.0-only and bundled component notices. [BusyBox license](https://busybox.net/license.html) |
| Samba 4.22.11 | GPL-3.0-or-later and file-specific library notices. [Samba license](https://www.samba.org/samba/devel/copyright.html) |
| OpenSSH 10.6p2 | BSD, ISC and other file-specific notices. [Portable OpenSSH license](https://github.com/openssh/openssh-portable/blob/V_10_6_P2/LICENCE) |
| Dropbear 2026.93 | MIT-style license with additional notices for bundled code. [Dropbear license](https://github.com/mkj/dropbear/blob/master/LICENSE) |
| aMule, ReadyMedia, rTorrent and Rakshasa libtorrent | Preserve upstream GPL notices, exceptions and component-specific terms with the exact source and build inputs for each app. See [the application recipes](apps/README.md). |

## Binary distribution review

The RC25 firmware reference used SWUpdate 2024.12.1 linked to OpenSSL 3.5.9. The candidate for binary distribution uses SWUpdate 2026.12, whose tagged README and release announcement state the OpenSSL linking exception. The historical 2024.12.1 tag has its own license terms. OpenSSL 3.x uses Apache-2.0. Match the collected licenses and sources to the exact firmware before distribution. [RC25 SWUpdate license](https://github.com/sbabic/swupdate/blob/2024.12.1/README.md#license) · [Candidate SWUpdate license](https://github.com/sbabic/swupdate/blob/2026.12/README.md#license) · [SWUpdate release announcement](https://swupdate.org/news/2026-12-released/) · [OpenSSL license](https://openssl-library.org/source/license/)

The TS-419P+ services profile uses Buildroot `legal-info`. The telemetry recipe collects the repository's canonical GPL license. Collect Buildroot itself, the exact Bootlin runtime sources and notices, and the components added during firmware assembly and app packaging alongside the generated report. Reconcile this material with the release inventory. [Release procedure](docs/releasing.md) · [Firmware qualification plan](docs/firmware-release-plan.md)
