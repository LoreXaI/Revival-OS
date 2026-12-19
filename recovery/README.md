# Installazione e recupero del QNAP TS-419P+

Scegli il percorso in base a ciò che si avvia. **Prima di qualsiasi intervento sulla flash NOR**, conserva sul PC copie verificate di dati, configurazione, USB e credenziali di recupero. Predisponi il ritorno a QTS, identifica il modello completo e isola i dischi dati a NAS spento. Un errore sulla NOR può impedire anche il soccorso.

| Situazione | Percorso | Risultato da verificare |
| --- | --- | --- |
| QTS funziona e vuoi preparare Revival | [Prima installazione](first-install/README.md) e [preflight NOR](nor-preflight/README.md) | Coppia kernel e RootFS1, USB associata, piano verificato offline |
| U-Boot avvia ancora kernel e RootFS1 Revival | [Soccorso in RAM](rescue/README.md) | Accesso amministrativo e verifica della USB |
| Revival funziona e vuoi cambiare versione | [Aggiornamento e rollback](../wiki/docs/flows/update-recovery.md) | Bundle firmato per quella installazione, rilettura di p1 e rientro dei servizi |
| Vuoi ripristinare QTS o la coppia Revival non parte | [Recovery QNAP](qnap-vendor/README.md) e [checksum](checksums/README.md) | Avvio di QTS a vassoi estratti, se risponde il recupero del loader |
| Anche il recupero QNAP è indisponibile | [Assistenza QNAP](https://service.qnap.com/) | Diagnosi hardware prima di altre operazioni |

## Cosa è stato verificato

- **Banco fisico storico.** Sul TS-419P+ il recupero vendor ha avviato QTS 4.0.1. La prima installazione è passata per kernel e RootFS1 in NOR, soccorso senza USB e poi sistema su USB. Due riletture successive alla programmazione della coppia RC11 concordano. Le [evidenze di prima installazione](first-install/README.md) distinguono i passaggi nel tempo.
- **Ripetizione fisica del recupero vendor.** Il NAS è tornato in QTS con USB e vassoi assenti. Il [rapporto sul recupero](qnap-vendor/README.md) distingue trasferimento, flash e avvio. Il [preflight](nor-preflight/README.md) permette di ripetere offline il confronto delle regioni.
- **1.91-rc1 r4.** La [r4](https://github.com/LoreXaI/Revival-OS/blob/v1.91-rc1-r4/docs/evidence/v1.91-rc1/storage-r4.md) riguarda la root USB. Il controllo dei legami con il soccorso del banco è documentato nella [scheda di recupero](rescue/README.md). La qualifica storica non si trasferisce a una coppia appena generata o a un altro NAS.

Il [kit](../kit/README.md) prepara i file. Il [controllo storico](scripts/zero-prefix-preflight.py) legge copie locali e produce un rapporto. Nessuno dei due automatizza la scrittura della NOR sul NAS. Conserva fuori da Git ISO, firmware, dump, rapporti per dispositivo, DTB personalizzati, chiavi e immagini predisposte per l’unità. Per la consultazione dalla wiki vedi [ritorno a QTS](../wiki/docs/flows/qnap-recovery.md).
