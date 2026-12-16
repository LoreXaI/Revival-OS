# Contributing to Revival OS

Desktop code and tests belong in [manager/](manager/README.md). Review changes to release manifests, build inputs, layout, signing, recovery and resident APIs against the [contract audit](manager/docs/firmware-1.90.md). Publish only synthetic screenshots and reviewed lab summaries.

Start with the [system build profiles](buildroot/README.md) and run the fixtures for the component you change. Keep host, QEMU ARM926 and physical TS-419P+ results distinct. For behavior on a NAS, record the image or component version, the test conditions, and the result.

Place optional application integrations and their tests under `apps/<application>/`. Keep shared services, configuration and kernel packaging under `buildroot/`. Preserve upstream copyright and license notices and record the origin and purpose of backports.

Use `out/` for generated build products and `local/` for private lab records. Add reviewed, shareable qualification summaries to `docs/evidence/` with the accompanying release version. See [wiki development](wiki/README.md) for the documentation build.

Run `make legal-info` whenever changing a packaged dependency or qualifying a binary release. Use the same Buildroot configuration and download cache as the build. Follow the [release procedure](docs/releasing.md) to cover the toolchain, overlays and applications.

To contribute storage observations from Revival or another Linux system, use [Storage Discovery](kit/storage-discovery/README.md). Review the exported JSON and record whether it comes from physical hardware or a virtual machine.
