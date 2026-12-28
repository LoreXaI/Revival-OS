# Conviene togliere lavoro, spostarlo o regolarlo?

**SCHED-R2, R4 e R5 · Ricerca 1.91.** Nel guest la distribuzione del check cambia sensibilmente le pause SMB. Sul TS-419P+ si può ridurre una pausa anche solo consegnando meno byte per volta. Per attribuire un aumento di capacità occorrono lo stesso lavoro concluso e il costo dell'intero sistema.

[Quaderno SCHED-01](sched01.md) · [Dati e versioni](sched01.md#prove) · [Prestazioni dei protocolli](performance.md)

## R2 · Quando liberare il prossimo lotto? {#ritmo}

**Prima domanda, il limite è attivo?** Nel check storico r3 prima della profondità 4, senza limite aggiuntivo, si passa da 29,48 MiB/s prima dei client a 10,44 sotto carico misto con CPU prossima al 100% in entrambe le fasi. È un singolo check. Il limite configurato, la velocità stimata da MD e il progresso logico sugli stessi estremi sono tre serie diverse. Un ramo che non entra in attesa per velocità difficilmente spiega una pausa mediante quella sospensione.

**SIM-08 v2 · ARM926**, Linux 6.12.119, limite 32 MiB/s, 511,9375 MiB logici verificati. Durante il check, 128 scritture sincronizzate da 4 KiB terminano prima del GET cifrato di 49 MiB da tmpfs. Due sequenze in ordine opposto con fasi anche diverse. Riportiamo in ogni cella prima serie / inversa. I tick occupati sono globali su tutta la prova.

| Regolazione | Check MiB/s | Ritorni vuoti / ritorni per serie | Max emesso per ripresa MiB | Pausa SMB massima ms | CPU tick |
|---|---|---|---|---|---|
| Originale | 32,696 / 33,286 | 2 su 16 · 1 su 15 | 64 / 64 | 218,26 / 240,79 | 1.272 / 1.315 |
| Calcolo a tick, attesa 100 ms | 32,020 / 32,003 | 0 su 84 · 0 su 82 | 10,625 / 10,125 | 200,66 / 193,84 | 1.296 / 1.300 |
| Riporto frazionario | 32,094 / 32,091 | 0 su 118 · 0 su 123 | 7 / 8 | 176,45 / 156,86 | 1.333 / 1.276 |

Con il riporto, rispetto ai 100 ms la pausa scende in entrambi gli ordini. La CPU cambia segno e lo scrittore impiega 3,94 contro 3,80 s e 3,74 contro 3,72 s. Rispetto all'originale il GET passa da 7,866 a 7,066 e da 7,232 a 7,551 MiB/s. La velocità RAID dell'originale è maggiore. **Il risultato riguarda la regolarità in queste prove.** Mancano un guadagno aggregato stabile e il confronto simultaneo dei tre lavori.

| Precedente | Principio riutilizzabile | Controprova e costo |
|---|---|---|
| [ALSA USB](https://github.com/gregkh/linux/blob/v6.12.119/sound/usb/endpoint.c#L189-L210) e [xt_limit](https://github.com/gregkh/linux/blob/v6.12.119/net/netfilter/xt_limit.c#L60-L91) | Conservare il resto, aggiornare solo sui tick trascorsi, limitare l'accumulo. A 32 MiB/s e HZ 100 maturano 655 o 656 settori, esattamente 16.384 in 25 tick senza saturazione | Cambiare il limite, ritardare la ripresa, far passare il contatore per lo zero. Addebitare i settori effettivamente ammessi e contare il superamento per richiesta |
| [bcache](https://github.com/gregkh/linux/blob/v6.12.119/drivers/md/bcache/util.c#L194-L223) e [token bucket](https://github.com/gregkh/linux/blob/v6.12.119/net/sched/sch_tbf.c#L280-L323) | Aggiornare una scadenza per quantità di lavoro, limitare il recupero del ritardo, dormire fino al prossimo credito utile | Dopo uno stallo, misurare il massimo del primo lotto. I secondi di recupero ammessi da bcache potrebbero riprodurre le raffiche. Separare precisione del clock e granularità dei risvegli |
| [DRBD](https://github.com/gregkh/linux/blob/v6.12.119/drivers/block/drbd/drbd_worker.c#L495-L583) | Al controllo lento sottrarre dall'obiettivo sia il lavoro pendente sia la correzione già pianificata. Distribuire il risultato con il controllo locale | A parità di distribuzione confrontare la regola adattiva con la migliore fissa. In SIM-08 il salto modellato 19,342 → 31,658 MiB/s cambia la distribuzione e costa 67 → 405 attivazioni ideali. A parità di distribuzione il solo controllo temporale raggiunge 31,995 MiB/s. Nessuna prova autonoma a favore della FIFO |
| [KVM halt polling](https://docs.kernel.org/6.12/virt/kvm/halt-polling.html) | Adattare la durata di osservazione alla storia dei rientri, con tetto e ritorno rapido | Un'attesa attiva sul single-core sottrae esecuzione al produttore della risposta. Confrontare con sospensione e notifica già esistenti |

H3/96 usa tick periodico da 10 ms, timer Orion, senza timer ad alta risoluzione e senza blkcg. Il guest usa SP804. Nessuna importazione di dipendenze. Confrontare nello stesso profilo lotti, tempi di barriera, risvegli utili e lavoro dopo l'ultimo byte. Se limitare solo la ripresa risolve il problema, verificare quanto resti da assegnare al coordinatore.

## R4 · Dove si recuperano davvero cicli? {#costo}

| Prova già eseguita | Risultato misurato | Beneficio da ricontrollare fuori dal percorso locale |
|---|---|---|
| HTTPS statico mTLS su RAID1, 744,10 MiB, due repliche per suite | AES-128-GCM → ChaCha20-Poly1305, 6,35 → 14,67 MiB/s e 156,78 → 68,28 ms CPU NAS/MiB | Distinguere il trasporto da CGI e costo di apertura. Conservare le protezioni applicative |
| CESA, AF_ALG diretto e recheck rTorrent con Samba AES-CCM concorrente | 23,13 → 27,22 MiB/s di recheck, mediana di tre repliche bilanciate | Misurare l'altro servizio e l'attesa condivisa del motore |
| AICH + MD4 in RAM | 26,44 → 41,49 MiB/s, CPU **di processo** 33,23 → 11,38 ms/MiB | Separare hashing delle foglie e traffico di rete. aMule ha `download_kib=2048` in `defaults.tsv`, verificare il limite attivo prima di attribuire un tetto alla CPU |
| MEM-04, lettura anticipata SEQUENTIAL nel guest | Circa metà operazioni a settori invariati, CPU processo in calo del 2,67–7,28%. Il p95 per MiB con osservatori peggiora in 4/8 | Verificare insieme cache utile espulsa, secondo lettore, letture fisiche e progresso MD |
| MEM-04B, budget TX di 2 MiB | Ultimo invio anticipato del 26–34%, banda al client da −0,40% a +0,86% negli otto confronti. Rimane più memoria addebitata | Conservare autotuning. Contare risvegli, invii parziali e memoria fino al drenaggio |

[La riduzione per fase](sched01-cache.md) localizza le inversioni del p95 e separa le attese precedenti al suggerimento. Il [bilancio per operazione](sched01-mem04c.md#costo) precisa quali costi sono già misurabili.

**Contabilità proposta.** A dose utile verificata, separare un costo per connessione, richiesta, byte, lotto, risveglio e transizione. Variare una geometria alla volta e validare su taglie diverse. Non stimare coefficienti distinti se ogni richiesta implica sempre un singolo risveglio. Riportare CPU globale inclusi IRQ e softirq una volta, poi ripartizioni diagnostiche e residuo ignoto. Con più protocolli confrontare il tempo per finire il medesimo insieme di lavori. Tenere separati byte utente, byte riletti e settori di manutenzione.

Una copia evitata può lasciare intatti checksum e passaggi kernel. Un mapping persistente può trattenere memoria o spostare il lavoro sulla sincronizzazione DMA. Per confrontare riuso e preallocazione seguire proprietà, azzeramento, invalidazione, callback e restituzione anche su errore o cambio utente. Verificare picco e memoria residua al rientro. Se l'ottimizzazione è utile a carico isolato e misto, merita una valutazione locale prima di assegnare nuove funzioni a SCHED-01.

## R5 · Quale parte del ritmo viene dal client? {#endpoint}

Nel GET strumentato PHY-01 sulla 96 il passo mediano tra gruppi pre-GRO sul Ryzen è 191,971 µs contro 191,967 dello storico. Un singolo ACK cumulativo allineato in 1.469 gruppi da 16 su 1.501, tutti sullo stesso socket. La separazione fra gruppi richiedeva un intervallo superiore a 12.057 ns. Sedici frame pieni con 1.538 byte di occupazione ciascuno richiedono 196,864 µs su Gigabit. Distinguere quindi serializzazione, DMA e ring, servizio NAPI, ingresso GRO, ACK generato, ritorno al NAS, rilascio del credito e nuova emissione. L'allineamento locale non dimostra compressione sul percorso inverso né identifica la moderazione IRQ come causa.

**Controllo sulla continuità.** Nel confronto PHY-01 A8–B1, 8 → 1 MiB riduce il massimo compresa la prima consegna da 629,68 a 106,93 ms (−83,02%). A parità di 8 MiB consegnati, la mediana dei tratti pieni sale da 615,76 a 644,26 ms. Rapporto di banda 0,94910 sotto il criterio 0,95, durata +202,78 ms e +120 ms CPU worker per GET. Nelle dieci finestre ammesse del primo turno il NAS registra zero ritrasmissioni. Il PC ne registra cinque per 567 B con cinque DSACK in tre GET. A2 della serie iniziale resta esclusa per PENDING anche dopo il successivo blocco separato in ordine 1/8/8/1. La READ da 1 MiB rimane una finalista per la continuità.

**Una soglia non è portabile senza la build.** A MSS 1.448 e finestra iniziale 65.160 B, senza credito rilasciato durante la chiamata, tre teste da 768 B nel guest contro 736 B nel calcolo per H3 spostano il primo budget pari oltre lo scalino da 48.642 a 48.546 B. I 96 B di differenza derivano da `3 × 32`. È una previsione condizionata. Osservare ACK pendenti, memoria addebitata e decisione effettiva prima di usarla per dimensionare una coda.

**Controlli TCP da conservare.** A e B condividono una Loss Probe spuria riprodotta a fine dati (376 B) o credito (1.448 B). C riguarda i tre buchi interni della READ 47 (9+9+12 MSS) osservati prima del GRO, con origine fisica aperta. D distingue la chiusura HTTP a zero byte ritrasmessi dopo la risposta. Il B2 storico da 526 repliche ammette due geometrie di perdita nel laboratorio. È distinto dalla posizione B2 del piano PHY-01. Separare il tempo all'ultimo byte da quello alla chiusura.

**Confronto futuro.** Incrociare nel simulatore lettore continuo o intermittente, ACK regolari o raggruppati, profondità e taglie intermedie, singola connessione o client sfalsati. Variare a parte il percorso e la capacità di uscita. Tenere una combinazione fuori dalla calibrazione. A pari domanda esterna e percorso, lasciare che TCP reagisca. Se cambia solo il ritmo delle chiamate locali, verificare il lavoro residuo prima di attribuire una capacità maggiore al NAS. Qualunque beneficio deve restare accessibile con client e infrastruttura ordinari.
