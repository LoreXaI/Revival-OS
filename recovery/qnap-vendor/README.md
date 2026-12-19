# Recupero QNAP del TS-419P+

Usa la [guida QNAP per i NAS ARM legacy](https://www.qnap.com/en/how-to/faq/article/nas-recovery-guide-for-legacy-arm-based-nas), aggiornata il 2 luglio 2025. Il **TS-419P+** è esplicitamente incluso nella famiglia TS-x19. Il laboratorio ha verificato soltanto questo modello. Controlla il suffisso sull’etichetta anche se altri modelli condividono la ISO.

- [Live CD QNAP 20130730](https://eu1.qnap.com/Storage/tsd/live_cd/live-cd-20130730.iso) per il PC di recupero. La ISO 20140212 elencata nella stessa FAQ riguarda altri modelli.
- [Qfinder Pro](https://www.qnap.com/en/utilities/essentials) e [Download Center QNAP](https://www.qnap.com/en/download) per completare il ripristino secondo il vendor.
- [Verifica dell’ISO e del file interno](../checksums/README.md). QNAP fornisce `F_TS-419P+_20130611-1.1.10.img` all’interno del Live CD. Il repository pubblica i riferimenti e i digest. La redistribuzione dei supporti e dei binari resta sospesa fino a verifica dei diritti.

## Ritorno a QTS

1. Prima di procedere controlla i backup esterni, l’ordine dei vassoi, l’alimentazione e la disponibilità di un PC separato. Avvia il Live CD sul PC o nella VM con Ethernet in bridge prevista dalla guida. Isola il collegamento e disattiva le connessioni wireless del PC.
2. A NAS spento estrai tutti i vassoi e scollega la USB Revival. Collega il PC direttamente al NAS via Ethernet. Una sola delle due porte può servire al recupero. Segui le indicazioni QNAP se manca il collegamento.
3. Per il recupero firmware QNAP tieni premuto Reset e accendi tenendo premuto anche Power fino ai due segnali brevi. Rilascia i pulsanti. Durante il trasferimento e il riavvio automatico lascia collegati rete e alimentazione. Segui segnali e tempi della guida ufficiale.
4. Verifica a vassoi estratti che Qfinder Pro rilevi il NAS e che QTS si avvii. Il banco storico ha raggiunto **QTS 4.0.1 build 20130604**. Per restare su QTS segui anche le fasi QNAP di aggiornamento firmware e reinserimento delle unità esistenti. Evita l’inizializzazione dei dischi con dati da conservare.

Il recupero richiede un loader funzionante. Se non risponde o la procedura fallisce, rivolgiti all’[assistenza QNAP](https://service.qnap.com/). Ripristinare il firmware lascia da verificare configurazione, accessi e dati. Per il solo [soccorso Revival](../rescue/README.md) si usa l’accensione ordinaria senza Reset.

## Variante storica con Tomato

Nel banco il router Tomato ha fornito il servizio TFTP per l’immagine QNAP del modello. Questa variante di laboratorio è separata dalla procedura QNAP con PC. Nella verifica del 19 dicembre 2026 la rilettura completa via TFTP di 16 777 216 byte coincide byte per byte con il file estratto dalla ISO. In due cicli sul TS-419P+, a USB e vassoi rimossi, il NAS ha ricevuto l’immagine dopo il Reset all’accensione ed è tornato in QTS 4.0.1. La fine del trasferimento ha preceduto l’avvio e l’accesso verificato in QTS. Al termine è stata ripristinata la configurazione iniziale del router.

Non conservare nel repository configurazioni del router, credenziali, indirizzi di rete o acquisizioni grezze. In un nuovo banco evita server DHCP o TFTP concorrenti e conserva separatamente la configurazione iniziale per poterla ripristinare.
