# Revival OS

**Documentazione ufficiale.** Consulta la [stabile 1.90](testing/v1.90.md), la [candidata 1.91 · LDMIA-U, CTR e MC-14](testing/laboratorio.md#opt-01), il [changelog dalla 1.90](https://github.com/LoreXaI/Revival-OS/blob/4734d020ddaf403c74d56a5a42178eb82eaf291a/wiki/docs/changelog.md), le [campagne sperimentali](testing/laboratorio.md) e il [registro dei rami e degli archivi](testing/consolidamento-02.md). Per le prossime qualifiche consulta le [opportunità di ottimizzazione](testing/opportunita.md). L’ultima anteprima sorgente pubblicata è la [1.91-rc1 r4](https://github.com/LoreXaI/Revival-OS/releases/tag/v1.91-rc1-r4).

Revival OS è un sistema operativo Linux per riportare in servizio il NAS QNAP TS-419P+. Il rilascio sorgente **1.90** usa il profilo TS-419P+ basato su Linux 6.12.119 e Buildroot 2025.02.20 per Kirkwood ARMv5. [Note del rilascio 1.90](https://github.com/LoreXaI/Revival-OS/blob/main/docs/releases/v1.90.md)

Il sistema integra un pannello di amministrazione, condivisioni Samba, NFS e SFTP, diagnostica RAID e SMART, controllo dello chassis e aggiornamenti firmati con recupero della versione precedente. Download Station gestisce BitTorrent. aMule e Revival Media sono installabili come pacchetti opzionali.

**[Manager 0.4.1 · anteprima](https://github.com/LoreXaI/Revival-OS/releases/tag/manager-v0.4.1)** · [Windows x64 · EXE](https://github.com/LoreXaI/Revival-OS/releases/download/manager-v0.4.1/RevivalManager-Setup.exe) · [Ubuntu 26.04 x64 · DEB](https://github.com/LoreXaI/Revival-OS/releases/download/manager-v0.4.1/revival-manager_0.4.1_amd64.deb) · [Sorgenti Manager · TAR.GZ](https://github.com/LoreXaI/Revival-OS/releases/download/manager-v0.4.1/revival_manager-0.4.1.tar.gz) · [Wheel Python](https://github.com/LoreXaI/Revival-OS/releases/download/manager-v0.4.1/revival_manager-0.4.1-py3-none-any.whl) · [SHA256SUMS](https://github.com/LoreXaI/Revival-OS/releases/download/manager-v0.4.1/SHA256SUMS)

[Manuale italiano · PDF](https://github.com/LoreXaI/Revival-OS/releases/download/manager-v0.4.1/Revival-OS-Manager-IT.pdf) · [English manual · PDF](https://github.com/LoreXaI/Revival-OS/releases/download/manager-v0.4.1/Revival-OS-Manager-EN.pdf) · [Wiki italiana 0.3.0 · ZIP di archivio](https://github.com/LoreXaI/Revival-OS/releases/download/manager-v0.3.0/Revival-OS-1.90-Manager-0.3.0-wiki-it.zip)

L’installer Windows è privo di firma Authenticode. Verifica la provenienza e confronta l’impronta del file con la voce corrispondente in SHA256SUMS. Per consultare la wiki offline, estrai lo ZIP e apri `index.html`.

[Code signing policy](https://github.com/LoreXaI/Revival-OS/blob/main/manager/docs/code-signing.md) · [Prove e compatibilità della 0.4.1](https://github.com/LoreXaI/Revival-OS/blob/main/manager/docs/candidate-0.4.md) · [Contribuire](https://github.com/LoreXaI/Revival-OS/blob/main/CONTRIBUTING.md) · [Segnalazioni di sicurezza](https://github.com/LoreXaI/Revival-OS/blob/main/SECURITY.md)

| Per iniziare | Dove leggere |
| --- | --- |
| Usare il programma desktop | [Revival OS Manager](flows/manager.md) |
| Verificare il risultato sul NAS fisico | [Aggiornamento RC25 → 1.90](testing/v1.90.md) |
| Partire da un NAS con QTS | [Prima installazione da QTS](flows/first-install.md) |
| Compilare e firmare le proprie immagini | [Kit di build e firma](testing/release.md#stato-del-kit-pubblico) |
| Capire come sono separati avvio, configurazione e dati | [Architettura](architecture/index.md) e [avvio e soccorso](architecture/boot-recovery.md) |
| Configurare una condivisione o verificare gli accessi | [Pubblicare una cartella](flows/share-folder.md) |
| Aggiornare una raccolta riutilizzando i file presenti | [Aggiornare una raccolta BitTorrent](flows/torrent-update.md) |
| Consultare lo stato di storage e ventola | [Diagnostica preventiva ed energia](domains/preventive-storage.md) e [ventola e standby](domains/thermal.md) |
| Verificare cosa è stato provato e misurato | [Evidenze RC25](testing/rc25.md) e [prestazioni misurate](testing/performance.md) |
| Contribuire alla documentazione | [Riferimenti](reference/index.md) e [generazione della wiki](generation/index.md) |

La [matrice dei collaudi](testing/index.md) documenta la copertura per ambiente del TS-419P+, comprese le configurazioni RAID aggiuntive e le verifiche di recupero. Le evidenze RC25 restano associate alle immagini storiche. La [preparazione del rilascio](testing/release.md) descrive la qualificazione necessaria per distribuire un’immagine installabile.
