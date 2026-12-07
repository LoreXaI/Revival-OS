# rTorrent

The system image includes rTorrent and the Download Station bridge. Revival adds automatic reuse of existing data, persistent protection for overlapping sessions, optional full verification on completion, and virtual padding handling.

- [cesa](cesa/) contains the Rakshasa libtorrent 0.13.8 adaptation, padding support and AF_ALG SHA-1 regression fixtures.
- [web](web/) contains the rTorrent patch set, native XML-RPC bridge, and fixtures for upload, magnet, ownership and verification flows.
- [System service](../../buildroot/full-system/revival-rtorrent) controls the daemon and applies storage and service policies.
