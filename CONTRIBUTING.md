# Contributing to Revival OS

Desktop code and tests belong in [manager/](manager/README.md). Review changes to release manifests, build inputs, layout, signing, recovery and resident APIs against the [contract audit](manager/docs/firmware-1.90.md). Publish only synthetic screenshots and reviewed lab summaries.

Start with the [system build profiles](buildroot/README.md) and run the fixtures for the component you change. Keep host, QEMU ARM926 and physical TS-419P+ results distinct. For behavior on a NAS, record the image or component version, the test conditions, and the result.

Place optional application integrations and their tests under `apps/<application>/`. Keep shared services, configuration and kernel packaging under `buildroot/`. Preserve upstream copyright and license notices and record the origin and purpose of backports.

Use `out/` for generated build products and `local/` for private lab records. Add reviewed, shareable qualification summaries to `docs/evidence/` with the accompanying release version. See [wiki development](wiki/README.md) for the documentation build.

Run `make legal-info` whenever changing a packaged dependency or qualifying a binary release. Use the same Buildroot configuration and download cache as the build. Follow the [release procedure](docs/releasing.md) to cover the toolchain, overlays and applications.

To contribute storage observations from Revival or another Linux system, use [Storage Discovery](kit/storage-discovery/README.md). Review the exported JSON and record whether it comes from physical hardware or a virtual machine.

## Submitting changes

Send a focused pull request from your fork to `main`. Explain the user need, supported model or contract affected, and how to reproduce your checks. Discuss broad changes in an issue first. Suitable contributions include documentation, reproducible fixes, tests and features consistent with the supported platforms and recovery paths. Only [LoreXaI](https://github.com/LoreXaI) integrates upstream and authorizes releases. Internal work can proceed directly on main. A merged change grants no publishing or signing rights.

Before building in a new clone, exclude local outputs and private records in `.git/info/exclude` (including `/out/`, `/local/`, `/private/`, `/backups/`, `/manager/dist/` and `/wiki/site/`). Keep keys and backups outside the checkout. Stage individual files and inspect the staged diff. Remove credentials, device identities, network addresses and personal data from logs and screenshots. Report exposures through [Security](SECURITY.md).

## Review depth

For a new feature, an uncertain failure or a performance claim, follow the [lab method](wiki/docs/testing/metodo-laboratorio.md). Identify the user outcome and invariants, trace the active path, check existing evidence and the best applicable native alternative, then choose the smallest test that can change the decision. Record the reasoning in the existing issue, plan or report. No separate form is needed.

For editorial changes check accuracy, links and rendering. For behavior changes run focused regression tests and describe remaining limits. For boot, storage, recovery, trust, dependencies or CI, identify failure and recovery paths and review the exact code, inputs and workflow changes before approving a run. Reuse earlier results where their dependencies are unchanged. Record which checks need repeating and why. External workflow runs require approval. Release decisions follow the [release procedure](docs/releasing.md).

## Release branches

| Branch | Purpose |
| --- | --- |
| `main` | Reviewed integration. Use the latest stable firmware release tag for production sources. |
| `maintenance/1.90` | Fixes for the stable firmware, starting at `v1.90`. Apply relevant fixes forward to the candidate and main. |
| `candidate/1.91` | Stabilization and evidence for the 1.91 series. Each published preview gets its own immutable tag. |
| `feature/manager-workload` | Follow-up desktop work on activity reporting and package review. The initial implementation is already in the candidate. |

External contributions still use forks and supervised review. Mention the intended line in the PR. Only the integrator publishes release tags. Firmware and Manager versions advance independently. A branch push grants no TUF authorization. Keep provisioned images, signing material and raw device records outside Git.
