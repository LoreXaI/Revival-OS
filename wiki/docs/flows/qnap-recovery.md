# Tornare a QTS sul TS-419P+

Il recupero QNAP serve quando vuoi tornare al firmware originale o la coppia kernel e RootFS1 è indisponibile. Richiede che il loader risponda ancora alla modalità di recupero. Se manca soltanto la USB Revival, prova prima il [soccorso in RAM con accensione ordinaria](update-recovery.md#scegliere-il-percorso-di-recupero).

## Preparare il PC e i backup

1. Controlla che l’etichetta riporti **TS-419P+**. Verifica le copie di dati, configurazione, identità e USB e annota l’ordine dei vassoi.
2. Segui la [guida ufficiale QNAP per i NAS ARM legacy](https://www.qnap.com/en/how-to/faq/article/nas-recovery-guide-for-legacy-arm-based-nas). Scarica il [Live CD 20130730 per la famiglia TS-x19](https://eu1.qnap.com/Storage/tsd/live_cd/live-cd-20130730.iso) sul PC separato.
3. Confronta la SHA-256 della ISO con `7b1cbe7d6622d02d1a593b79dd545ab68da4bded05c6f69732e0ba890fb22def`. Se differisce, fermati e verifica la provenienza del file. La [scheda dei checksum](https://github.com/LoreXaI/Revival-OS/blob/main/recovery/checksums/README.md) include anche l’estrazione senza montaggio del file interno per il modello.

## Recuperare il firmware

Avvia sul PC il Live CD o la macchina virtuale descritta da QNAP. A NAS spento estrai i vassoi e scollega la USB Revival. Collega il PC direttamente tramite Ethernet. Per attivare il recupero tieni premuti Reset e Power all’accensione fino ai due segnali brevi, poi rilasciali. Lascia alimentazione e rete collegate durante il trasferimento e il riavvio automatico.

Controlla con [Qfinder Pro](https://www.qnap.com/en/utilities/essentials) il rientro di QTS prima di reinserire i dischi. Segui la procedura QNAP per l’aggiornamento del firmware e le unità già utilizzate. Evita l’inizializzazione dei dischi con dati da preservare. Se la procedura fallisce, rivolgiti all’[assistenza QNAP](https://service.qnap.com/).

## Come interpretare le prove

Sul banco storico il recupero fisico ha avviato **QTS 4.0.1 build 20130604** a vassoi estratti. Da questa base è partita la [prima installazione di Revival](first-install.md). Nella verifica separata del servizio TFTP su Tomato, la copia ricevuta di `F_TS-419P+_20130611-1.1.10.img` corrispondeva a tutti i 16 MiB dell’immagine interna. Il 19 dicembre 2026 il NAS è tornato in QTS due volte seguendo la sequenza Reset, trasferimento e riavvio, con USB e vassoi rimossi.

La [raccolta tecnica di recupero](https://github.com/LoreXaI/Revival-OS/blob/main/recovery/README.md) documenta anche le riletture della NOR, la coppia RC11 e i legami con la USB r4. I binari di QNAP si scaricano dal produttore.
