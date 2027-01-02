# Revival OS

[E256-M16 · Decisione e misure fisiche](testing/grow-phy-01.md) · [GROW512 · Qualifica di efficienza](testing/grow512-191.md) · [Scheda di osservazione](flows/grow512.md)

[SMART-FINAL-01 · RC2, termica e turno SMART completato](testing/smart-final-01.md)

**candidate/1.91 · RC2** · [Inventario SMART-CORE, SMART-ADMIN e OPT-04](testing/smart-01.md) · [Wiki consolidata su main](https://github.com/LoreXaI/Revival-OS/tree/main/wiki/docs)

[1.91 · Composizione H3 e ripresa delle prove](testing/h3-191.md)

[Dashboard 1.91 e verifica delle baie](testing/console-191.md) · integrata nei sorgenti dopo la composizione 96

**1.91 sul TS-419P+ · H3 e p1 RC2 `67d1d758`.** [Registro dei blocchi difettosi](testing/raid1-bbl-02.md) · [Changelog](changelog.md) · [Integrità RAID1 e LCD](testing/raid1-bbl-01.md) · [Porte eSATA da qualificare](testing/sata-01-r.md#scheda) · [Base LDMIA-U](testing/raid1-191.md) · [CTR e MC-14](testing/opt-01.md) · [Storico P4](testing/p4.md)

**Candidata 1.91 · Download Station.** [Aggiungere un magnet](flows/torrent-update.md) · [Avvio automatico e prove sul NAS](testing/rtorrent.md) · [Dischi e volumi nella dashboard](domains/dashboard.md#dischi-e-volumi)

**SYS-01 · Protezione storage.** [Consegna dei campioni, contesa e ripresa](testing/sys-01-functional.md) documenta la correzione integrata nella candidata 1.91, le prove di guasto in laboratorio e la verifica sul NAS. La politica termica resta invariata.

**Candidata 1.91 · Concessioni Samba per account.** La pagina Utenti e gruppi distingue la concessione della condivisione principale dalla regola individuale salvata. La correzione è stata verificata sul TS-419P+. [Risultati, procedura e limiti](testing/accounts.md).

**Aree private SMB sul RAID1 esistente.** La candidata include la gestione per gruppi Linux, da attivare esplicitamente. Sul TS-419P+ sono state verificate scrittura cifrata, sola lettura e revoca a sessione aperta. [Prove, limiti e ritorno](testing/private-areas.md).

**Base candidata 1.91 r5.** Per il profilo di avvio, il ritorno a S0 e la qualifica sul TS-419P+ consulta [Samba S1](testing/samba-s1.md). Per la documentazione consolidata consulta la [wiki ufficiale su main](https://github.com/LoreXaI/Revival-OS/blob/main/wiki/docs/index.md).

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
