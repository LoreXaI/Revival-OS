# Applications

| Application | Sources in this repository | Delivery |
| --- | --- | --- |
| [aMule](amule/README.md) | ARMv5 build, headless runtime, AICH, web UI and tests | Signed optional application |
| [Revival Media](media/README.md) | ReadyMedia build, runtime, indexing policy and tests | Signed optional application |
| [rTorrent](rtorrent/README.md) | Rakshasa libtorrent patches, XML-RPC bridge and tests | System image |

The [system application manager](../buildroot/full-system/apps/README.md) manages signed optional packages and their persistent data. Common service lifecycle, storage, and access policy live in [the system tree](../buildroot/full-system/).
