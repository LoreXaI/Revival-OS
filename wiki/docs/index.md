# Revival OS

Revival OS è un sistema operativo Linux per riportare in servizio il NAS QNAP TS-419P+. La base documentata qui è **1.0-rc25**, con Linux 6.12.119 e Buildroot 2025.02.20 per Kirkwood ARMv5.

Il sistema integra un pannello di amministrazione, condivisioni Samba, NFS e SFTP, diagnostica RAID e SMART, controllo dello chassis e aggiornamenti firmati con recupero della versione precedente. Download Station gestisce BitTorrent. aMule e Revival Media sono installabili come pacchetti opzionali.

| Per iniziare | Dove leggere |
| --- | --- |
| Partire da un NAS con QTS | [Prima installazione da QTS](flows/first-install.md) |
| Compilare e firmare le proprie immagini | [Kit di build e firma](testing/release.md#stato-del-kit-pubblico) |
| Capire come sono separati avvio, configurazione e dati | [Architettura](architecture/index.md) e [avvio e soccorso](architecture/boot-recovery.md) |
| Configurare una condivisione o verificare gli accessi | [Pubblicare una cartella](flows/share-folder.md) |
| Aggiornare una raccolta riutilizzando i file presenti | [Aggiornare una raccolta BitTorrent](flows/torrent-update.md) |
| Consultare lo stato di storage e ventola | [Diagnostica preventiva ed energia](domains/preventive-storage.md) e [ventola e standby](domains/thermal.md) |
| Verificare cosa è stato provato e misurato | [Evidenze RC25](testing/rc25.md) e [prestazioni misurate](testing/performance.md) |
| Contribuire alla documentazione | [Riferimenti](reference/index.md) e [generazione della wiki](generation/index.md) |

Il TS-419P+ è il dispositivo qualificato. Le operazioni su configurazioni RAID aggiuntive e le verifiche di recupero hanno copertura specifica per ambiente, indicata nella [matrice dei collaudi](testing/index.md). La RC25 documentata qui è una base sorgente. La [preparazione del rilascio](testing/release.md) descrive i passi ancora necessari per distribuire un'immagine installabile.
