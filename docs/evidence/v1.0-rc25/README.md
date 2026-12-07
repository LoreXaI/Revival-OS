# RC25 qualification record

This record summarizes archived tests for Revival OS on a QNAP TS-419P+. The [artifact fingerprints](reference-digests.json) identify the exact laboratory release and application tested. Additional component tests are identified as milestone evidence from earlier images in the RC25 cycle.

## Final system and application

| Environment | Scope | Result |
| --- | --- | --- |
| TS-419P+ | Signed RC25 update, orderly reboot and service recovery | Installed root digest matched. RAID1 remained `[UU]`, with the same mounts and zero ext4 errors. HTTPS, Samba, NFS, SSH and rTorrent returned. The rTorrent session retained its progress. |
| ARM926 QEMU | Exact signed system images, update and rollback | Both images booted through the rescue path. The persistent partition and GPT were unchanged. |
| ARM926 QEMU | OpenSSH data SFTP | Default and alternate ports, conflicting listener handling, account and group grants, read-only binds, transfer integrity, disabled shell, revocation and mount recovery passed. Administrative SSH remained available. |
| Firefox | Assets extracted from the candidate image | Dashboard navigation, telemetry, account settings, HTTPS, logs, storage, power, remote access, rTorrent, packages and media passed. |
| TS-419P+ | Adaptive cooling and data SFTP state after update | The cooling controller published the new disk quiet state. Future physical work covers a full 30-minute ATA standby window and the resulting fan transition. Data SFTP was disabled in the installed configuration. |
| TS-419P+ | aMule 3.2.7 package | Signature, binary and web asset digests, daemon connectivity and API snapshot passed. The empty queue and disabled autostart setting were preserved. |
| ARM926 QEMU | aMule 3.2.7 lifecycle | Signed update and rollback preserved application data. HTTPS caching, token renewal, API recovery and command parity passed. |

The tested RAID1 is the physical storage baseline. Additional layouts and selective volume operations have emulated coverage. Periodic maintenance is scoped to the primary volume. Automatic protective thermal shutdown is disabled by default.

## Selected component milestones

### Storage, SMART and cooling

- The stock two-member RAID1 has physical qualification. The ARM926 fixtures covered four-bay inventory, multiple persistent volume records, selective mount and unmount, format with the MD array preserved, volume isolation and selective service recovery.
- SMART fixtures covered disk and array identity, cache and trends, guarded acquisition, acknowledgement and persistent critical state, and selective P2P protection. The chassis test used synthetic diagnostic events for LCD, LED and buzzer.
- [Storage events](../../../buildroot/full-system/storage-events/README.md) keep up to 48 entries. The dashboard shows the latest 32. The tested clear-history operation uses the displayed revision to handle concurrent events and preserves active alerts, acknowledgements and SMART trends.
- The configured standby window is 30 minutes plus one minute of observation margin. The medium fan policy during that window was covered in ARM926 fixtures, including temperature boundaries and sensor failures.

### CESA and application crypto

- The six Linux test suites executed on Kirkwood covered AES-ECB, AES-CBC, SHA-1, MD5, HMAC-SHA1 and HMAC-MD5. All 36 known-answer vectors passed. A separate ARM926 QEMU run passed 14 extended suites on software providers.
- The upstream-aligned CESA module passed 1,048 serial comparisons, 524 HMAC and hash comparisons, 152 further serial comparisons, 4,560 concurrent SHA-1 and MD5 comparisons, 904 direct AF_ALG comparisons and 144 HMAC cases with cold provider loading in the physical convergence campaign. It uses explicit hardware hash selection with software fallback.
- A physical recheck of 14 rTorrent pieces ran during a 48 MiB Samba AES-CCM transfer. The copied file matched its independent SHA-256 reference. rTorrent recorded 27 correct CESA digests and acquired zero bytes from peers.
- In the physical SMB 3.1.1 fixture, signed reads reached 6.04 MiB/s with CMAC and 2.84 MiB/s with GMAC. The compatibility fixture also negotiated GMAC with a GMAC-only client. A separate isolated aMule scan validated three AICH roots, 162 leaves and the eD2k and MD4 digests.

### Download Station and virtual padding

An earlier RC25 image was tested on the TS-419P+ using a synthetic 13-file torrent. The source peer recorded all 1,643 requests. Each requested block contained real data. A legacy peer received the full logical stream, including padding. An isolated rTorrent restart and recheck validated all 14 pieces with zero additional BitTorrent bytes. Independent SHA-256 checks passed for the downloaded files and each NFSv3, Samba and administrative SFTP copy.

| Measure | Bytes |
| --- | ---: |
| Logical torrent size | 54,735,763 |
| Real contents and apparent file size | 26,814,926 |
| Virtual padding | 27,920,837 |
| Allocated bytes for the 13 files | 26,853,376 |
| Downloaded BitTorrent payload | 26,918,912 |
| Padding in received mixed blocks | 103,986 |
| Data copied by each file protocol | 26,814,926 |

The final filesystem inventory contained the 13 expected files. All padding paths were absent. This milestone also exposed three hardware digest divergences recovered by the software check, which led to the later CESA corrections.
