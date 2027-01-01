# Revival OS

**[RAID1-READ-03B · Quanto costa anticipare il marcatore?](testing/raid1-read-03b.md)** · NATIVE512, BOUNDED e previsione della continuità.

**[RAID1-READ-03 · Quanto dura la crescita?](testing/raid1-read-03.md)** · GROW512 e ADAPTIVE fra letture lunghe, tagli e servizi.

**[SIM-09 · Quali prove fare su DIAG v3?](testing/sim09.md)** · Fondo H3 e selezione delle prove TX, RA e RX.

**[Kirkwood 1.91 · Tempi H3](testing/h3-timing.md)** · Sonde Ethernet, supervisore C e letture RAID1.

**[SCHED-00 · Quando avanza il check?](testing/sched00.md)** · Candidata 1.91 e riscontri nel guest ARM926.

**ETH-06 · Turno 95 chiuso.** [Confronti e risultati inconclusivi](testing/eth06-f6.md#quali-patch-superano-il-confronto-applicativo) · [Esiti fisici e patrimonio del laboratorio](testing/eth06.md)

**Ethernet del TS-419P+** · [22 flussi TCP sulle due Gigabit](testing/eth06.md#misure-tcp-per-porta-e-direzione) · [Copia SMB su RAID1](testing/eth06.md#copia-lunga-dal-raid-fisico-al-client-linux) · [Prove con i servizi in ARM926](testing/eth06.md#servizi-su-due-interfacce-emulati-in-arm926)

**Laboratorio Kirkwood · r5.** [Copertura dei 38 obiettivi ETH-06](testing/eth06-coverage.md) · [Quiete con la correzione storage](testing/eth06.md#quiete-fisica-del-solo-fix-e-costo-delle-chiamate) · [Risveglio SATA-02](testing/eth06.md#risveglio-attraverso-uno-stato-ata-incerto) · [GET escluso e verifica successiva](testing/eth06.md#guardiano-c-su-h3-e-finestra-sotto-carico).

**[SIM-07](testing/sim07.md)** · Continuità di Samba e avanzamento dei servizi concorrenti su un core.

**Simulazione offline.** Parti dal [modello Kirkwood](testing/kirkwood-sim.md) e usa [QK-01](testing/qk01.md) per seguire Linux MD, SMB e NFS dal guest ARM926 ai modelli SATA ed Ethernet. Per la documentazione consolidata consulta la [wiki ufficiale su main](https://github.com/LoreXaI/Revival-OS/blob/main/wiki/docs/index.md).

Revival OS è un sistema operativo Linux per riportare in servizio il NAS QNAP TS-419P+. Il rilascio sorgente **1.90** usa il profilo TS-419P+ basato su Linux 6.12.119 e Buildroot 2025.02.20 per Kirkwood ARMv5. [Note del rilascio 1.90](https://github.com/LoreXaI/Revival-OS/blob/main/docs/releases/v1.90.md)

Il sistema integra un pannello di amministrazione, condivisioni Samba, NFS e SFTP, diagnostica RAID e SMART, controllo dello chassis e aggiornamenti firmati con recupero della versione precedente. Download Station gestisce BitTorrent. aMule e Revival Media sono installabili come pacchetti opzionali.

**[Manager 0.3.0 · anteprima](https://github.com/LoreXaI/Revival-OS/releases/tag/manager-v0.3.0)** · [Windows x64 · EXE](https://github.com/LoreXaI/Revival-OS/releases/download/manager-v0.3.0/RevivalManager-Setup.exe) · [Ubuntu 26.04 x64 · DEB](https://github.com/LoreXaI/Revival-OS/releases/download/manager-v0.3.0/revival-manager_0.3.0_amd64.deb) · [Sorgenti Manager · TAR.GZ](https://github.com/LoreXaI/Revival-OS/releases/download/manager-v0.3.0/revival_manager-0.3.0.tar.gz) · [Wheel Python](https://github.com/LoreXaI/Revival-OS/releases/download/manager-v0.3.0/revival_manager-0.3.0-py3-none-any.whl) · [SHA256SUMS](https://github.com/LoreXaI/Revival-OS/releases/download/manager-v0.3.0/SHA256SUMS)

[Manuale italiano · PDF](https://github.com/LoreXaI/Revival-OS/releases/download/manager-v0.3.0/Revival-OS-Manager-IT.pdf) · [English manual · PDF](https://github.com/LoreXaI/Revival-OS/releases/download/manager-v0.3.0/Revival-OS-Manager-EN.pdf) · [Wiki italiana · ZIP](https://github.com/LoreXaI/Revival-OS/releases/download/manager-v0.3.0/Revival-OS-1.90-Manager-0.3.0-wiki-it.zip)

L’installer Windows è privo di firma Authenticode. Verifica la provenienza e confronta l’impronta del file con la voce corrispondente in SHA256SUMS. Per consultare la wiki offline, estrai lo ZIP e apri `index.html`.

[Code signing policy](https://github.com/LoreXaI/Revival-OS/blob/main/manager/docs/code-signing.md) · [Prove della 0.3.0](https://github.com/LoreXaI/Revival-OS/blob/main/manager/docs/candidate-0.3.md) · [Contribuire](https://github.com/LoreXaI/Revival-OS/blob/main/CONTRIBUTING.md) · [Segnalazioni di sicurezza](https://github.com/LoreXaI/Revival-OS/blob/main/SECURITY.md)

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
