# Revival OS 1.90 · QNAP TS-419P+

On 16 December 2026 the lab TS-419P+ completed the **signed RC25 → 1.90 system update**. The NAS booted through its existing USB rescue path. The source reference is [v1.90](https://github.com/LoreXaI/Revival-OS/tree/v1.90), commit `15850a19714bd41dd13674e608ebdb58d1ec97c7`. [Published qualification results](https://github.com/LoreXaI/Revival-OS/releases/tag/v1.90)

| Witness | Observation |
| --- | --- |
| Physical NAS, system | The booted system partition matched the device-bound candidate by SHA-256. Both GPT copies matched the starting layout. |
| Physical NAS, data | RAID1 returned healthy. ext4 reported zero errors. The state and data volumes remounted. |
| Physical NAS, operations | Administration and data services resumed. The scheduled RAID check retained its original appointment and retry time. |
| ARM926/QEMU | The exact candidate and rollback images passed installation and rollback with independent readback. The new rescue writer passed signed preparation and recovery after an interrupted write on disposable media. |
| Firefox | The browser suite passed against the dashboard assets extracted from the candidate. Published screenshots use synthetic responses. |

The hardware result covers an existing installation. The lab used the existing rescue environment. A new RootFS1 writer and a complete initial migration from QTS with these exact artifacts have separate test requirements. Earlier [RC25 results](../v1.0-rc25/README.md) remain applicable within their original scope.

The Manager displays this dated record on the matching hardware profile. The desktop application did not perform the physical update. The lab images, identifiers, private logs, layout dumps, keys and signed device bundle stay outside the release. For the source changes, see the [release notes](../../releases/v1.90.md). For desktop integration, see the [contract comparison](../../../manager/docs/firmware-1.90.md).
