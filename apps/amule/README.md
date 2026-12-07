# aMule

Revival aMule 3.2.7 uses the upstream aMule 3.2.0 engine with local patches. The application provides a headless ARMv5 runtime and a web interface under the Revival dashboard. AICH uses the shared AF_ALG SHA-1 path for qualifying leaves with software fallback.

`build-armv5.sh NEW_WORK_DIRECTORY REVIVAL_RTORRENT_SDK` fetches the pinned sources, prepares the SDK components and builds the application. `web/stage.sh UPSTREAM_AMULE_3.2.0_SOURCE NEW_ASSET_DIRECTORY` stages the web assets from pristine upstream source. The [application manager](../../buildroot/full-system/apps/README.md) handles signed installation and rollback. See the [RC25 evidence](../../docs/evidence/v1.0-rc25/README.md) for the application package and its qualification.
