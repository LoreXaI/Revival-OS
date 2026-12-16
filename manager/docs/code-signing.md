# Code signing policy

The current Windows preview is unsigned. SignPath Foundation has not issued a project approval. Test signatures are restricted to disposable GitHub-hosted Windows runners. No test certificate or test-signed build is published for installation.

The [repository owner](https://github.com/LoreXaI) maintains the project. Before enabling production signing, the owner must designate committers, reviewers and signing approvers, confirm multi-factor authentication, verify redistribution rights and complete the [Foundation application](https://signpath.org/apply). Publish the approved roles and provider attribution on the release pages according to the [Foundation conditions](https://signpath.org/terms). A signing request requires review against the approved source and build provenance.

## Production prerequisites

1. Configure the [GitHub connector](https://docs.signpath.io/trusted-build-systems/github) for the approved repository and protect Manager tags. Restrict the manager-signing environment to approved release tags, with required reviewers. Keep submission rights separate from approval rights.
2. In that environment configure the provider-issued secret SIGNPATH_API_TOKEN and variables SIGNPATH_ORGANIZATION_ID, SIGNPATH_PROJECT_SLUG, SIGNPATH_POLICY, SIGNPATH_CONFIG_APP, SIGNPATH_CONFIG_SETUP and SIGNPATH_CERT_SHA256. Confirm the expected signing certificate fingerprint independently. Restrict each artifact configuration to its intended executable.
3. Run the [signing workflow](../../.github/workflows/manager-sign.yml) manually in signpath mode on a matching protected Manager tag. The workflow tests sources, requests signing of the launcher, checks certificate identity and timestamp, packages the signed launcher, requests the installer signature, checks it, installs and removes the candidate. Verify final hashes and approval before any separate release publication.

Production stays disabled until the owner sets the repository variable `MANAGER_SIGNING_ENABLED` to `true` after approval. Only protected `manager-vX.Y.Z` tags matching the package version qualify. Review both requests in `manager-signing` separately, first the launcher and then the installer. Compare each artifact ID with the approved run. Only the two submission jobs receive the provider token. They run without a source checkout. Lab mode uses disposable certificates without entering this environment.

## Privacy

The Manager has no automatic telemetry. User actions can contact GitHub for downloads, Linux distribution and build sources during setup, local Bonjour services during discovery and the selected NAS during administration. The NAS receives the credentials and chosen files for the requested operation. The Manager does not store the password in the activity journal. Review diagnostic exports before sharing them. GitHub handles requests under its [privacy statement](https://docs.github.com/en/site-policy/privacy-policies/github-general-privacy-statement). The desktop application sends no user files to SignPath.
