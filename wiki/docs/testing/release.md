# Preparare un rilascio

Il [passaggio da RC25 a 1.90](v1.90.md) è qualificato sul NAS fisico. Il [Manager](../flows/manager.md) è distribuito separatamente. La qualifica dell’aggiornamento non rende intercambiabili i kit.

Parti da un tag del sorgente e registra profilo Buildroot, toolchain, kernel, overlay e versioni delle applicazioni. Conserva uno SHA-256 per ogni artefatto e associa ogni esito al file provato. Gli hash storici della RC25 identificano gli artefatti di laboratorio. [Procedura di rilascio](https://github.com/LoreXaI/Revival-OS/blob/main/docs/releasing.md) · [Digest della RC25](https://github.com/LoreXaI/Revival-OS/blob/main/docs/evidence/v1.0-rc25/reference-digests.json)

## Stato del kit pubblico

La prerelease LCD Net per TS‑419P+ offre un template generico aggiornato con il recupero RAID, gli input di avvio e i sorgenti corrispondenti. L’utente prepara l’immagine USB e il soccorso con le proprie chiavi. Le note indicano le prove locali superate e il percorso fisico ancora da verificare. [Scarica il kit](https://github.com/LoreXaI/Revival-OS/releases/tag/v1.0-rc25-preview.2) · [Procedura di preparazione e firma](https://github.com/LoreXaI/Revival-OS/blob/main/docs/releases/v1.0-rc25-preview.2.md)

Il ramo `main` contiene gli strumenti e i comandi per compilare la base servizi TS-419P+, preparare la USB con partizioni `p1` e `p2`, assemblare la coppia kernel e RootFS1 e firmare un aggiornamento con le proprie chiavi. Le immagini con il provisioning del dispositivo si preparano e si conservano localmente. [Istruzioni del kit](https://github.com/LoreXaI/Revival-OS/blob/main/kit/README.md)

Sono passati la build Buildroot da zero, la verifica della USB per rilettura e il controllo del bundle con SWUpdate ARM. L'aggiornamento e il rollback in QEMU ARM926 sono stati provati con una fixture separata, incluso il ripristino dopo un'interruzione simulata su `p1`. [Prove del kit](https://github.com/LoreXaI/Revival-OS/blob/main/kit/README.md#qualification-and-distribution)

La pubblicazione del firmware installabile resta sospesa fino al collaudo delle immagini esatte sul TS-419P+, dalla configurazione QTS di partenza fino al recupero. Prima di distribuire i binari va completata anche la verifica delle licenze prevista qui sotto. [Percorso di prima installazione](../flows/first-install.md) · [Matrice di qualificazione del firmware](https://github.com/LoreXaI/Revival-OS/blob/main/docs/firmware-release-plan.md) · [Criteri di pubblicazione](https://github.com/LoreXaI/Revival-OS/blob/main/docs/releasing.md#publishing-installable-firmware)

## Perimetro delle prove

| Tipo di pubblicazione | Contenuto e lavoro necessario |
| --- | --- |
| Snapshot sorgente RC25 | README, wiki, sorgenti, patch, licenze e prove pubblicate nel tag `v1.0-rc25`. Il ramo principale include anche gli strumenti di build, assemblaggio e firma. [Kit di build e firma](https://github.com/LoreXaI/Revival-OS/blob/main/kit/README.md) |
| Rilascio sorgente 1.90 | Il tag `v1.90` identifica il sorgente e gli strumenti di build e firma della 1.90. Le immagini fisiche RC25 e il kit binario preview conservano la propria versione e le rispettive evidenze. [Note 1.90](https://github.com/LoreXaI/Revival-OS/blob/main/docs/releases/v1.90.md) |
| Aggiornamento per il NAS di collaudo | I bundle firmati RC25 e [1.90](v1.90.md) sono stati installati e verificati su quel TS-419P+ nei rispettivi cicli. Le immagini esatte di aggiornamento e rollback sono state provate in ARM926. [Evidenze RC25](rc25.md#immagine-finale-e-aggiornamento-amule) |
| Aggiornamento per altri NAS già su Revival | Riutilizzare i componenti qualificati quando applicabili, assemblare la root con il provisioning previsto e firmare un bundle che corrisponda al supporto, alla root di partenza e al rollback del destinatario. Verificare licenze e artefatti destinati alla distribuzione. |
| Prima installazione da QTS | Preparare kernel e RootFS1, root USB e provisioning con gli strumenti pubblici. Qualificare le immagini generate e il ripristino a partire dalla configurazione QTS dichiarata. [Tappe e prerequisiti](../flows/first-install.md) |

## Build e preparazione delle immagini

La build pubblica dei servizi fissa Buildroot 2025.02.20 e Linux 6.12.119. Da un host Linux, con le dipendenze Buildroot presenti, esegui il profilo dalla radice del repository.

```sh
sh buildroot/phase5/build-services.sh "$PWD/out/services" ts419
```

Il profilo `ts419` produce kernel, DTB e root CPIO. Il profilo `qemu` prepara l'ambiente ARM926 per le prove. La root di produzione aggiunge gli overlay e i componenti previsti dal manifesto di build. Il builder della root ext4 accetta `- -` come argomenti per le chiavi SSH e lascia l'immagine senza credenziali SSH registrate. [Build di sistema](https://github.com/LoreXaI/Revival-OS/blob/main/buildroot/README.md) · [Builder della root ext4](https://github.com/LoreXaI/Revival-OS/blob/main/buildroot/full-system/build-ext4-root.sh)

Assembla le immagini di distribuzione da input privi di provisioning. Controlla il contenuto del filesystem finale e includi soltanto gli ancoraggi di fiducia della release. Le chiavi host e l'abilitazione dell'accesso amministrativo appartengono al provisioning del singolo dispositivo. La candidata RC25 e la sua root di rollback contengono la chiave privata SSH dell'host di collaudo e la chiave pubblica autorizzata per l'amministrazione. Il manifest firmato vincola l'aggiornamento anche al layout e alle identità del supporto USB e al digest della root di partenza. Questi artefatti vanno custoditi con il dispositivo. Una variante per altri NAS può riusare i componenti qualificati e richiede di riassemblare, firmare e verificare le immagini del destinatario. [Requisiti per la distribuzione](https://github.com/LoreXaI/Revival-OS/blob/main/docs/releasing.md) · [Controlli del writer](https://github.com/LoreXaI/Revival-OS/blob/main/buildroot/full-system/usb-release-rescue.c)

## Aggiornamento e rollback

1. Verifica firma e SHA-256 del bundle e delle immagini che contiene. Conserva la versione e le impronte della candidata e della root di rollback. [Preparazione dei bundle](https://github.com/LoreXaI/Revival-OS/blob/main/buildroot/full-system/swupdate/README.md)
2. Esegui aggiornamento e rollback con le immagini esatte in ARM926 e i dischi di prova. Il test del soccorso verifica l'avvio, la rilettura di p1 e l'identità di p2 e GPT. Le prove con input sintetici coprono anche interruzioni e rifiuti prima della scrittura. [Fixture ARM926 del soccorso](https://github.com/LoreXaI/Revival-OS/blob/main/buildroot/full-system/test-usb-release-rescue-qemu.py)
3. Esegui Firefox sugli asset estratti dalla root finale e prova le API con i servizi installati in QEMU. La qualifica sul dispositivo registra separatamente il digest della root avviata, lo stato storage e i servizi tornati operativi. [Collaudi della RC25](rc25.md) · [Test degli asset Firefox](https://github.com/LoreXaI/Revival-OS/blob/main/ui/phase4/test-settings.py)

Il rollback del sistema usa una root precedente. I pacchetti applicativi, incluso aMule 3.2.7, hanno una propria verifica di installazione, ritorno di versione e conservazione dei dati. [Note di rilascio RC25](https://github.com/LoreXaI/Revival-OS/blob/main/docs/releases/v1.0-rc25.md) · [Fixture del ciclo dei pacchetti](https://github.com/LoreXaI/Revival-OS/blob/main/buildroot/full-system/apps/test-app-manager.py)

## Sorgenti e licenze per la pubblicazione

Dopo aver configurato o compilato il profilo dei servizi TS-419P+, esegui `legal-info` dalla radice del repository.

```sh
make -C "$PWD/out/services/buildroot-2025.02.20" \
  O="$PWD/out/services/services_ts419-build" \
  BR2_EXTERNAL="$PWD/buildroot" \
  BR2_DL_DIR="${REVIVAL_DL_DIR:-$PWD/out/services/dl}" legal-info
```

Controlla il README generato, i manifest di host e target e gli avvisi. Conserva sorgenti esatti, configurazioni, patch, script di build e avvisi di licenza. La ricetta di telemetria raccoglie la licenza GPL del repository. Raccogli anche i sorgenti e gli avvisi del runtime Bootlin, Buildroot stesso, gli overlay e le app compilate separatamente. Verifica il materiale rispetto al contenuto effettivo della release e pubblica il sorgente corrispondente applicabile insieme ai binari. [Procedura `legal-info`](https://github.com/LoreXaI/Revival-OS/blob/main/docs/releasing.md#buildroot-legal-information) · [Avvisi sui componenti](https://github.com/LoreXaI/Revival-OS/blob/main/THIRD_PARTY_NOTICES.md)

Il riferimento RC25 usa SWUpdate 2024.12.1 collegato a OpenSSL 3.5.9. Per la candidata pubblica si qualifica SWUpdate 2026.12, che dichiara l’eccezione OpenSSL nei termini del suo tag. Il registro RC25 descrive la qualifica tecnica dell’aggiornamento di riferimento. [Revisione della distribuzione binaria](https://github.com/LoreXaI/Revival-OS/blob/main/THIRD_PARTY_NOTICES.md#binary-distribution-review) · [Evidenze RC25](https://github.com/LoreXaI/Revival-OS/blob/main/docs/evidence/v1.0-rc25/README.md)
