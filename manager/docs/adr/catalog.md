# Catalog v1 and distribution trust

**Status** — Public GitHub discovery and digest-pinned export tested on the published release set. The enrolled download path was exercised with isolated temporary keys and a simulated GitHub repository. Scheduled online renewal was also exercised on a separate GitHub lab with an empty synthetic catalog. See the [owner procedure](tuf-publication.md). Project enrollment, TUF publication and physical qualification remain pending. The Manager contains no official bootstrap, project signing key, executable fixture or firmware. The TUF command stops with `no-project-root` unless using the demonstration. Desktop and NAS release processes remain independent.

## Public GitHub downloads

The desktop and `releases` command query [the project releases](https://github.com/LoreXaI/Revival-OS/releases) and [tag commits](https://api.github.com/repos/LoreXaI/Revival-OS/tags). The Manager does not run or install downloads. It can export the [reviewed baseline](../../src/revival_manager/catalog/public-pins.json) to a fresh folder inside a chosen existing directory. An approved TUF root is still required for the separate authenticated workflow.

| Channel | Results for the selected type |
|---|---|
| stable | All GitHub releases outside the prerelease channel, newest first |
| latest | Most recently published release, potentially a preview |
| experimental | Prereleases, newest first |
| archive | All published releases, including previews |

The default CLI channel is stable. Select Manager separately with `--kind manager`. For example, from a shell in an existing downloads folder use the following commands.

```sh
revival-manager releases --channel latest
revival-manager releases --channel archive --kind manager
revival-manager releases --channel stable --tag v1.90 --destination "$PWD"
revival-manager releases --channel experimental --tag v1.0-rc25-preview.2 --destination "$PWD"
revival-manager releases --channel stable --tag v1.90 --asset source.tar.gz --destination "$PWD" --offline
```

Omit `--asset` to fetch the complete selected release. Supplying an exact filename fetches one asset. The synthetic filename `source.tar.gz` selects the GitHub-generated source archive addressed by the full commit. The resulting `source.tar` removes GitHub's wrapping directory, retains the PAX commit, and has its own SHA-256 in any generated descriptor. Tar serialization differs from a local Git archive. Keep the matching descriptor alongside the output.

| Baseline reviewed on 16 December 2026 | Contents and limits |
|---|---|
| [1.90](https://github.com/LoreXaI/Revival-OS/releases/tag/v1.90) | Source and Italian wiki ZIP. The generated developer descriptor requires separate consent for a source build. No ready-to-install kit was published. |
| [Firmware preview 2](https://github.com/LoreXaI/Revival-OS/releases/tag/v1.0-rc25-preview.2) | Source, provisioning kit, source supplement and checksums. The full download adds a standard descriptor. Supply the actual device identity and inventory through the guided workflow. See preview 1 for inherited sources. |
| [Firmware preview 1](https://github.com/LoreXaI/Revival-OS/releases/tag/v1.0-rc25-preview.1) | Source, provisioning kit, corresponding sources and checksums. Export only. The large source supplement alone is 695,639,650 bytes. |
| [RC25](https://github.com/LoreXaI/Revival-OS/releases/tag/v1.0-rc25) | Historical source only |
| [Manager 0.1.0](https://github.com/LoreXaI/Revival-OS/releases/tag/manager-v0.1.0) | Desktop preview source, Debian package, Python wheel, source distribution and checksums |

**Trust boundary.** GitHub supplies the listing and release notes. The label stable describes the publication channel. It makes no claim about hardware qualification. The Manager contains a snapshot of release IDs, tag commits, channel flags, asset names, lengths and SHA-256 hashes reviewed for the above inputs. This integrity check relies on the Manager distribution itself. It supplies neither a project signature nor protection against a frozen index. Each listing must match the complete pinned set before export. In builds without a project root, unknown or modified releases remain view-only. A separately enrolled build also accepts compatible releases authenticated by TUF, and only retains embedded pins explicitly authorized by signed legacy_tags. A changed GitHub archive encoding will fail closed until reviewed. A cached index can miss withdrawals. Use `--offline` only with a previously synchronized index and previously downloaded files.

**Validation.** Linux with Python 3.12.17 was used to query GitHub, download all eleven uploaded assets and five source archives, and check each asset against the API digest. Where published, the release checksum files also matched. For each commit the original and rewritten archives matched the local Git archive by paths, member types, modes, link targets and file contents. All five exports succeeded offline from the verified bytes. The kit unpacker accepted both generated source descriptors and the guided inspector accepted the preview 2 folder. This exercise did not build firmware, execute a downloaded program or touch a NAS. Run `python -m pytest -q tests/unit/test_public_catalog.py` for repeatable network-free coverage of selection, cache use, altered assets, changed releases, arbitrary download URLs and missing pins.

## Decision and evidence

Use [python-tuf](https://github.com/theupdateframework/python-tuf) through its public `ngclient.Updater` and `FetcherInterface` APIs. In the local spike, Updater authenticated a versioned root chain and top-level roles, handled expiry and reused cached roles. Starting each refresh from the bundled bootstrap prevents an unverified replacement of the root pointer from establishing trust. TUF 7.0.1 includes a Windows hard-link fallback for the root pointer. Windows filesystem behavior still needs native qualification.

A checksum file alone cannot authenticate its own origin or withdrawal. A bespoke signed JSON format would require maintaining key authorization, rotation, expiry and anti-rollback logic. This design delegates those to TUF. The signed target descriptor authenticates the **exact bytes** of UTF-8 `catalog.json`, including whitespace. The catalog binds every asset to a release tag, commit, asset filename, length and SHA-256. The inner NAS Ed25519 and SWUpdate RSA identities never participate here.

The spike used the following installed distributions, with license expressions taken from wheel metadata. Reinspect the complete dependency graph and ship all applicable notices before distribution.

| Component | Version | SPDX | Use |
|---|---|---|---|
| tuf | 7.0.1 | Apache-2.0 OR MIT | Metadata refresh, verification and expiry |
| securesystemslib | 1.6.0 | MIT | TUF keys, ephemeral fixture generation |
| cryptography | 51.0.1 | Apache-2.0 OR BSD-3-Clause | Signature backend |
| httpx | 0.29.0 | BSD-3-Clause | Streaming GitHub transport with HTTPS verification |
| filelock | 3.32.7 | MIT | Serialize catalog writers |
| jsonschema | 4.26.0 | MIT | Draft 2020-12 validation |
| packaging | 26.4 | Apache-2.0 OR BSD-2-Clause | Version comparison |

## Try the signed demonstration

With the Manager installed, run the following commands. The first selects a synthetic preview explicitly and stages a 72-byte inert text file. The second requires a verified cache and rechecks expiry and content without a network request. Omitting `--preview` yields no selected release.

```sh
revival-manager catalog --demo --preview --download
revival-manager catalog --demo --preview --download --offline
```

The [fixture generator](../../tools/catalog_fixture.py) is developer tooling. It generates fresh disposable keys in memory and writes only public role metadata and inert test data. Regenerating it changes the demo trust root. The long-lived fixture dates are for tests only. Never promote any fixture to project metadata.

## Local developer staging

The [preview 2 instructions](../../../docs/releases/v1.0-rc25-preview.2.md) describe the historical download and checksum process. The [example](../kit-example.json) records the source digest from a local Git archive of the tagged commit and the kit digest from the staged release SHA256SUMS. A local staging run on Linux matched both. These are historical development inputs, separate from the signed demonstration and official catalog.

From the manager directory with an installed development environment and an already trusted local checkout, put the downloaded kit in a local assets directory. Select a fresh private destination. No network, extraction, device enrollment or kit execution occurs.

```sh
python tools/stage_local.py v1.0-rc25-preview.2 docs/kit-example.json /path/to/assets /path/to/new-workspace --repository ..
```

The helper checks the tag against commit `d633b8b9388d798132407d3263877e02d12adcef`, regenerates an uncompressed source tar and checks both staged digests against the supplied template. Git archive settings may affect exact bytes. A mismatch stops staging. Inspect the new `kit.json`, especially the synthetic device name, inventory, panel, image size, vault and output, before using the separate local-code consent flow. Substituting another reviewed tag and matching template supports subsequent baselines. This process neither authenticates the publisher nor populates the official cache.

## Schema and policy

[The JSON schema](../../src/revival_manager/catalog/release-v1.schema.json) defines a single target containing releases and a global positive revision. Increment the revision on every content change, including withdrawal. Keep identical revisions byte-identical. Use a PEP 440 comparable version independent of the historical Git tag string. Source and kit filenames are complete GitHub release asset names. The v1 source must be a plain unprefixed Git archive. The adapter checks the archive commit. The profile uses `TS-419P+`, `ts419pplus` and `armv5`. The current Manager contract is 1.

* Stable, preview and developer are distinct selections. A prerelease version cannot enter stable. The highest eligible version wins within the selected channel. A historical release must still appear in the current authenticated catalog.
* Qualification records identify an operation, its required asset IDs, evidence, scope and limitations. Host evidence permits preparation. Device operations require physical evidence and an exact listed starting version. Rollback requires an explicit release ID. Additional hardware and workflow gates still apply independently.
* Client-side validation rejects ambiguous JSON, inconsistent tags and commits, cyclic or missing asset dependencies, incompatible contracts during selection and unrecognized fields. Remote strings are data. A verified file in cache confers no authority to run it.
* Each refresh pins `catalog.json` through TUF and checks its revision against the previous successful sync. Keep the metadata directory, root history and sync record private and persistent. Preserve them during blob cleanup. Local state deletion loses rollback history. The client assumes a reliable host clock and protected application files.
* Files are streamed to temporary siblings and atomically replaced on successful size and digest checks. Cached files undergo full rehashing. Metadata and demo caches are separate. A failed refresh never silently selects an older release. An interrupted metadata update may require a new synchronization before offline use. Offline use cannot learn about newer withdrawals and stops at expiry. Keep separate recovery media and backups.
* The transport uses the fixed official GitHub release path and constrained HTTPS redirects. It sends no access tokens. Rate limits or access denial return `access-limited`. Retry after access is available or explicitly request offline mode. The public download path was exercised against live GitHub redirects. TUF metadata hosting still requires validation.

## Proposed publication sequence, pending authorization

1. Build on a trusted tagged commit. Produce the exact archive with `git archive --format=tar COMMIT`. Collect complete release assets, corresponding source, checksums, licenses, SBOM, build record and qualification witnesses under the [firmware release policy](../../../docs/releasing.md). Keep preview limitations explicit.
2. Run `python tools/check_release.py catalog.json TAG ASSETS --repository ..` from the manager directory for each proposed firmware release. This read-only check compares the tag, source bytes and every declared asset. It outputs the unsigned catalog target digest and length. It cannot certify provenance, licenses, safety or qualification. Check each separately. Never let a successful build or preflight authorize publication.
3. After separate approvals, place assets under `LoreXaI/Revival-OS/releases/download/TAG/`. Use an independently controlled TUF repository process, with offline threshold root keys and separated target, snapshot and timestamp roles. Approve an exact initial public root and ship it through a reviewed Manager release. The [separate operator tool](tuf-publication.md) stages public metadata and requires an explicit approval digest before uploading.
4. The proposed metadata location is the GitHub release tag `manager-catalog-v1`. Serve sequential `N.root.json`, `N.targets.json`, `N.snapshot.json`, the target `SHA256.catalog.json` and lastly `timestamp.json`. Use consistent snapshots. Rehearse timestamp replacement and cache propagation before enabling this transport. Renew metadata before expiry through a controlled process.
5. Rotate by sequential TUF roots authorized by both old and new thresholds. Remove compromised keys, renew affected roles and mark withdrawn firmware in a newer catalog. Retain intermediate roots. If trusted rotation is impossible, stop use and deliver a newly reviewed Manager bootstrap through an independent authenticated channel. Never bypass expiry by adjusting the clock or deleting history.

Run `python -m pytest -q tests/unit/test_catalog.py` from the manager directory. Tests cover signed fixtures, altered content and signatures, unknown keys, expiry, version rollback, selection, transport failures, interrupted transfers, local developer staging and publication preflight. Production signing, live rotation, real GitHub publication and hardware behavior are outside these tests.

## Custody and authority

The owner controls encrypted custody and separate encrypted recovery copies. Root uses a two-of-three threshold offline. Targets stays offline with separate keys. Snapshot and Timestamp have distinct keys and may be automated only after explicit approval and isolation of their signing service. Release approval alone cannot enroll a root. Follow the [owner procedure](tuf-publication.md) for publication and key changes.
