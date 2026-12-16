# Preparare file locali · Prepare local files

## Italiano

Il contratto 1 copre il profilo TS-419P+ LCD Net. Le operazioni producono file privati. Nessun comando scrive sul NAS, sulla NOR o su dischi fisici. Conservare separatamente dati, p2, copie del sistema e chiavi. Le immagini personalizzate incorporano l'identità SSH del NAS.

1. Su Linux x86-64 usare un account ordinario, Python 3.12 o successivo nel PATH, gli [strumenti del kit](../../kit/README.md), un compilatore C e device-tree-compiler. Usare un disco Linux locale privato ed eseguibile. Controllare con `revival-manager environment --mode standard`. Lo spazio aggiuntivo stimato è 2 GiB oltre alla capacità dell'immagine. Per la compilazione la soglia preliminare è 12 GiB. La compilazione effettiva può richiederne di più.
2. In una directory privata copiare [l'esempio per preview 2](kit-example.json). Per un test locale su codice controllato produrre il tar dalla radice del repository con `git archive --format=tar --output=/percorso/privato/source.tar d633b8b9388d798132407d3263877e02d12adcef`. Affiancare il kit binario esatto già verificato. L'esempio fissa il digest di entrambi gli archivi. Un digest locale non autentica l'editore. Usare solo archivi verificati indipendentemente e codice ispezionato. L'opzione di consenso locale autorizza l'esecuzione di quel codice con i permessi dell'utente e accesso alle chiavi temporanee.
3. Per la prima preparazione seguire la [procedura del proprietario](../../docs/releases/v1.0-rc25-preview.1.md#prepare-the-images) per creare le identità. Per un aggiornamento servono necessariamente quelle già registrate. Posizionare i sei file `host-key`, `administrator.pub`, `release.key`, `release.pub`, `swupdate.key`, `swupdate.pub` nella directory privata `owner`. La chiave privata SSH dell'amministratore rimane separata. Usare `revival-manager vault owner device.vault --device synthetic-lab` sostituendo l'identificativo sia nel comando sia nel JSON. Scegliere una passphrase lunga e unica di almeno 12 caratteri.
4. Adattare l'inventario `ethernet.ini`, il kernel, il pannello (`a125` solo se verificato, `none` senza opzione LCD) e la capacità reale in byte. Il valore 512 MiB nell'esempio è per un test su file. Eseguire `revival-manager kit kit-example.json --trust-local-code --offline`. I percorsi sono relativi al JSON. L'output deve essere nuovo. Il kit verifica la root, la GPT, entrambe le partizioni e la coppia di soccorso. Consultare `report.json`, `usb/assembly.json` e `rescue/SHA256SUMS`.
5. Per l'aggiornamento usare `mode` uguale a `update`, una nuova destinazione e i campi `before` e `rollback` al posto di inventario e capacità. Servono una cattura offline verificata dell'intera USB e l'esatta p1 corrente. Il Manager confronta le chiavi nella p1 con il vault e conserva gli UUID. Il kit verifica la corrispondenza della p1, firma e controlla il bundle. Consegnare `signed/system-update.swu` al [workflow residente](../../wiki/docs/flows/update-recovery.md). Avvio, stato dei servizi ed eventuale rollback richiedono riscontri separati.

Per trasferire le identità copiare il vault cifrato senza sovrascrivere l'originale e conservare separatamente identificativo e passphrase. Il vault usa AES-256-GCM e scrypt con sale casuale e associa l'identificativo ai dati autenticati. L'importazione lascia intatti i file originali. Una perdita di chiavi o passphrase richiede una copia valida. Non c'è recupero automatico. I file temporanei privati sono rimossi in uscita normale. Un arresto improvviso può lasciare directory `.kit-*` da proteggere. Nessuna garanzia di cancellazione fisica o integrazione con portachiavi OS.

### Compatibilità del compilatore device tree

Se compare `KIT_DTC_STRING_LIST_REQUIRED`, il compilatore non mantiene la rappresentazione delle stringhe richiesta dal kit. Su Windows rilanciare la configurazione online della distribuzione dedicata in Impostazioni. Su Linux usare `dtc` 1.7.2 nel PATH, poi ripetere il controllo ambiente. Non modificare la verifica del profilo nel firmware.

## English

Use a non-root Linux x86-64 account with the [kit dependencies](../../kit/README.md), Python 3.12+, a C compiler and device-tree-compiler. Check `revival-manager environment`. Work on a private executable Linux filesystem. [The sample](kit-example.json) pins a local preview 2 test. Generate its source tar with the exact Git command above and supply the matching, independently verified kit archive. Local execution grants the supplied code access to temporary keys. Never accept configuration or archives from an untrusted source.

Import the six owner files listed above using `revival-manager vault owner device.vault --device synthetic-lab`. Match the device identifier in the configuration. Back up the encrypted vault, passphrase and device identifier separately. Retain the SSH administrator private key separately. Set the observed Ethernet inventory, exact kernel, verified panel option and image size. The example uses a synthetic 512 MiB disk. Run `revival-manager kit kit-example.json --trust-local-code --offline`. Paths resolve relative to the configuration. Choose a new output directory. Review `report.json`, the assembly witness and rescue checksums. Treat all outputs as sensitive.

For updates choose `update`, supply `before` (verified full USB image) and `rollback` (its exact incumbent p1), keep the enrolled keys and use a new output. Transfer the resulting signed bundle through the resident workflow separately. No hardware writes or boot verification take place here.

## Developer contract and limitations

Set `mode` to `developer` and keep `contract`, `source`, `source_sha256`, `commit` and `output`. Add `--allow-build`. Without extra inputs this invokes the tagged `kit/build-root.py` which runs Buildroot for the services base and downloads build dependencies. For the integrated template supply `prepared` and `prepared_sha256` for a tar of the [prepared ARM inputs](../../docs/releases/preview-build-inputs.md) rooted at their top-level directories. This invokes the release's `kit/build-preview-template.sh`. The archive must be relocatable, under 8 GiB expanded, with no escaping links, hard links or device nodes. Only direct internal links to files are supported. Preparing the separate ARM overlays and toolchains from source remains manual. Neither developer recipe was qualified in this run.

Source and binary archives have independent 512 MiB staging limits. Local sources must carry the Git archive PAX commit. Binary kits must declare the same source commit and contain internal checksums. An authenticated catalog would instead resolve recipe `ts419pplus-kit-v1`, source and kit assets through the official catalog. That path remains blocked pending an approved root and compatible publication. Windows delegates Linux preparation to the dedicated WSL 2 environment below. See the hosted Windows results below. Physical media require separate qualification.

## Windows x86-64 · WSL 2

**Italiano.** Serve un PC con virtualizzazione abilitata e spazio sia sul volume di sistema sia nella cartella privata di destinazione. Controllare l’ambiente. Se WSL è assente, autorizzare l’attivazione e riavviare se richiesto. Con WSL disponibile autorizzare la configurazione online. Se il PC è gestito o la virtualizzazione è disattivata, seguire la [guida Ubuntu per WSL](https://documentation.ubuntu.com/wsl/latest/howto/install-ubuntu-wsl2/) prima di riprovare. Non avviare tutto il Manager come amministratore.

La configurazione importa Ubuntu Base in una distribuzione dedicata chiamata `Revival-Manager`. Non riutilizza distribuzioni personali. La prima importazione richiede almeno 4 GiB liberi sul volume del profilo Windows. La compilazione richiede spazio ulteriore. Se si interrompe l’installazione dei pacchetti, rilanciare la configurazione. Se esiste già una distribuzione omonima non riconosciuta, fermarsi e verificarne la provenienza. Non eliminarla. Dopo la configurazione gli stessi percorsi guidati e JSON usano automaticamente WSL. Per le immagini private scegliere una cartella Windows accessibile al solo proprietario. Mantenere anche una copia protetta del vault e della chiave SSH cifrata. La preparazione dei file non scrive sulla chiavetta.

**English.** Enable hardware virtualization. [Microsoft’s WSL setup](https://learn.microsoft.com/windows/wsl/basic-commands) may require administrative consent and a reboot. Only run the enable step if needed. Run setup with network access after WSL is available. The equivalent CLI commands are

```powershell
revival-manager.exe environment
revival-manager.exe wsl enable --consent
# Restart if requested, then continue
revival-manager.exe wsl setup --consent
revival-manager.exe environment --mode standard
revival-manager.exe kit kit-example.json --trust-local-code --offline
```

Setup downloads [Ubuntu Base 24.04.5 amd64](https://cdimage.ubuntu.com/ubuntu-base/releases/24.04/release/) over HTTPS. The embedded [SHA-256](https://cdimage.ubuntu.com/ubuntu-base/releases/24.04/release/SHA256SUMS) is `e77b6f10c2590cef872b33ee9f635a0e3fd1f57fb074c0e52b5c7f56147a0c86`. Only after verification does it [import a dedicated distro](https://learn.microsoft.com/windows/wsl/use-custom-distro) into `%LOCALAPPDATA%\RevivalManager\WSL\system`. The WSL 2 registration path and local import record must match. Setup uses guest root for APT and account provisioning. Ubuntu package versions follow the signed Noble repositories at setup time. Retry setup after a package failure. An occupied location, unrecognized instance or wrong WSL version stops setup. No automatic removal, reset or conversion occurs.

The setup builds [Device Tree Compiler 1.7.2](https://www.kernel.org/pub/software/utils/dtc/dtc-1.7.2.tar.xz) under the unprivileged guest account after checking the [upstream digest](https://www.kernel.org/pub/software/utils/dtc/sha256sums.asc). The guest retains its system compiler. The kit needs the separate string representation when converting DTB to DTS. Ubuntu 24.04's dtc 1.7.0 joins these strings with an escaped NUL and fails the UART1 hardware profile check. If `KIT_DTC_STRING_LIST_REQUIRED` appears, rerun setup on Windows or put a compatible dtc on PATH on Linux. The preflight tests a small binary round trip without reading a device.

Each job uses the unprivileged Linux account `revival`, a private Linux filesystem directory and the same adapter modules shipped with the desktop. Windows paths stay on the host. The private process pipes carry the job, passphrase, encrypted vault and files. Only invoke reviewed kit code. Treat the guest as trusted local software. Standard and update work offline with local inputs. Developer mode follows the network policy above. Leave space on both volumes for the input copies, assembly and output staging. The guest verifies incoming digests. Windows checks output names, lengths, SHA-256 and the kit report before publishing the new directory. No USB forwarding or physical device access is needed. An interrupted guest may retain private working files under `/home/revival/.manager-*`. Protect the distribution and personal outputs.

## Reproduction and evidence

On Ubuntu 26.04.1 x86-64, Manager Python 3.12.14, kit Python 3.14.4, device-tree-compiler 1.7.2 and synthetic Dropbear identities, the following test passed with the two archives from the example. Run from the repository root.

```sh
REVIVAL_TEST_PREVIEW_2=/private/fixtures python -m pytest -q manager/tests/test_kit.py
```

All nine direct adapter cases passed, including a real preparation and signing cycle. The standalone kit and adapter produced the same platform, kernel release, partition offsets and sizes. The kernel SHA-256 matched exactly. Fresh UUIDs and GPT identifiers change image digests. Both paths passed kit readback and rescue audits. With the identical candidate, rollback, USB and keys, direct signing and Manager signing produced byte-identical release JSON, signature, SWU and checksums. The tagged standalone tests for assemble-usb, sign-update and preflight-nor also passed. No device, project keys, firmware checkout changes or production owner identities were involved. This evidence covers host orchestration only.


### WSL bridge checks

Run the same command with `manager/tests/kit/test_wsl.py` as the test path. The default tests simulate consent, installation, retry, an existing unrelated instance, digest failures, unsafe paths and truncated transfers. With the opt-in archives and Dropbear key generator on Linux, a separate real subprocess uses the same guest entry point, synthetic identities, USB assembly, automatic p1 extraction, signing and checked transfer to a directory with spaces and Unicode. Only the WSL executable and registration check are replaced in that test. The Ubuntu archive digest was also independently checked. The [dedicated Windows workflow](../../.github/workflows/manager-wsl.yml) runs the full guest test on demand and records a redacted report. It fails if WSL 2 cannot start.

### Hosted Windows evidence · 16 December 2026

[Run 49699901044](https://github.com/LoreXaI/Revival-OS/actions/runs/49699901044) reached kernel provisioning with Ubuntu's dtc 1.7.0. We reproduced the string-list failure using the same Noble compiler and the exact preview 2 tree. Changing only dtc to 1.7.2 restored the expected kernel digest. The release source and kernel check stayed unchanged.

[Run 49700564667](https://github.com/LoreXaI/Revival-OS/actions/runs/49700564667) passed in 3 minutes 57 seconds with Manager commit `9b1f9bdf4d0bcec68dba3f1915fe8015b7112bdb` on Windows Server 2025 image `20261213.340.1`, kernel `6.18.58.1-microsoft-standard-WSL2`, Python 3.12.3 and dtc 1.7.2. The workflow imported Ubuntu, installed dependencies, confirmed non-root execution and used verified preview 2 inputs at `d633b8b9388d798132407d3263877e02d12adcef`. With synthetic keys, the Manager read back 72 files after provisioning, USB assembly and rescue packaging, then 5 files after extracting the incumbent p1 and signing a candidate with the same owner vault. The checks covered layout, state identity, rollback and candidate digests. No physical media, NAS, application of the update, developer build or desktop interaction were tested by this job.
