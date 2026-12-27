# rTorrent

The system image includes rTorrent and the Download Station bridge. Revival adds automatic reuse of existing data, persistent protection for overlapping sessions, optional full verification on completion, and virtual padding handling.

- [cesa](cesa/) contains the Rakshasa libtorrent 0.13.8 adaptation, padding support and AF_ALG SHA-1 regression fixtures.
- [web](web/) contains the rTorrent patch set, native XML-RPC bridge, and fixtures for upload, magnet, ownership and verification flows.
- [System service](../../buildroot/full-system/revival-rtorrent) controls the daemon and applies storage and service policies.

## Magnet downloads in candidate 1.91

Starting with `7879199`, Download Station records the start request and destination when adding a magnet. The managed service runs `watch-magnets` under the rTorrent account. It waits for session file renames through inotify and uses the existing import checks when the metadata arrives. Closing the browser does not cancel the request. Older metadata-only sessions still require an explicit start. Existing files, overlapping sessions and storage protection can prevent an unattended start.

See the [user workflow](../../wiki/docs/flows/torrent-update.md) and [ARM tests and limitations](../../wiki/docs/testing/rtorrent.md). The [reuse tests](web/test-rtorrent-reuse.py) cover background downloads with `--extended --automatic`.

### Metadata transfer and cancellation

Ship the matching libtorrent, launcher, web bridge, management broker and dashboard. The library handles fragmented MSE bitfields and limits outstanding requests for the specific 0.13.8 peer prefix. The [ARM qualification](../../wiki/docs/testing/rtorrent.md) separates the cleartext and encrypted runs.

The launcher supplies the private session directory through `REVIVAL_TORRENT_SESSION`. The bridge opts eligible imports into a creation receipt. Only the library records successful exclusive file creation. Older sessions without receipts retain queue-only removal. There is no recursive cleanup or automatic removal on stop.

The authorized `remove` action with just `hash` preserves data. Adding `cleanup: true` requests a preview. Submit its `confirmation` with the same hash and cleanup flag only after explicit approval. The bridge stops and closes the session, checks ownership and the selection again and isolates files individually. Never retry a partial deletion automatically. See [limits and recovery](../../wiki/docs/testing/rtorrent.md#annullare-un-download).
