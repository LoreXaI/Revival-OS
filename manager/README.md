# Revival OS Manager · 0.4.1 in anteprima

Il Manager 0.4.1 aggiunge la lettura delle attività NAS e mostra la priorità dichiarata durante la verifica di un pacchetto. [Compatibilità e prove della 0.4.1](docs/candidate-0.4.md).

[Code signing policy](docs/code-signing.md) · [Prove storiche della 0.3.0](docs/candidate-0.3.md) · [Contribuire](../CONTRIBUTING.md) · [Segnalazioni di sicurezza](../SECURITY.md)

**[Download 0.4.1](https://github.com/LoreXaI/Revival-OS/releases/tag/manager-v0.4.1)** · [Windows x64 · EXE](https://github.com/LoreXaI/Revival-OS/releases/download/manager-v0.4.1/RevivalManager-Setup.exe) · [Ubuntu 26.04 x64 · DEB](https://github.com/LoreXaI/Revival-OS/releases/download/manager-v0.4.1/revival-manager_0.4.1_amd64.deb) · [Sorgenti Manager · TAR.GZ](https://github.com/LoreXaI/Revival-OS/releases/download/manager-v0.4.1/revival_manager-0.4.1.tar.gz) · [Wheel Python](https://github.com/LoreXaI/Revival-OS/releases/download/manager-v0.4.1/revival_manager-0.4.1-py3-none-any.whl) · [SHA256SUMS](https://github.com/LoreXaI/Revival-OS/releases/download/manager-v0.4.1/SHA256SUMS)

[Manuale italiano · PDF](https://github.com/LoreXaI/Revival-OS/releases/download/manager-v0.4.1/Revival-OS-Manager-IT.pdf) · [English manual · PDF](https://github.com/LoreXaI/Revival-OS/releases/download/manager-v0.4.1/Revival-OS-Manager-EN.pdf) · [Wiki italiana 0.3.0 · ZIP](https://github.com/LoreXaI/Revival-OS/releases/download/manager-v0.3.0/Revival-OS-1.90-Manager-0.3.0-wiki-it.zip)

Anteprima desktop per Windows e Ubuntu x86-64. [English](#quick-start) · [Prove precedenti della 0.2.0](docs/acceptance.md) · [Kit](docs/kit.md) · [Catalogo](docs/adr/catalog.md) · [Supporti](docs/adr/storage.md)

![Panoramica](docs/screenshots/hardware.png)

## Inizia qui

Verifica l’origine del download e confronta l’impronta SHA-256 del file con la voce corrispondente in SHA256SUMS. Prima di installare la 0.4.1, conferma l’impronta del pacchetto attraverso un canale indipendente e attendibile. Questa versione incorpora la radice pubblica TUF. La 0.3.0 conserva il proprio modello di verifica anche dopo la pubblicazione del catalogo.

**Windows** · Il setup per utente include Python e Qt ed è privo di firma Authenticode. Per assemblare apri **Impostazioni → Controlla ambiente**. Se necessario autorizza **Attiva WSL 2**, riavvia e scegli **Configura Linux** con un nuovo consenso. [Installazione Windows](docs/windows.md) · [Ambiente WSL](docs/kit.md#windows-x86-64--wsl-2)

**Ubuntu** · Apri il file .deb con il gestore software, includi i pacchetti consigliati e avvia **Revival OS Manager** dal menu applicazioni. Il sistema gestisce Qt e Python. Per altre distribuzioni è disponibile il wheel Python 3.12+. Il kit richiede un ambiente Linux. Sorgenti e kit restano separati dal programma.

## Scaricare una versione

In **Aggiornamenti** seleziona il prodotto e premi **Cerca versioni**. **Stabili** esclude le anteprime. **Ultima pubblicata** include le anteprime e restituisce una sola versione. **Sperimentali** mostra le anteprime, compreso il Manager 0.4.1. **Archivio** comprende entrambi i canali.

Per i sorgenti della 1.90 scegli **Revival OS → Stabili → v1.90** e premi **Scarica e verifica**. Per i sorgenti sperimentali scegli **Revival OS → Sperimentali → v1.91-rc1-r2**. Il catalogo TUF autorizza la prima RC e la r2. L’anteprima sorgente [1.91-rc1 r4](https://github.com/LoreXaI/Revival-OS/releases/tag/v1.91-rc1-r4) si scarica da GitHub con le sue impronte. Per distinguere le revisioni che espongono la stessa etichetta sul NAS confronta la ricevuta della root installata. Il catalogo autorizza la preparazione dei sorgenti senza offrire un aggiornamento automatico. Il Manager verifica i file con le impronte SHA-256 già incluse nell’applicazione. Per RC25 e Manager puoi consultare le [release su GitHub](https://github.com/LoreXaI/Revival-OS/releases). L’esportazione verificata per questi prodotti è disabilitata.

Prima di passare a **Offline**, sincronizza il catalogo e scarica i file. Usa **Leggi cache** finché i metadati restano validi. Se scadono, ricollegati e ripeti la sincronizzazione. Le operazioni locali indipendenti e i supporti di recupero già preparati restano disponibili. Un PC offline apprende eventuali ritiri solo alla sincronizzazione successiva.

![Canali e file di una release](docs/screenshots/catalog.png)

## Preparare file sul PC

**La scheda hardware riporta il [collaudo RC25 → 1.90](../docs/evidence/v1.90/README.md)**. La release 1.90 distribuisce sorgenti e strumenti. L’esempio guidato usa il kit generico della preview 2. [Differenze tra le versioni](docs/firmware-1.90.md)

1. In **Aggiungi NAS** scegli **Cerca in rete**. Il Manager raccoglie gli annunci Bonjour dei servizi di condivisione e dei dispositivi, inclusi nomi QNAP o Revival su HTTP e HTTPS. Un nome è un indizio. Confronta il MAC sull’etichetta con l’elenco dei dispositivi collegati al router. Se il NAS non appare, inserisci l’IPv4 privata. Leggi il modello completo sul telaio, incluso il suffisso +, e verifica sistema e versione nel pannello del NAS. Il salvataggio è locale. Puoi preparare file anche senza rete.
2. In **Build e firma** scegli **Prima installazione** oppure **Aggiornamento**. Sul PC predisposto premi **Usa copia locale** per il kit di prova reale della preview 2. In alternativa seleziona la cartella contenente kit.json e i due archivi. Usa esclusivamente materiale locale di cui conosci la provenienza. Il kit esegue codice con i tuoi permessi e ha accesso temporaneo alle chiavi. Le impronte verificano la corrispondenza con il descrittore scelto.
3. Per la prima immagine, assegna un nome breve e stabile al NAS. Verifica pannello e MAC delle due porte, in ordine fisico. Seleziona A125 solo per la scheda QU43 v1.3 confermata. Collega una USB al PC, premi **Rileva USB** e confronta modello, capacità e seriale. La scelta determina la dimensione del file. La GUI non scrive sul dispositivo. In alternativa puoi indicare la capacità esatta in byte. Per una prova esclusivamente su file usa 536870912 byte.
4. Per aggiornare, scegli la copia offline completa della USB in servizio. Il kit legge la tabella delle partizioni, ricava la root per il rollback e confronta le chiavi. Occorrono il nome originale, il vault e la passphrase. Nessuna nuova identità è ammessa per l’aggiornamento.
5. Solo per la prima installazione puoi richiedere nuove chiavi. Mantieni copie protette di `device.vault`, della chiave SSH privata `administrator`, del nome scelto e della passphrase. Conserva la passphrase separatamente. Scegli una destinazione privata con spazio sufficiente. Apri **l’ultima cartella** per trovare il rapporto in `output/report.json`, l’immagine in `output/usb/usb.img` e la coppia in `output/rescue/`, oppure il bundle in `output/signed/system-update.swu`. In caso di errore controlla le chiavi eventualmente create prima di ricominciare.
6. Per un aggiornamento Revival già avviabile segui [il percorso della dashboard](../wiki/docs/flows/update-recovery.md). Non caricare il bundle in QTS. Prima installazione persistente, soccorso e recupero QNAP sono guidati. I dati SATA richiedono un backup indipendente. In **Ripristino** puoi anche creare una copia verificata di un file immagine esistente.
7. Per provare la verifica con dati separati dal catalogo ufficiale seleziona **Catalogo di prova** e **Includi preview**. Verifica e scarica prima di usare **Offline**. La fixture contiene testo sintetico. In **Registro attività** controlla l’anteprima JSON prima di esportare la diagnostica.

[Build e firma](docs/screenshots/prepare.png) · [Identificazione](docs/screenshots/inventory.png) · [Installazione](docs/screenshots/install.png) · [Ripristino](docs/screenshots/recovery.png) · [Aiuto](docs/screenshots/help.png)

## Amministrare un NAS con Revival

Le operazioni remote sono state provate su un server HTTPS locale con certificati temporanei. L’[aggiornamento fisico alla 1.90](../docs/evidence/v1.90/README.md) ha usato il percorso residente. Per usare il Manager collega solo un TS-419P+ autorizzato con **Revival** già attivo, disattiva **Offline** e **Catalogo di prova** e confronta l’indirizzo. Seleziona il certificato pubblico PEM della dashboard dopo aver verificato l’impronta con una fonte indipendente e attendibile. Non selezionare la chiave privata.

- In **Aggiornamenti**, usa **Leggi stato**. **Invia per verifica** trasferisce sul NAS il bundle di sistema firmato per quel dispositivo. Lo stato `ready` indica che la verifica è terminata. Controlla gli impedimenti nella dashboard, da cui puoi autorizzare il riavvio in manutenzione. Dopo il riavvio verifica versione e servizi.
- In **Pacchetti**, **Invia per verifica** trasferisce il pacchetto applicativo di massimo 8 MiB. Controlla nome, versione, ABI e SHA-256. Salva i dati e ferma il servizio. **Installa pacchetto** richiede una nuova autenticazione e conferma. Dopo l’installazione verifica servizio e dati nella dashboard.
- Con la **0.4.1**, apri **Pacchetti → Leggi attività NAS** dopo aver scelto il certificato e confermato indirizzo e credenziali. Puoi lasciare vuoto il campo del pacchetto. La lettura mostra lo stato delle manutenzioni e, se disponibile, un campione recente del carico. Per cambiare la pianificazione apri **Manutenzione storage** nella dashboard. Nella verifica del pacchetto, la priorità dichiarata dal servizio o dallo scanner descrive la richiesta convalidata dal NAS. La priorità effettiva dipende dal processo avviato.

Se la connessione si interrompe, controlla lo stato residente prima di riprovare. [Procedura e limiti delle prove](docs/candidate-0.3.md)

![Verifica di un pacchetto con inventario dimostrativo](docs/screenshots/resident.png)

## Quick start

In **Manager 0.4.1**, **Packages → Read NAS activity** takes a single authenticated snapshot with no package upload. Check maintenance jobs, verified results and recent load where available. To change the schedule, use the NAS dashboard. Package verification displays the service and scanner priorities declared by the package when the NAS reports them. These declarations describe requested behavior. Confirm the effective priority on the running NAS.

[Windows x64 setup](https://github.com/LoreXaI/Revival-OS/releases/download/manager-v0.4.1/RevivalManager-Setup.exe) includes Python and Qt. It is unsigned. See [Windows setup](docs/windows.md) for verification. On Ubuntu [install the amd64 package](https://github.com/LoreXaI/Revival-OS/releases/download/manager-v0.4.1/revival-manager_0.4.1_amd64.deb) with recommended dependencies. Confirm the installer digest through an independent trusted channel before first use.

Launch **Revival OS Manager**. In **Updates**, select **Revival OS → Stable** for v1.90. Manager 0.4.1 includes the public TUF trust root. For the second preview, select `v1.91-rc1-r2` in the experimental channel. Targets 3 authorizes the rc1 and r2 source previews. Manager retains the built-in checksums for v1.90. Download the [r4 source preview](https://github.com/LoreXaI/Revival-OS/releases/tag/v1.91-rc1-r4) directly from GitHub. RC25 and Manager releases remain available directly on GitHub outside verified export. Sync and download before switching to offline mode. If metadata expires, reconnect and refresh.

[Hardware profile](docs/screenshots/hardware-en.png) shows the dated firmware qualification. The generic example kit belongs to preview 2. Version 1.90 ships source and tools. In **Add NAS**, browse Bonjour announcements or enter the private IPv4 from the router. Match the MAC and full model on the physical label. This stores an unverified local record. Network discovery does not log in. The PC can work offline.

In **Build and signing**, choose first installation or update. Select a trusted local folder with kit.json and both matching archives. The local kit runs with your permissions and temporary access to owner keys. For a first installation, enter a stable device name, verified panel and MAC addresses in physical port order. Use **Find USB** and check model, size and serial. The GUI uses the capacity to create a file only. Choose new keys only for an initial installation. Keep the encrypted administrator key, vault, device name and separate passphrase backup safe.

For updates, supply a full offline USB image and the existing owner vault. The adapter extracts the rollback root and checks the enrolled identity. Open the last folder for the report and signed bundle.

**Connecting to Revival.** Select the correct NAS running Revival, disable Offline and Test catalog, and supply its public HTTPS certificate in PEM format. Check the fingerprint independently before entering credentials. In **Updates**, check status and send the signed system bundle for verification. The NAS dashboard controls the maintenance reboot and post-boot checks. In **Packages**, review the application identity, version, ABI and digest. Back up the data and stop the service before authenticating and confirming installation separately. These remote operations were tested with a local HTTPS server. Check the dashboard before retrying an interrupted operation.

Never upload a Revival bundle to QTS. Keep independent SATA backups. Recovery supports local file backup and verification. To exercise synthetic data, enable both test catalog and previews. Windows Server 2025 tests covered assembly and signing in an imported WSL 2 guest and I/O on a temporary VHDX. Enabling WSL on a PC that requires a restart and writing to physical USB media still need separate tests.

## Development

From this directory, in Python 3.12+ on Linux or Windows, install and test with

```sh
python -m pip install -e ".[dev]"
python -m pytest -q
revival-manager plan install
revival-manager catalog --demo --preview --download
python tools/freeze.py
```

For the native Ubuntu package run `tools/deb.sh` with the project environment active. It packages project sources and the pinned TUF and jsonschema Python sources. Freezing is only needed for a standalone development build or the Windows installer. On Windows compile `tools/windows.iss` with Inno Setup 6 after freezing. The separate Manager workflow builds unsigned candidates. No release publication is configured. To reproduce the local release folder on a trusted checkout, create dist/local-releases then run

```sh
python tools/stage_local.py v1.0-rc25-preview.2 docs/kit-example.json /path/to/assets dist/local-releases/preview-2 --repository ..
```

Optional Ubuntu helper `tools/local_linux.sh /path/to/apt-packages` checks the five named debs against the local APT index and extracts them next to the development launcher. Use a private, trusted directory with exactly one matching version per package. This local layout is excluded from distribution. The Debian package relies on the OS package manager.

Use `revival-manager --help` for JSON CLI operations. Keep image paths and inventory output private. `revival-manager diff old.json new.json` compares per-check dependencies. `python tools/audit_release.py TAG --repo ..` compares the recorded firmware baseline with an exact Git revision. Review unclassified changes too. See [0.3.0 test results](docs/candidate-0.3.md).

## Manuali PDF

[Manuale italiano · PDF](https://github.com/LoreXaI/Revival-OS/releases/download/manager-v0.4.1/Revival-OS-Manager-IT.pdf) · [English manual · PDF](https://github.com/LoreXaI/Revival-OS/releases/download/manager-v0.4.1/Revival-OS-Manager-EN.pdf)

I manuali del ramo di sviluppo [in italiano](docs/Revival-OS-Manager-IT.pdf) e [in inglese](docs/Revival-OS-Manager-EN.pdf) descrivono anche **Attività NAS** e le priorità dichiarate. Per rigenerarli esegui `python tools/manual.py` da questa cartella su Linux con ReportLab e i font Noto Sans installati. Le schermate sono in [docs/screenshots](docs/screenshots).
