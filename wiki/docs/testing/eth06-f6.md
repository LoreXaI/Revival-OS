# ETH-06 F6 · Quali modifiche meritano la qualifica?

**Prima scelta per la continuità SMB, limite READ di 1 MiB.** Conservare 2 MiB come alternativa a minor costo per messaggio e 8 MiB come controllo. A profondità uno 960 KiB merita il confronto diretto. Con il client predefinito il vantaggio si perde. Sul driver, verificare prima il riarmo degli interrupt, mantenendo gli attuali budget. Nessuna modifica applicata alla candidata.

[Collaudi](index.md) · [Registro dei 38 obiettivi](eth06-coverage.md) · [Dossier e allegati](eth06.md#quali-patch-meritano-la-qualifica-f6) · [MEM-03](mem03-close.md)

Studio sul ramo sperimentale Kirkwood Simulator, candidata 1.91 r5 e Linux 6.12.119. Le prove aggiunte sono offline. Le osservazioni del turno 85 spiegano fenomeni già registrati e restano fuori dalla graduatoria, dalle soglie e dalla taratura. I confronti F5 conservano le 14 finestre ammesse su 17 di una sola sessione di validazione. Calibrazione e riserva richiedono dati distinti.

## Quanto conta la dimensione delle READ?

Il client Linux ha negoziato i cinque limiti richiesti e ha emesso tutte le READ della dimensione prevista, compresa la coda. Dieci GET cifrati da 49 MiB, 490 MiB complessivi, con un solo albero SMB per GET e tutti i digest corretti. Un avvio QEMU ARM926 VersatilePB con 256 MiB, 8139cp e RAID1 ext4 sintetico in RAM. Sulla derivata P4 la prova ha usato il demone ordinario `/usr/sbin/smbd`, con ammissione RAID adattata alla fixture. La configurazione è stata ripristinata.

La tabella accoppia ogni limite con i due buffer client. Con `-b` uguale alla READ massima, la profondità osservata è sempre uno. Per «pausa» si intende il massimo intervallo senza un nuovo blocco consegnato in ordine, inclusi avvio e chiusura del GET. La colonna interna esclude questi due estremi. I tempi sono millisecondi sul clock monotono del client.

| MaxReadSize KiB | READ totali | Ultima KiB | Crediti pieni per READ¹ | Picco predefinito | Pausa predefinita | Interna | Pause ≥ 500 ms | Pausa a profondità 1 | Pause ≥ 500 ms a profondità 1 |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 960 | 53 | 256 | 15 | 18 | 333,62 | 222,00 | 0 | **95,13** | 0 |
| 1.024 | 49 | 1.024 | 16 | 16 | **211,73** | 211,73 | 0 | 106,11 | 0 |
| 1.920 | 27 | 256 | 30 | 9 | 688,20 | 688,20 | 3 | 179,58 | 0 |
| 2.048 | 25 | 1.024 | 32 | 8 | 645,26 | 475,99 | 1 | 185,11 | 0 |
| 8.192 | 7 | 1.024 | 128 | 2 | 1.265,19 | 1.227,66 | 3 | 683,23 | 6 |

¹ Il sorgente client Samba 4.23.6 in `smbXcli_base.c` espone il massimo negoziato e calcola la carica ordinaria multi-credito arrotondando in alto a unità di 65.536 B. A parità di dati tutte le geometrie richiedono 784 unità teoriche. I crediti concessi dal server a ogni invio restano ignoti. Il picco misura gli intervalli fra fine della presentazione e callback di ricezione, con l'estremo finale escluso. Le READ pendenti presso il client possono essere ancora in coda prima del filo.

- 960 e 1.920 KiB hanno un picco di **16,875 MiB** in attesa, contro 16 MiB per i tre tagli binari. Arrotondare per difetto il rapporto tra buffer e richiesta avrebbe sottostimato entrambe le profondità.
- A 960 KiB il massimo predefinito è l'attesa della prima consegna. A 2 MiB accade lo stesso per l'unica pausa oltre mezzo secondo. A 1.920 KiB la pausa maggiore si verifica fra due consegne. In 13 casi su 27 il callback precede quello di almeno una READ di offset inferiore. L'ordine sul filo resta ignoto.
- A profondità uno i vantaggi osservati dei tagli da 960 e 1.920 KiB sui binari vicini sono 10,98 e 5,54 ms. Un solo GET per combinazione, prima i limiti 8.192, 960, 1.920, 1.024 e 2.048 KiB con buffer predefinito, poi ordine inverso a profondità uno. Durate 4,104–4,297 s. Una differenza di pochi millisecondi richiede conferma. La misura riguarda questo client Linux e questa emulazione.
- Nel [confronto fisico 81d](eth06.md#una-o-due-read-in-volo-cambiano-il-ritmo-delle-consegne) ridurre la profondità migliora la regolarità anche con ritrasmissioni salite da 14 a 33 e zero RTO. Variare solo il limite del server modifica anche il numero di richieste pendenti. Per separare i due effetti confrontare prima a profondità uno, poi con il buffer predefinito.

[Trace delle richieste](evidence/eth06/f6-86-v1/smb.json) · [Tempi, riordino, banda minima e profondità](evidence/eth06/f6-86-v1/smb-report.json)

## Quali copie e operazioni rimangono in S1 Direct?

**L'allineamento del payload a 120 KiB lascia due lotti finali corti.** Il messaggio ha 80 B aggiuntivi. `ccm_mac` antepone 64 B e `ccm_stream` riserva un blocco di 16 B. Per questi messaggi allineati a 16 B i due conteggi sono gli arrotondamenti superiori di `(payload + 144) / 122880` e `(payload + 96) / 122880`. Con 960 o 1.920 KiB rimangono esattamente **144 B e 96 B**. La coda dell'oggetto da 49 MiB richiede un'ulteriore READ da 256 KiB in entrambi i casi.

Abbiamo ricostruito la [raccolta diretta](https://github.com/LoreXaI/Revival-OS/tree/8e920262bdea2741f33c2f7590527715ea192e88/tools/kirkwood-sim/qk01/mem02/samba/direct) e il riuso per fase MEM-03, verificando l'identità di `tx.c` con la copia locale della candidata. Il banco S1 controlla risultato e tag con vettori di riferimento per ciascuna lunghezza. L'esecuzione di singoli binari ARM926 con Nettle coincide con quella nativa. Il ramo AF_ALG su PC con AES-NI conferma le dimensioni, le copie e le chiamate sul percorso riuscito. I totali seguenti sommano questi riscontri per le lunghezze realmente richieste nei due profili del guest.

| Limite KiB | Raccolta residua B | CBC | ECB | accept | Chiamate S1¹ | Frammenti SRAM ipotetici² |
|---:|---:|---:|---:|---:|---:|---:|
| 960 | 6.509.248 | 471 | 471 | 106 | 2.520 | 53.626 |
| 1.024 | 6.017.984 | 441 | 441 | 98 | 2.352 | 53.606 |
| 1.920 | 3.316.032 | 445 | 445 | 54 | 2.104 | 53.574 |
| 2.048 | 3.070.400 | 441 | 441 | 50 | 2.064 | 53.558 |
| 8.192 | 859.712 | 423 | 423 | 14 | 1.776 | 53.534 |

¹ Per READ si contano sei chiamate di preparazione, due accept e quattro close. Ogni lotto aggiunge un invio e una ricezione. Il primo lotto CBC raccoglie 122.816 B dal messaggio. I successivi possono leggere direttamente dal vettore del payload nelle condizioni di `ccm_mac`. Rimangono il passaggio in sede su tutto il messaggio, la generazione dei contatori e la pulizia dello spazio di lavoro. La raccolta contabilizzata è solo una delle copie. Nessuna equivalenza con byte DRAM, cache miss o tempo CPU.

² Con [SRAM Kirkwood da 2.048 B](https://github.com/gregkh/linux/blob/v6.12.119/arch/arm/boot/dts/marvell/kirkwood.dtsi#L262) e [128 B riservati](https://github.com/gregkh/linux/blob/v6.12.119/drivers/crypto/marvell/cesa/cesa.h#L196), il modello usa 1.920 **byte** per passo, 64 passi per lotto pieno. Assume nessuna ulteriore divisione delle richieste al passaggio nel kernel. I conteggi sul motore, i tempi di attesa, gli IRQ e la CPU restano da misurare per i nuovi tagli. Il 6.12.119 del guest 8139cp non emula il motore Marvell.

Il [controllo fisico BUS-01](evidence/qk01/bus-v1/pairs.json) offre un costo storico su H3 per lo stesso messaggio da 8 MiB + 80 B con lotti da 120 KiB. La mediana di tre preparazioni Marvell isolate è 599,44 ms con 226,82 ms di CPU del thread. In presenza di una copia da 32 MiB i tempi passano a 691,84 e 228,67 ms. Con 512 MiB passano a 812,06 e 231,42 ms. In tutti e nove i casi il contatore globale IRQ 37 cresce di 138. L'aumento della durata supera quello della CPU del thread. La misura include l'intera preparazione senza invio sulla rete. Dividerla per 138 e applicarla ai lotti corti confonderebbe il tempo del motore con copie, attesa, chiamate e lavoro del thread.

Il controllo storico su H3 con 8 MiB conferma 423 + 423 operazioni Marvell e 859.712 B di raccolta in Direct. Nelle [sei coppie su H3](eth06.md#sei-coppie-stock-e-direct-su-h3) Direct risparmia il 6,83% della CPU del worker, mentre la CPU globale per MiB aumenta dello 0,88%. Il riferimento riguarda il passaggio da stock a Direct. Il risparmio sulle copie e il tempo risparmiato nel worker descrivono in parte lo stesso lavoro.

Con 1 e 2 MiB il **numero di lotti è identico** su questo file. A 2 MiB si evitano 2.947.584 B di raccolta e 288 chiamate rispetto a 1 MiB. A 960 KiB si aggiungono 491.264 B e 168 chiamate rispetto a 1 MiB. A 1.920 KiB si aggiungono 245.632 B e 40 chiamate rispetto a 2 MiB. Questi costi spiegano perché conviene conservare il taglio da 2 MiB fra le alternative.

[Fixture ARM](evidence/eth06/f6-86-v1/s1-arm.csv) · [AF_ALG sul PC](evidence/eth06/f6-86-v1/s1-host.csv) · [Costi per GET](evidence/eth06/f6-86-v1/batches.json) · [1.440 scenari di consegna](evidence/eth06/f6-86-v1/services.json)

La griglia comprende dieci limiti, oggetti da 49 e 4.097 MiB, quattro velocità, gruppi di 1, 2 o 4 READ pubblicate insieme, tre costi fissi e due ipotesi di pausa iniziale. Il gruppo di pubblicazione è distinto dalla profondità. La copia lunga fisica rimane incompleta sotto SD1. La griglia non sostituisce il suo digest.

## Perché il mittente può sondare dopo circa 4 ms?

**Una coda di 376 B non implica che rimanga un solo segmento senza riscontro.** Nella finestra 7 il PC invia al NAS. L'ultimo ACK visibile prima della replica copre i primi 5.792 B del blocco da 65.536 B. Restano 59.744 B, esattamente 41 × 1.448 + 376, cioè 42 segmenti nella geometria osservata. Il numero effettivo in `packets_out` quando il mittente arma il timer resta ignoto.

### Quale kernel decide?

Il [riscontro del PC](evidence/eth06/f6-86-v1/pc.json) incrocia nove registrazioni del journal sullo stesso avvio, l'orologio monotono, i metadati del reperto, i pacchetti e gli header. Indica Ubuntu 7.0.0-56-generic, 7.0.0-56.56, base dichiarata 7.0.14, HZ 1.000, timer ad alta risoluzione e tick da 1 ms. Il manifesto originale del traffico non certifica direttamente il kernel del PC. Gli header installati dichiarano le due funzioni, il minimo di 2.000 µs e il minimo RTO ordinario di HZ/5. Manca il corpo di `tcp_output.c` della build Ubuntu fra le fonti leggibili offline. La [lettura successiva](evidence/eth06/f6-86-v1/pc-after.json) dà early_retrans 3, SACK e DSACK abilitati e RTO minimo di 200 ms. La configurazione al trasferimento può differire.

| TCP_INFO sul PC | Prima | Dopo |
|---|---:|---:|
| SRTT µs | 120 | 571 |
| RTO µs | 205.000 | 201.000 |
| Segmenti senza ACK | 0 | 0 |
| Finestra di congestione in segmenti | 10 | 97 |

Nella [versione Linux 6.12.119 verificata](https://github.com/gregkh/linux/blob/v6.12.119/net/ipv4/tcp_output.c#L2883-L3014) `tcp_schedule_loss_probe` richiede fra l'altro SACK, pacchetti pendenti, early_retrans 3 o 4 e stato Open o CWR. Con SRTT disponibile la base è il doppio dell'SRTT. Per un solo pacchetto pendente aggiunge il minimo RTO per tollerare il delayed ACK. Per più pacchetti aggiunge 2 ms. Converte in jiffies e considera l'eventuale scadenza RTO positiva più vicina. Senza campione RTT usa il tempo iniziale. Un ACK intermedio può cambiare il timer. [RACK-TLP](https://www.rfc-editor.org/rfc/rfc8985.html#section-7) cerca di ottenere un riscontro prima del timeout di ritrasmissione.

Applicando per esempio il ramo multiplo ai due SRTT di bordo si ottengono 2,240 e 3,142 ms, arrotondabili a 3 e 4 tick a 1.000 Hz. Sono esempi. Non delimitano il tempo effettivo del blocco. `tcp_send_loss_probe` può inviare dati nuovi oppure, se le condizioni lo consentono, ritrasmettere il segmento finale isolandolo anche da una trasmissione aggregata. Il contatore delle sonde da solo non distingue i due casi.

### Quale evento ha fatto partire l'ACK?

[Traccia del blocco 189](evidence/eth06/f6-86-v1/block189.json) su un solo orologio del NAS. Origine alla prima coda da 376 B vista prima di GRO. Il driver registra le trasmissioni prima dell'uscita sul filo.

| Tempo relativo µs | Evento |
|---:|---|
| −379,515 | Ultimo ACK parziale visibile |
| 0 | Prima coda PSH + ACK |
| 50,935 | Fine del poll della prima coda |
| 3.947,170 | Stesso intervallo di 376 B nuovamente in RX |
| 3.992,275 | Primo ACK che completa il blocco |
| 4.004,815 | Fine del poll della replica |

I **45,105 µs** fra seconda ricezione e ACK sono compatibili con una reazione al duplicato. La distanza fra i due arrivi include il percorso di rete ed è distinta dal timer del PC. I 1.004 ACK del driver coincidono numericamente con gli ingressi del socket PC e le uscite del socket NAS. Su 512 primi ACK che coprono un blocco, 508 cadono fuori dai poll, tre nel poll della prima coda, uno solo nel poll successivo che contiene il duplicato. In 80 blocchi l'avanzamento è esattamente 59.744 B. Negli altri 511 blocchi il massimo ritardo è 3.549,920 µs. La geometria frequente non basta a spiegare l'evento.

| Delta ricevitore NAS | Finestra 7 | Otto finestre RX ammesse |
|---|---:|---:|
| DelayedACKLost | 1 | 66 |
| TCPDSACKOldSent | 1 | 66 |
| TCPDSACKOfoSent | 0 | 0 |
| DelayedACKs | 34 | 194 |
| DelayedACKLocked | 0 | 0 |

I [delta](evidence/eth06/f6-86-v1/ack-counters.json) sono globali al namespace, incluso il controllo. Due socket contemporanei condividono la stessa lettura, conteggiata una volta. Sul PC si osservano 66 sonde, zero TCPFastRetrans e zero TCPTimeouts, con 66 ritrasmissioni sui socket per 24.816 B e 66 DSACK. Solo la finestra 7 permette di associare una singola ritrasmissione da 376 B all'unico DSACK e all'aumento unitario delle sonde. Nei grezzi rintracciati manca una cattura del PC con i byte delle opzioni. F2.5 non registra i blocchi SACK. La corrispondenza temporale e numerica sostiene la spiegazione, senza identificare direttamente il timer, la chiamata o l'opzione di quell'ACK fisico.

Sul [ricevitore Linux](https://github.com/gregkh/linux/blob/v6.12.119/net/ipv4/tcp_input.c#L5374-L5386) il percorso di un segmento già coperto in `tcp_data_queue` incrementa DelayedACKLost, prepara il DSACK, entra nel percorso di ACK rapido e richiede il riscontro. `__tcp_ack_snd_check` può ancora rinviare la trasmissione. [tcp_send_dupack](https://github.com/gregkh/linux/blob/v6.12.119/net/ipv4/tcp_input.c#L4758) è un percorso distinto con invio diretto. Il nome DelayedACKLost non prova la perdita di un ACK sul filo. Lo zero di DelayedACKLocked riguarda il timer e non esclude altri rinvii. Il [DSACK](https://www.rfc-editor.org/rfc/rfc2883.html) conferma dati duplicati al ricevitore.

### Lo stack originale genera la replica da solo?

**Sì, in uno degli otto casi ARM926.** Due guest Linux 6.12.119 collegati da un ponte locale inoltrano ogni trama una volta, senza introdurre duplicati, scarti o ritardi programmati. Nel [caso 1](evidence/eth06/f6-86-v1/native.json), dopo aver drenato il prefisso di 5.792 B, il lettore aspetta il primo ACK cumulativo. Il mittente osserva subito dopo l'invio 42 segmenti pendenti, SRTT 2.250 µs e RTO 210 ms. Nessun ACK intermedio. La replica autonoma dei byte da 65.160 incluso a 65.536 escluso arriva 12,502175 ms dopo la prima coda. Il primo ACK che copre il blocco segue dopo 539,375 µs e contiene il DSACK di quell'intervallo. Il mittente conta una Loss Probe, 376 B ritrasmessi, zero timeout e zero fast retransmit. Il ricevitore conta un duplicato vecchio.

Il guest ha HZ 100. Un termine nominale di 6,5 ms si arrotonda a un tick da 10 ms. I tempi osservati dal ponte risentono anche dell'emulazione e della fase del timer. Nel caso 5 con lettore ancora in attesa, stato diverso e osservatore aggiuntivo, arrivano ACK intermedi fino a 65.160 B, segue un ACK ritardato dopo circa 43,6 ms e non compare una replica. L'ACK intermedio può lasciare un solo segmento pendente e cambiare il ramo temporale. Il confronto non isola la causa di quell'ACK.

Il [controllo precedente con duplicazione esplicita](evidence/eth06/f6-86-v1/guest.json) conserva 16 casi ammessi su 18. Nei casi 3 e 9 i cinque delta del ricevitore coincidono ma l'ordine fra ACK e duplicato cambia. Gli [scarti e le versioni precedenti](evidence/eth06/f6-86-v1/guest-history.json) restano distinti. I soli contatori non risolvono la causalità.

## Che cosa spiegano GRO, NAPI e il carico?

Il poll che riceve la prima coda termina ben prima della replica. Nella finestra 7 il massimo osservato è 38 su 64. Il budget esaurito non trova riscontro in quella traccia. Mancano il raggruppamento alla consegna, il momento in cui TCP aggiorna la finestra, l'occupazione del socket, il rilascio del lettore e la scadenza dell'ACK. Un ACK intermedio può dipendere da avanzamento rispetto all'MSS, credito della finestra, modalità rapida, aggregazione, lettura e rinvio nel backlog. Il punto prima di GRO non distingue queste cause.

Dai bordi `snmp/netstat/snmp`, ipotizzando contatori monotoni e letture coerenti, la [stima retrospettiva](evidence/eth06/f6-86-v1/envelope.json) per la finestra 7 è 24.113 unità ECN divise per 2.612–2.620 ingressi IPv4, pari a **9,203–9,232**. Il numeratore supera di 560 i segmenti dati del socket. Il traffico di controllo impedisce l'attribuzione al flusso. Il rapporto storico HW1 di 13,70 con un flusso e 9,97 con quattro rimane separato. Il valore per flusso F5 resta mancante.

La [serie storica](evidence/eth06/f6-86-v1/history.json) distingue domanda imposta e libera, sempre dal punto di vista del NAS.

- In RX cadenzato le due serie F1 riportano ciascuna 43 repliche e 43 DSACK. I primi undici flussi RX del turno 83 danno 46 repliche e la coppia a 8 + 8 MiB/s del turno 84 ne dà sette. I byte sono compatibili con sole code da 376 B.
- A domanda libera cinque dei sei flussi RX del turno 84 non sono spiegabili neppure con una combinazione delle sole lunghezze 376 e 1.448 B. Nel doppio da 256 MiB per porta ci sono 616 repliche e 616 DSACK contro 81 repliche complessive nei singoli. La spiegazione del blocco 189 non si trasferisce a queste geometrie.
- Nelle finestre TX ammesse del turno 85 si contano 271 ritrasmissioni, zero DSACK e zero RTO. Sul NAS le somme globali sono 264 TCPFastRetrans e sette TCPLossProbes. I contatori di riordino al peer richiedono un'analisi distinta. I ritardi di 201,706 e 185,532 ms sono esclusioni diagnostiche. Nel secondo caso il ritardo era quasi tutto presente alla fine della send precedente e l'altro socket arrivava a 11,341 ms. Una sospensione uniforme del core è poco convincente. Restano aperti coda del socket, attesa nella send, disponibilità del thread e riscontri del peer.

## Dove si spende il tempo del singolo core?

Le [misure 84a e la ricostruzione delle copie](evidence/eth06/f6-86-v1/cross.json) confrontano 512 MiB complessivi, due prove singole in sequenza con le due porte contemporanee. La CPU dei processi di test comprende anche la verifica dei dati. I segmenti TCP comprendono le repliche.

| Direzione | CPU singoli µs/segmento | CPU contemporanei µs/segmento | Differenza di tempo trascorso | Differenza CPU dei processi NAS |
|---|---:|---:|---:|---:|
| TX | 2,568 | 5,214 | −1.213 ms | +984 ms |
| RX | 17,448 | 17,615 | −275 ms | +62 ms |

- In doppia ricezione 372.705 segmenti divisi per 30.444 incrementi globali di softnet danno 12,242. Un punto percentuale di core a durata invariata corrisponde a 197,5 ns per segmento oppure 2,418 µs per ingresso softnet. Sono due denominatori dello stesso costo. Il rapporto non misura GRO.
- MEM-02, MTU 1.500 e refill riuscito. Per trama valida H3 mappa e smappa un intervallo da 1.536 B e azzera 180 B di metadati. Il percorso ricostruito non copia il payload prima di GRO. Il driver sostiene comunque il costo per descrittore. Su TX il limite ideale di riuso del mapping può passare da 61 a 17 mappature per 64 KiB con campate allineate da 4 KiB e TSO 32. Rimangono 107 descrittori e occorre garantire la durata di possesso fino all'ultimo completamento.
- MEM-03 distingue chiamate, attese e tempo CPU. Il riuso del socket per fase rimane il confronto applicabile a S1. Gli esiti RAID, biofill, DMAengine e polling di parità non si trasferiscono al worker SMB. La [chiusura MEM-03](mem03-close.md) resta invariata.
- Nel [caso 84c](evidence/eth06/mixed84-v1/mixed.json) HTTPS da 4 MiB su GE1 è contenuto in un intervallo PC di 2,083 s dentro i 3,071 s fra prima e ultima consegna SMB da 49 MiB su GE0. Il 67,8% descrive la sovrapposizione temporale. Non conosciamo né il tempo di esecuzione simultanea dei servizi né la penalità rispetto a un controllo isolato. La contesa fra NFS e SMB e il caso DLNA con aMule rimangono profili distinti.

### Quanto è affidabile il simulatore?

La [simulazione di IRQ e NAPI](evidence/eth06/f6-86-v1/napi.json) confronta sei configurazioni in 30 contesti. Il riferimento usa i budget 64/64/64 e 250 µs in RX. Dimezzando il budget TX o RX si ottengono per ciascuno 28 parità e due peggioramenti. RX 48 pareggia sempre. Con 125 µs quattro casi migliorano e sette peggiorano, con 500 µs quattordici migliorano e due peggiorano. Negli altri casi almeno una metrica migliora mentre un'altra peggiora.

Il controllo storico su F1 è più accurato in RX. L'errore assoluto medio del modello è 85,00 IRQ/MiB sul doppio e 87,48 sul singolo. Il migliore controllo che esclude a turno il blocco da predire ottiene 1,28 e 3,70. Conservare il riferimento semplice per questa stima. [Gli intervalli di CPU](evidence/eth06/f6-86-v1/audit.json) ricostruiti a 100 Hz per i quattro confronti a memoria uguale del turno 85 includono tutti lo zero. La perturbazione rimane indeterminata. Nessun aggiornamento dei coefficienti dalla validazione.

Il [modello ACK e coda](evidence/eth06/f6-86-v1/ack.json) considera anche la possibilità che il duplicato anticipi l'ACK osservato. Togliendo idealmente il solo rinvio dell'ACK spariscono 54 delle 162 repliche simulate nella griglia di 864 casi. Il conteggio dipende dalla griglia e non stima una probabilità. Allargare la coda può nascondere il ritardo al produttore mentre la consegna resta ferma. Manca l'attribuzione temporale tra ingresso in send, coda, disponibilità del thread, risveglio e ACK al peer.

## Graduatoria per la qualifica

La priorità combina beneficio osservabile al client, CPU, latenza, rischi di correttezza, complessità e costo della verifica. Le modifiche al driver sono ipotesi circoscritte da confrontare con H3. L'[analisi di sorgenti, precedenti netdev e alternative Marvell](https://github.com/LoreXaI/Revival-OS/blob/8e920262bdea2741f33c2f7590527715ea192e88/tools/kirkwood-sim/qk01/eth06/F6-LINUX.md) documenta anche le strade già scartate.

| Priorità | Intervento e beneficio | CPU e latenza | Correttezza, complessità e costo di qualifica |
|---|---|---|---|
| 1 | [Limite Samba di 1 MiB](evidence/eth06/turn84-v1/read-1024.patch) per il listener isolato. Migliore continuità predefinita fra i cinque tagli. | Più chiamate e copie di 8 MiB. CPU globale ignota. 2 MiB come alternativa di costo e 960 KiB di latenza a profondità uno. | Delta di configurazione reversibile, costo contenuto. A pari cifratura e digest verificare crediti, code finali, consumo totale, servizio concorrente e ripristino di 8 MiB. |
| 2 | Riarmare gli interrupt solo se il completamento NAPI ha successo. Rispettare il contratto di Linux. | [864 confronti](evidence/eth06/f6-86-v1/rearm.json). Con condizione MISSED forzata e senza fault, 108 casi su 144 evitano un IRQ e un poll. Beneficio temporale aperto. | Codice ridotto, qualifica elevata. Verificare IRQ concorrente, memoria esaurita, retry, budget nullo, chiusura, riapertura e assenza di stallo. |
| 3 | R1, usare la cache NAPI per le intestazioni SKB al refill RX. Potenziale comune a più protocolli. | [54 contesti per quattro percorsi](evidence/eth06/f6-86-v1/cache.json). A freddo, 64 turni da 16 possono richiedere 64 chiamate aggregate anziché 1.024 individuali. Lavoro per frame residuo e latenza da misurare. | Complessità media, qualifica elevata. Controllare allineamento, lunghezze, pressione memoria, ripiego, DMA e più porte. |
| 4 | Valutare separatamente il rilascio TX compatibile con la cache NAPI e poi l'interazione con R1. | Possibile riuso sullo stesso core, dipendente da disponibilità e ordine. Nessun guadagno CPU garantito. | Costo medio-alto. Limitare ai completamenti con contesto e budget validi. Conservare rilascio ordinario per arresto, errore e fuori poll. |

**Da accantonare per ora.** 1.920 KiB perde sul costo e sulle pause predefinite rispetto a 2 MiB. 256 KiB rimane un [controllo di granularità](evidence/eth06/turn84-v1/read-256.patch) con 196 READ e 4.704 chiamate. Attendere un costo residuo dimostrato prima di R1B, Page Pool o mapping persistente. Nessuna modifica preventiva a TSO, GRO, ACK, timer, code, priorità o budget. Gli 11 completamenti negati su 13.216 tentativi nel turno 85 documentano la presenza del caso, senza attribuzione a una causa specifica. La priorità del riarmo deriva dal contratto NAPI.

Il criterio per promuovere SMB è un beneficio di continuità ripetibile rispetto a 8 MiB senza degradare integrità, CPU totale, banda sostenuta o convivenza. Una regressione o un confronto inconcludente lascia il riferimento invariato. Il ramo sperimentale contiene il modello e le prove. La decisione di integrazione resta F6.2.

## Riproduzione

[Manifesto](evidence/eth06/f6-86-v1/manifest.json) · [Impronte](evidence/eth06/f6-86-v1/SHA256SUMS.txt) · [Inventario completo](eth06.md#quali-patch-meritano-la-qualifica-f6)

Dal percorso `tools/kirkwood-sim/qk01` della revisione `8e92026` con gli allegati della wiki del ramo sperimentale, eseguire i controlli seguenti. La revisione del codice precede il deposito dei dati.

```sh
V=../../../wiki/docs/testing/evidence/eth06/f6-86-v1
(cd "$V" && sha256sum -c SHA256SUMS.txt)
python3 -B -m eth06.f6
python3 -B -m eth06.f6_verify
python3 -B -m eth06.f6_native_check "$V/native.json"
python3 -B -m eth06.f6_smb_guest "$V/smb.json" | cmp - "$V/smb-report.json"
python3 -B -m eth06.f6_batches "$V" | cmp - "$V/batches.json"
python3 -B -m unittest eth06.test_f6 eth06.test_f6_ack eth06.test_f6_cross eth06.test_f6_napi
python3 -B -m eth06.f5_84 replay
```

Il replay verifica gli estratti deterministici. Per rigenerare il banco S1 usare `bash eth06/f6_s1.sh NUOVA_DIRECTORY` con toolchain ARM, HEADERS, CC, QEMU e ROOTFS del laboratorio SMB. Confrontare `arm.csv` e `ops.csv` con gli allegati. Per riprodurre le due macchine TCP usare il Python QK-01 e `-m eth06.f6_native "$LAB"` con gli ingressi verificati del laboratorio. I tempi possono variare. Per le riduzioni dei grezzi privati usare `eth06.f6_raw85`, `eth06.f6_block` ed `eth06.f6_envelope` passando la radice vendor85 come unico argomento da QK-01. Le opzioni TCP originali mancanti restano irrecuperabili dai soli contatori. Log del journal, CSV integrali, immagini, identità, credenziali e acquisizioni private restano fuori dalla wiki.
