# aMule

Revival aMule 3.2.7 uses the upstream aMule 3.2.0 engine with local patches. The application provides a headless ARMv5 runtime and a web interface under the Revival dashboard. AICH uses the shared AF_ALG SHA-1 path for qualifying leaves with software fallback.

`build-armv5.sh NEW_WORK_DIRECTORY REVIVAL_RTORRENT_SDK` fetches the pinned sources, prepares the SDK components and builds the application. `web/stage.sh UPSTREAM_AMULE_3.2.0_SOURCE NEW_ASSET_DIRECTORY` stages the web assets from pristine upstream source. The [application manager](../../buildroot/full-system/apps/README.md) handles signed installation and rollback. See the [RC25 evidence](../../docs/evidence/v1.0-rc25/README.md) for the application package and its qualification.

On the 1.91 candidate, the launcher keeps the initial storage admission through package materialization and worker startup. A newer stable publication is accepted when all five protection flags are clear and none of their last blocking generations changed. A pending, stale or revoked admission stops startup. Download Station shows the current storage or service setting and the last failed start.

Run `python3 -B apps/amule/test-launch-storage.py` from the repository root to exercise startup admission without accessing a NAS. The [ARM926 runtime test](test-runtime-qemu.py) covers the confined service and its storage lifecycle with fixture data.

The launcher logs the stage and reason on a storage admission or directory failure. In the web UI, the link form leaves its result next to the submission. For a single rejected eD2k link, the gateway can confirm an already shared complete file with a bounded read of the same hash and size. Run `web/test-ui.py` with the staged assets to verify accepted, invalid, blocked and already-shared submissions.
