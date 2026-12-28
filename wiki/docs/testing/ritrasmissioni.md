# Dove nascono le ritrasmissioni?

[PHY-01](phy01.md#quanto-cambia-la-ricezione) aggiunge quattro finestre GE0 sulla 96 a ritmo imposto. Nei due ordini di prova il numero di segmenti di ritorno varia con il ricevitore, senza repliche TCP. Anche nei [tre GET validi del primo blocco](phy01.md#quanto-costa-la-continuita-smb) le ritrasmissioni sono zero, con massimi da 97 a 630 ms. In un [ulteriore GET con eBPF](phy01.md#si-ripresenta-il-ritmo-di-192-microsecondi) il 97,87% dei gruppi da 16 segmenti ha un ACK esattamente allineato. Alla READ 43 trascorrono 79,34 dei 90,70 ms prima dei primi dati. B2 rimane aperto.

Nel [nuovo blocco inverso](phy01.md#quanto-si-ripete-il-vantaggio-della-read-da-1-mib) due GET su quattro mostrano ritrasmissioni del NAS. A 8 MiB si contano 35.657 segmenti dati emessi dal TCP e 35.502 ricevuti dal TCP del PC. A 1 MiB sono 35.816 e 35.556. I due scarti coincidono con 155 e 260 repliche. Il volume ritrasmesso è esattamente il numero di repliche per 1.448 B. Questo vincolo sul totale lascia aperta la distribuzione per segmento e nel tempo. Lo stesso conteggio per trame che centra i due GET senza recuperi sottostima di tre segmenti ciascuno dei due GET con recuperi. Nell'ultimo GET un RTO e 229,726 ms di drenaggio della risposta 47 giustificano una cronologia congiunta S4 e ricevitore. Manca l'ora del timeout. L'episodio storico B2 resta distinto, con 526 repliche e READ 42.

Il [replay TCP](tcp-replay.md) distingue cinque casi, compreso il recupero a zero byte in chiusura, e localizza le attese SMB.

[SIM-07C](sim07c.md) mette alla prova le ipotesi con due ARM926, code controllate e controlli diretti di ETH-06.

**In ricezione il NAS ha visto arrivare due volte la stessa coda prima di confermarla. In trasmissione il PC ha visto buchi che si chiudono con dati marcati più tardi dal mittente.** Il primo caso punta al ritardo del riscontro. Il secondo rende più probabile la mancata consegna degli originali rispetto al solo riordino. Nessuna traccia identifica ancora il componente che li perde.

Indagine retrospettiva del 28 dicembre 2026 su TS-419P+, da r3 a H3/P4 e 91 R4 diagnostica, QEMU ARM926 e simulatore. Integra [ETH-06](eth06-coverage.md), [F6](eth06-f6.md) e [SIM-07B](sim07.md#che-cosa-precede-il-recupero-tcp). Le campagne hanno configurazioni diverse. La retrospettiva precede i riscontri della 96 documentati in PHY-01. Nessuna qualifica della stabile 1.90, taratura o cambio di configurazione.

## Quali osservazioni separano i due versi?

[Turno 85](evidence/eth06/f6-86-v1/ack-counters.json), GE0 in RAM, scritture da 64 KiB, MSS 1.448 B. Esclusioni 04, 08 e 15 conservate. Versi dal NAS. Per ciascun socket calcoliamo **S** come incremento di data_segs_out del mittente meno incremento di data_segs_in del ricevitore. Questa differenza conta segmenti. Il deficit geometrico **D** più avanti misura byte.

| Verso | Finestre | Ritrasmissioni | Byte ripetuti | S | DSACK | Fuori ordine | Probe / FastRetrans |
|---|---:|---:|---:|---:|---:|---:|---:|
| RX PC → NAS | 8 | 66 | 24.816 | 0 | 66 | 0 | 66 / 0 |
| TX NAS → PC | 6 | 271 | 382.760 | 271 | 0 | 207 | 7 / 264 |

Zero RTO in entrambi i versi. Probe e FastRetrans sono delta di host, contati una volta per finestra. Sul socket una ritrasmissione può ripetere una parte di un invio aggregato. I contatori comprendono la segmentazione logica. Nel [TCP Linux 6.12.119 del NAS](https://github.com/gregkh/linux/blob/v6.12.119/net/ipv4/tcp_output.c#L1446-L1476) data_segs_out cresce **prima** di queue_xmit. Un deficit può quindi nascere anche prima dell'uscita fisica. Aggregazione, errori e copertura ai bordi vanno controllati prima di interpretare S come perdita.

### RX · Quanto sappiamo del blocco 189?

Nella [finestra 7](evidence/eth06/f6-86-v1/block189.json) il primo ingresso dei 376 B precede la fine del poll di 50,935 µs. Un altro poll termina a +170,690 µs. L'intervallo ricompare a +3.947,170 µs. Il primo ACK cumulativo entra nel driver a +3.992,275 µs, **45,105 µs dopo la copia**, nello stesso poll. Non occorre ipotizzare la perdita sul filo di un primo ACK cumulativo già uscito. Il duplicato può provocare il riscontro.

- Su [512 blocchi](evidence/sim07/v2/chronology.json) il 189 ha l'attesa massima. Per i 15 casi da almeno 1 ms, il 97,45% del tempo cumulativo coda → ACK cade dopo il poll della coda. Picco osservato 38/64. Aumentare il budget NAPI ha scarso fondamento qui. Tutti i 15 hanno avanzamento finale di 65.536 o 59.744 B. Anche 109 altri blocchi hanno questi avanzamenti. La misura arriva a posteriori.
- La sequenza da distinguere è consegna GRO → elaborazione TCP → scelta o rinvio dell'ACK → ingresso nel driver. Verificare chi possiede il socket, backlog, lettura, credito e rilascio. [Linux](https://github.com/gregkh/linux/blob/v6.12.119/net/ipv4/tcp_input.c#L5810-L5845) può rinviare un ACK fino a tcp_release_cb. DelayedACKLost e TCPDSACKOldSent crescono di 66, DelayedACKLocked di zero. Il primo nome segnala dati già coperti, lo zero riguarda il timer. Non identificano la causa del ritardo.
- [Tra due ARM926](eth06-f6.md#lo-stack-originale-genera-la-replica-da-solo) la replica spontanea a 12,502 ms è seguita da DSACK. [Ryzen → ARM926](eth06-f6.md#quale-meccanismo-si-riproduce-nella-direzione-del-blocco-189) mostra direttamente l'armamento a quattro tick, scatto a 4,782 ms, 42 segmenti pendenti per 59.744 B e replica dei byte [65.160, 65.536). Con un solo segmento il controllo arma a 202 tick senza scatto. La mancanza di ACK intermedi può quindi cambiare il timer. Il Marvell è dispensabile per questa riproduzione. Nel 189 manca la traccia del mittente.
- [Secondo mittente su GE1](evidence/eth06/char-94-v1/sockets.json), 148 repliche e 148 DSACK nelle 27 finestre di costo. A domanda libera il [doppio RX 84](eth06-f6.md#che-cosa-spiegano-gro-napi-e-il-carico) raggiunge 616 contro 81 nei singoli sommati. Cinque flussi liberi su sei sfuggono al modello 376/1.448. Conservare separata la saturazione.

### TX · Gli originali sono soltanto in ritardo?

**READ 47, acquisizione fisica 94.** La [cattura Ryzen prima di GRO](evidence/eth06/physical-94-v1/igb.json) contiene 35.553 eventi dati dal NAS, zero sovrapposizioni e nessun arretramento del timestamp TCP del mittente. Il nuovo [estratto relativo](evidence/ritrasmissioni/v1/witness.json) conserva la fine della READ. Ogni intervallo è relativo all'inizio del frame cifrato, estremo destro escluso.

| Buco in byte | MSS mancanti | Byte restanti dopo il buco | Incremento minimo di TSval rispetto al primo salto corrispondente | Rispetto al massimo dei dati oltre il buco già arrivati |
|---|---:|---:|---:|---:|
| [784.816, 797.848) | 9 | 250.864 | 3 | 1 |
| [839.840, 852.872) | 9 | 195.840 | 3 | 1 |
| [970.160, 987.536) | 12 | 61.176 | 3 | 2 |

Il primo SACK segue il salto di 6,570 µs. Dal primo salto arrivano 153 eventi prima del primo riempimento, in accordo con i 153 fuori ordine. Poi 30 segmenti interi colmano i tre vuoti, per 43.440 B, esattamente il delta ritrasmesso dal NAS. Tredici SACK, nessun DSACK. I salti a distanza di 567 e 1.151 µs sono interni a un episodio.

L'[opzione timestamp](https://github.com/gregkh/linux/blob/v6.12.119/net/ipv4/tcp_output.c#L990-L1007) deriva dalla [marca di invio](https://github.com/gregkh/linux/blob/v6.12.119/net/ipv4/tcp_output.c#L1305-L1320). Se gli originali fossero stati marcati in ordine e poi solo sorpassati sulla rete, ci aspetteremmo una marca anteriore o uguale sui riempimenti. Tutti e 30 sono più recenti. Questo favorisce una nuova emissione. TSval è espresso in incrementi del mittente, senza sincronizzare orologi. Non certifica uscita dal MAC, perdita irreversibile, posizione dello scarto o algoritmo di recupero. Nessun originale tardivo osservato sul punto di cattura.

**Peso sull'attesa.** Dal primo salto alla chiusura passano 2,681479 ms. Il segmento terminale da 360 B era già arrivato a +2,294015 ms, 810 ns prima del primo riempimento. Restano **387,464 µs** in cui tutti i byte successivi sono presenti e mancano soltanto quelli nei buchi. La READ dura 79,239 ms fra consegne, di cui 67,099 ms fino al primo dato dopo submit e 2,302 ms dall'ultimo arrivo alla consegna. L'intervallo residuo equivale allo 0,49% della pausa. Il costo causale totale resta ignoto perché il recupero può alterare anche il ritmo precedente. La pausa massima è sulla READ 30, 113,429 ms, di cui 101,850 prima del primo dato. Il [controllo sulle altre 48 READ](evidence/sim07/v2/episodes.json) non mostra un picco eccezionale prima dei buchi.

### B2 · Che cosa spiegano le 526 ritrasmissioni?

Nel [GET Direct120 da 49 MiB](evidence/eth06/live-92-v1/physical.json), READ da 1 MiB, profondità 1, risultano 36.071 segmenti dati emessi dal TCP del NAS e 35.545 entrati nel TCP del PC. **S = 526**, 35 fuori ordine. I byte inviati meno le repliche coincidono con i byte ricevuti. **D = 526 × 1.448 − 761.648 = 0**. Con segmenti al massimo di un MSS questo esclude code corte nel totale ripetuto. I 35 fuori ordine contano dati sopraggiunti oltre un vuoto. Non quantificano i segmenti persi.

Il proxy offre un secondo riscontro. Fra i due bordi B2 si contano 49 × 1.048.712 + 17 × 129 + 208 + 248 + 180 = **51.389.717 B**. Sommando i segmenti necessari a ciascun frame separato si prevedono 49 × 725 + 20 = 35.545 segmenti. Nel riferimento B1-r3 i frame da 129 B sono dieci e tornano i 35.538 osservati. Fra le READ 41 e 42 si trova un frame da 129 B in B1 e nessuno in B2. La corrispondenza dei totali ammette compensazioni fra aggregazioni e tagli. Non identifica il contenuto dei controlli cifrati.

Sulla READ 42, dei 307,429 ms fra consegne, 67,664 precedono l'intestazione dopo submit e 237,460 riguardano il frame al proxy, contro 9,505 di mediana e 12,677 di secondo massimo. Crediti minimi 8.176. Un timeout e un recupero nei [due campioni distanti 6,922 s](evidence/sim07/v2/witness.json). I 210 ms sono l'RTO ai bordi, gli 11 ms decorrono dallo scatto. Compatibilità temporale, senza attribuzione alla 42. Nessuna prova che 526 sia una singola raffica, né che la traccia 94 descriva questo GET.

**Controllo storico.** [209 GET su 85 socket](evidence/eth06/live-92-v1/history.json), 27 gruppi, 42 socket positivi per 5.972 ritrasmissioni. Gli otto senza ricevitore restano fuori dal confronto. Nei 77 bilaterali si hanno 4.089 ritrasmissioni e S complessivo 4.092. In 43 casi entrambi zero, in 31 entrambi positivi e uguali. Negli altri tre S supera di uno le repliche e rimangono 180 B di differenza per socket. Preservare questi residui ai bordi. Tutti i 34 positivi hanno fuori ordine, nessuno dei 43 negativi lo ha. Solo cinque gruppi contengono entrambi gli stati. I blocchi di cinque GET condividono un delta.

## Quale altra attività compare nelle finestre TX?

**Il traffico che arriva al PC merita il primo controllo di isolamento.** Nelle 72 finestre storiche in RAM GE0 → Ryzen esaminate, tutte le 446 ritrasmissioni si concentrano nelle 12 con più di 500 pacchetti di differenza fra interfaccia PC e socket di prova. Dieci di quelle dodici sono positive. La differenza S coincide con le ritrasmissioni in ogni finestra. Questo incrocio manca per il GET B2.

| Differenza pacchetti | Finestre con eventi | Socket | MiB | Repliche / 10.000 segmenti originali stimati |
|---|---:|---:|---:|---:|
| 19–431 | 0/60 | 63 | 1.832 | 0 |
| 858–5.332 | 10/12 | 17 | 336 | 18,04 |

Il [riepilogo per finestra](evidence/ritrasmissioni/v1/report.json) include F1 nativo (4), singolo (1), multi (2), repliche (16), turni 83 (5), 84 (4), 85 (6) e caratterizzazione 94 (34). Solo TX GE0 ammessi nei lotti selezionati. Un gruppo simultaneo conta una volta. Si sottrae al minimo incremento rx_packets rilevato sulla NIC PC la somma di segs_in dei socket di prova sul PC, inclusi i riscontri nel bidirezionale. Le finestre dei socket possono essere sfalsate. Si stimano gli originali sottraendo le repliche da data_segs_out.

Controllo in byte per ogni coppia di estremi, prendendo il minimo nel gruppo. Da rx_bytes PC meno tx_bytes NAS si sottraggono 66 B per unità di differenza fra rx_packets PC e tx_packets NAS, ipotizzando Ethernet, IPv4 e TCP con timestamp. Il [driver Marvell](https://github.com/gregkh/linux/blob/v6.12.119/drivers/net/ethernet/marvell/mv643xx_eth.c#L1008-L1022) conta anche invii aggregati. Il residuo corretto varia da −21.103 a 506.016 B nel primo gruppo e da 1.031.122 a 6.782.218 B nel secondo. Valori negativi mostrano il limite di bordi e intestazioni ipotizzate. La differenza suggerisce traffico concomitante, senza identificarne sorgente o simultaneità con i buchi.

**Controllo a pari domanda.** Restano 18 finestre da 32 MiB a 4 MiB/s aggregati, durata nominale 8 s. Sopra 500 si trovano eventi in 3/4 singole e 5/5 doppie. Sotto, 0/6 e 0/3. Quindi 8/9 contro 0/9. All'interno di una coppia il periodo per flusso raddoppia, da 15,625 a 31,25 ms. Per confrontare le attese tenere separate le geometrie.

**Limiti della correlazione.** La soglia è esplorativa, scelta dopo aver visto F1, 85 e 94. Le cinque finestre 83 lette dopo la scelta sono tutte negative e sotto soglia. A 250 pacchetti si hanno 10 positive su 15 sopra soglia, a 1.000 si perde una positiva, a 2.000 quattro. Tutti i casi sopra 500 provengono da F1 e 85. Epoca, carico, durata, rete, profilo e sonde cambiano insieme. Nelle [repliche F1](evidence/eth06/repeats-v1/blocks.json) il braccio A del primo blocco supera la soglia senza eventi, B e C ne hanno 7 e 23, D zero. Nei tre blocchi seguenti nessun evento TX. Anche senza repliche il braccio B raggiunge 50,409 ms tra progressi RX contro 40,862 ms con sette repliche. Non usare il residuo come allarme o stima del traffico estraneo. Una congestione verso il PC, un limite della sua ricezione o una perdita precedente alla NIC PC restano alternative.

### I dati sono arrivati al MAC del NAS?

**Il bilancio complessivo del turno 85 è coerente con il passaggio delle copie e degli originali al MAC.** Si riusa la [verifica TSO](evidence/eth06/seg-v1/observations.json) sui contatori esterni del guardiano. Dal delta good_octets_sent sottrarre tx_bytes, 66 B per ogni trama MAC in più rispetto ai pacchetti driver e 4 B di FCS per trama MAC. L'ipotesi riguarda le intestazioni replicate in segmentazione. Con scritture allineate da 64 KiB su 32 MiB il riferimento è 512 × 45 = 23.040 segmenti interi.

| Posizione 85 | Repliche | Trame MAC TX valide | Trame da 1.024 B in su, entrambi i versi | Residuo driver → MAC B |
|---|---:|---:|---:|---:|
| 01 | 0 | 23.917 | 23.085 | 36 |
| 02 | 99 | 24.024 | 23.184 | 18 |
| 03 | 26 | 23.957 | 23.111 | 0 |
| 14 | 33 | 23.943 | 23.117 | 18 |
| 16 | 80 | 23.977 | 23.162 | 18 |
| 17 | 33 | 23.895 | 23.111 | 18 |

Nei tre singoli il contatore delle trame grandi varia di +99 e +26 rispetto a 01. Nei doppi, sottratti 23.040 e le repliche, restano 44, 42 e 38. La somiglianza è descrittiva. Le code corte, il controllo e le trame ricevute impediscono la corrispondenza uno a uno. Nei sei intervalli esterni di 11,43–13,82 s nessun errore interno di trasmissione MAC, tx_errors o tx_dropped. In 02 crescono di 12 gli rx_discard **sul NAS**, negli altri cinque di zero. Non sappiamo se comprendano ACK.

**Controllo indipendente degli estremi.** Sugli 80 flussi RAM nessun incremento dei sei campi RX del PC per CRC, scarti, errori, FIFO, missed e overrun, né di collisioni, scarti, errori o FIFO TX sul NAS. Anche InCsumErrors, TCPBacklogDrop, TCPSpuriousRTOs, TCPSpuriousRtxHostQueues e dropped nei campioni globali dei due host restano invariati. I campioni condivisi non sono repliche indipendenti. La [semantica Linux](https://docs.kernel.org/networking/statistics.html#struct-rtnl-link-stats64) consente a rx_packets di includere dati scartati dopo l'ingresso. Anche gli scarti locali possono contribuire al residuo. I [contatori igb di riferimento](https://github.com/torvalds/linux/blob/v7.0/drivers/net/ethernet/intel/igb/igb_main.c#L6347-L6478) non coprono ogni punto di perdita. Il sorgente upstream non attesta il binario Ubuntu.

Per questi sei casi una perdita massiva non compensata fra conteggio del driver e MAC è poco plausibile. Mancano l'identità delle trame, il filo e le code intermedie. [Le raffiche convergenti su una porta](https://www.cisco.com/c/en/us/support/docs/switches/catalyst-9300-series-switches/225791-frequently-asked-questions-output.html) sono un meccanismo documentato anche con banda media bassa. La topologia e gli scarti di un apparato intermedio qui non sono attestati. Il riscontro del turno 85 non localizza B2 o la READ 47.

## Quali firme aritmetiche si spostano?

**D = 1.448 × numero di ritrasmissioni − byte ritrasmessi.** Per una singola READ cifrata senza padding, 64 B di testata SMB2, 16 di risposta, 52 di trasformazione e 4 di Direct TCP aggiungono 136 B. Con allineamento al frame e MSS 1.448, si ottengono queste previsioni.

| READ | Frame B | Coda B | D per coda B |
|---|---:|---:|---:|
| 120 KiB | 123.016 | 1.384 | 64 |
| 1 MiB | 1.048.712 | 360 | 1.088 |
| 8 MiB | 8.388.744 | 480 | 968 |

**Riscontro sul GET 94.** Tutte le 49 risposte piene terminano con 360 B. In 48 il solo segmento corto è quello finale. Nella prima si vedono anche 56 e 1.392 B che insieme valgono un MSS. I tre buchi della 47 iniziano dopo 542, 580 e 670 MSS. Nessuno interseca la coda o comincia a un multiplo esatto di 65.535 o 65.536 B. È una conferma retrospettiva della geometria di emissione in un GET. In questo caso le ripetizioni riguardano intervalli interni.

**P0 e SIM-06.** Nelle [sei finestre r2–r7](evidence/eth06/retrospective-v1/p0.json) D vale 576, 704, 640, 320, 192 e 512 B. Con sole code da 1.384 e segmenti pieni corrispondono a 9, 11, 10, 5, 3 e 8 code. Anche 1.416 o 1.432 sono soluzioni. Tutti e sei i delta ACK ammettono la partizione in unità da 123.016 e 129 B, compatibili con controlli PENDING. Tutti gli otto delta in ingresso sono multipli di 169. I bordi interni, circa 50 s su 60, possono tagliare richieste e risposte. Mancano MSS misurato e READ individuali. Samba 4.22.11 può avanzare parzialmente nei vettori dopo sendmsg. [Ricostruzione e alternative](eth06.md#che-cosa-spiegano-i-64-byte-di-scarto-nello-storico).

| Limite SMB concorrente | Protocollo | Con eventi / continui | D zero fra positivi | D positivo multiplo di 64 |
|---|---|---:|---:|---:|
| 120 KiB | SMB | 31/48 | 13 | 18 |
| 8 MiB | SMB | 57/66 | 56 | 0 |
| 120 KiB | NFS | 43/46 | 3 | 2 |
| 8 MiB | NFS | 52/58 | 2 | 3 |

[Censimento di 38 pacchetti](evidence/eth06/retrospective-v1/population.json), 221 flussi, tre discontinui esclusi. P0 è incluso. Tutti i 18 positivi SMB con D non nullo a 120 KiB sono compatibili. Il singolo residuo SMB a 8 MiB è 488 B. In [r4/C2](evidence/eth06/retrospective-v1/r4.json) due su 37 danno invece 968 B. La firma discrimina la geometria meglio della causa.

### Cambiando un solo parametro si sposta la replica?

- [TCP cadenzato](eth06.md#le-ritrasmissioni-seguono-la-fine-della-scrittura). 32, 64 e 128 KiB producono medie di 912, 376 e 752 B. Due scritture da 32 KiB danno 912 B in un solo evento. Il successivo controllo 48+16 contro 16+48 KiB è fermo prima del primo trasferimento. Nessun verdetto.
- [QK-TCP controllato](eth06.md#qk-tcp-serve-il-marvell-per-produrre-la-stessa-firma). Nessun evento in 9 riferimenti, 7/9 con ACK trattenuto e DSACK, 9/9 con scarto deliberato senza DSACK. I 376 B compaiono in entrambi i meccanismi. Cambiando il totale sintetico da 123.016 a 123.080 B le code ripetute passano da 1.384 a 1.448 B nei casi positivi. Questo spostamento è già riprodotto senza Marvell.
- [Samba ARM926](eth06.md#quanto-si-trasferisce-a-samba). A MTU 1488 il proxy usernet senza timestamp né scala consente MSS 1.448. In 9 risposte su 10 il taglio interno è a 65.535 B, cioè 45 MSS + 375 B. A MTU 1500 cambia anche MSS, 1.460 B, e il taglio scompare. Nessuna replica Samba in queste prove.

**Nuovo confronto sulle tracce [W02](eth06.md#finestra-tcp-e-taglio-interno-alla-risposta), [W03](eth06.md#che-cosa-succede-appena-sotto-e-sopra-22-mss) e [W04](eth06.md#quanto-credito-resta-dopo-due-gruppi-di-segmenti).** Per la seconda READ, stesso payload 122.944 B e totale 123.080 B, si osserva in W02 quanto segue.

| Finestra B | Primo taglio B | Ultimo segmento B |
|---:|---:|---:|
| 65.535 | 65.535 | 1.073 |
| 49.152 | 49.152 | 80 |
| 32.768 | 64.624 | 1.448 |
| 65.535 al ritorno | 65.535 | 1.073 |

La dimensione della READ resta fissa, la coda cambia e ritorna al valore iniziale. Il primo modello di W03 fallisce a 31.728 B (0/9). Il modello successivo usa P = 2 × MSS × floor(W / (2 × MSS)). Se W − P è minore di MSS prevede il primo taglio a W + P, altrimenti a W, fuori dai casi di uguaglianza. Sulle READ 2–10 di dodici connessioni il taglio coincide **108/108**, di cui 72 usate nello sviluppo e 36 di verifica originaria W04. Per l'ultimo segmento, invece, il resto del solo frame funziona **12/108** e il resto dopo quel primo taglio **34/108**, contando resto zero come MSS pieno. Ulteriori tagli spostano la coda. Le due verifiche dell'ultimo segmento sono retrospettive. Non identificano sendmsg, SKB o repliche. [Dati e modelli per ogni risposta](evidence/ritrasmissioni/v1/report.json).

**Controllo entro la stessa connessione.** Abbinando le READ 2/9, 3/8, 4/7 e 5/6 si hanno 48 coppie con identico payload, MSS, W e primo taglio. In **15/48** cambia la coda. A W = 49.152 B la READ 2 da 122.944 B termina con 80 B. La 9 aggiunge un taglio a 98.304 B e termina con 160 B. Conta quindi anche la storia dei tagli successivi.

## Come si collegano pause, instabilità e recupero?

| Passaggio storico | Osservazione | Interpretazione |
|---|---|---|
| [r3, pilota H e U](performance.md) | H con file residenti, 492 RetransSegs e zero letture MD. U sullo stesso inode, 1.371 RetransSegs. | Contatori globali NAS su finestre esterne, impossibile assegnarli a SMB, NFS o alla pausa. |
| [H3 r5](evidence/eth06/retrospective-v1/r5.json) | 9/12 con eventi, D zero, correlazione lineare fra ritrasmissioni per MiB e pausa massima 0,0025. | Nessun buon predittore lineare in quel campione. |
| [MEM-03](evidence/eth06/retrospective-v1/mem03.json) | Nel secondo controllo otto positivi con fuori ordine, senza DSACK o RTO, massimo all'avvio o 2→3. Quattro negativi con massimo 4→5. | Nel primo controllo anche quattro positivi hanno massimo 4→5. Posizione e fase sono da conservare. |
| [F6 92–94](eth06-f6.md#le-pause-smb-richiedono-ritrasmissioni) | Otto GET guest completi, 421.195 osservazioni confrontate, pause fino a 1,48 s senza replica dati server. | Le attese possono precedere la produzione dei dati. Separare i duplicati delle richieste nel verso inverso. |
| [SIM-07 e 07B](sim07.md) | Con 1 MiB calano le pause in 36/36 confronti simulati contro 8 MiB. B04 sbaglia l'effetto del check. B05 riduce l'errore nel guest condizionando sul costo MD isolato. | La cadenza può migliorare senza guadagno di banda. Nessun trasferimento automatico sul silicio. |

**Ricalcolo del 19 dicembre.** Sui [dati r3](https://github.com/LoreXaI/Revival-OS/blob/0ea0fb6d0878aec0d1acbad93f36747f1f4ec789/docs/evidence/v1.91-rc1/smb-server-data/physical-idle-controls.json) e sul registro dei completamenti NFS da 1 MiB, durante il massimo intervallo fra incrementi del file SMB si ottiene quanto segue.

| Caso | Intervallo SMB osservato | NFS completati | MiB/s nell'intervallo | Massimo fra completamenti interni |
|---|---:|---:|---:|---:|
| H | 13,500008 s | 472 MiB | 34,963 | 128,653 ms |
| U | 9,899998 s | 265 MiB | 26,768 | 413,497 ms |

Clock monotono PC. Nei due arresti a scadenza, origine SMB = inizio comune + 25 s − durata SMB. Contati i completamenti in (inizio, fine]. Usando solo l'involucro esterno della chiamata si ottengono 471–472 in H e 265 in U. Includendo gli estremi nel calcolo del silenzio NFS i massimi rimangono identici. Il file SMB è campionato ogni 100 ms. Anticipando separatamente i due bordi fino a un campione nominale si ottengono 469–476 e 263–267 completamenti. È una sensibilità alle letture del file, separata dall'incertezza d'avvio. La precisione di calcolo non identifica l'istante di consegna sul filo. NFS progredisce durante la pausa, escludendo un arresto uniforme del servizio per tutto l'intervallo.

**Retroazione possibile.** Nel [modello a un core](evidence/sim07/v2/tcp.json) un ritardo uniforme può far scadere la sonda RX. In TX serve anche sorpasso o perdita per generare il buco. La ripetizione aggiunge lavoro al passo successivo. Su 130 combinazioni, al 99% e costo base un evento aggiuntivo per verso si riassorbe entro un secondo. La coda continua a crescere a fine osservazione al 99,95% oppure al 99,9% con costo ×8. Nello stress TX ridurre le raffiche porta i recuperi da 55 a 44 ma il lavoro complessivo servito da 7,924 a 6,530 MiB equivalenti CPU. Nessun guadagno aggregato nei 448 confronti di fase. Sono ipotesi di costo. Il [segnale storico](evidence/sim07/v2/signals.json) anticipa 16 inizi su 30 con 79 falsi allarmi. Mancano prezzo marginale, ordine temporale e crescita dell'arretrato sul NAS per attribuire l'instabilità a questo circuito.

## Quali precedenti esterni sono trasferibili?

La ricerca storica esterna e la revisione indipendente distinguono tre meccanismi documentati. Nelle fonti esaminate manca una diagnosi comune di tutte le campagne. L'ipotesi di una produzione cifrata a raffiche riguarda i GET. Le repliche in RAM senza Samba e quelle spontanee senza Kirkwood ne circoscrivono il ruolo.

- **TCP.** [DSACK, 2000](https://www.rfc-editor.org/rfc/rfc2883.html#section-5) documenta anche duplicati dopo riordino. [Eifel, 2003](https://www.rfc-editor.org/rfc/rfc3522.html#section-3) confronta sul mittente la marca della replica col timestamp restituito dal primo ACK valido. L'analisi di TSval sul ricevitore della 47 non esegue quel test. [RACK-TLP, 2021](https://www.rfc-editor.org/rfc/rfc8985.html#section-7.2) distingue la scadenza di sonda da RTO e prevede un margine facoltativo per un segmento pendente. Nel [2023](https://lists.openwall.net/netdev/2023/09/06/182) è stato proposto di accorpare ACK durante il trattamento del backlog. Il percorso esiste in 6.12.119, abilitato di default nel [sorgente](https://github.com/gregkh/linux/blob/v6.12.119/net/ipv4/tcp_ipv4.c#L3652). Mancano lo stato effettivo e la prova che il 189 vi sia passato.
- **Samba.** La [storia della coda di invio](https://www.mail-archive.com/samba-cvs@lists.samba.org/msg88257.html) separa avanzamento dei vettori e invio. In 4.22.11 [firma o cifratura escludono il percorso sendfile](https://github.com/samba-team/samba/blob/samba-4.22.11/source3/smbd/smb2_read.c#L329-L339). La [coda ordinaria](https://github.com/samba-team/samba/blob/samba-4.22.11/source3/smbd/smb2_server.c#L4496-L4636) gestisce invii parziali e attende la scrivibilità quando necessario. Il [limite READ](https://www.samba.org/samba/docs/4.22/man-html/smb.conf.5.html) è un massimo negoziato. Una READ non determina la dimensione di una chiamata o di una raffica. L'applicazione può modulare il rischio di contesa e la visibilità delle pause.
- **Kirkwood.** Le [segnalazioni del 2014](https://bugs.debian.org/764162), la [pubblicazione differita del primo descrittore TSO nel 2015](https://lists.openwall.net/netdev/2015/10/18/21) e la [correzione dei frammenti corti disallineati nel 2016](https://lists.openwall.net/netdev/2016/01/26/51) riguardano corruzione. Il [driver 6.12.119](https://github.com/gregkh/linux/blob/v6.12.119/drivers/net/ethernet/marvell/mv643xx_eth.c#L744-L875) esaminato usa già tx_index e una barriera prima del primo descrittore. Scartata la proposta di riapplicare quelle correzioni. Un altro difetto richiederebbe una traccia specifica.

## Come distinguere le cause e intervenire?

Ordine proposto per continuare offline con QK-TCP. Nessuna nuova campagna avviata.

1. **TX e percorso condiviso.** Confrontare a parità di MSS, sorgente, dose e fase un flusso isolato, un concorrente verso la stessa uscita virtuale e un concorrente verso un'altra uscita a pari lavoro CPU. Confrontare anche ingresso PC carico con traffico su altra coda. Registrare per intervallo relativo primo invio, uscita dalla coda, pre-GRO, SACK, decisione di recupero e copia. Se l'originale sparisce prima dell'uscita, verificare accodamento, TSO e completamento. Se sparisce fra uscita e ingresso, discriminare congestione della porta, collegamento e scarti NIC prima di provare isolamento o pacing. Se riappare con marca vecchia e DSACK, studiare il riordino. La riproduzione virtuale non localizza lo scarto fisico.
2. **RX e lettore.** A pari programma del mittente, alternare lettore pronto e ritardato nel guest. Incrociare anticipo ACK intermedio, stato del socket, fine GRO, backlog, rilascio, timer e DSACK. Se l'attesa nasce nel lettore, ridurre il lavoro sotto possesso del socket. Se nasce prima di TCP, verificare la consegna dei gruppi. Un solo segmento pendente è un controllo del timer. Preservare i recuperi necessari sotto perdita reale.
3. **Geometria.** Per separare finestra e produzione, fissare prima la READ e cambiare solo W, poi fissare W e variare il payload di 64 B. Usare ritorno al riferimento e prima READ separata. Registrare tutti i tagli, ritorni parziali di sendmsg, finestra elaborata dal mittente, cwnd, byte in volo e accodati. Sullo stesso intervallo distinguere scarto interno, scarto terminale e ACK trattenuto. Accettare una previsione sulla replica solo se segue i byte ripetuti. Una serie senza repliche qualifica soltanto la segmentazione.
4. **Beneficio.** Misurare a pari offerta pause per READ, progressione di entrambi i servizi allo stesso tempo, CPU, arretrato e drenaggio. Scartare interventi che spostano la pausa sul concorrente o alterano integrità, protezioni e copertura. Per la continuità SMB il limite 1 MiB resta da qualificare separatamente. Nessuna indicazione per spegnere TSO, modificare NAPI, disabilitare TLP o introdurre regolazione automatica. [Precedente veto IRQ](eth06.md#controprova-fisica-su-ge0-verso-ryzen).

## Riproduzione e provenienza

Ramo sperimentale, base aeb95f7, metodo di main 6e61704. Dal percorso tools/kirkwood-sim eseguire il replay pubblico. La verifica privata richiede gli archivi originali e Python del simulatore con pexpect per gli import del decoder. Usare il virtualenv MkDocs solo per il sito. Il replay non interroga il dispositivo.

~~~sh
python3 -B -m sim07b.retrans | cmp - ../../wiki/docs/testing/evidence/ritrasmissioni/v1/report.json
python3 -B -m unittest sim07b.test_retrans
~~~

[Testimone anonimo e impronte originali](evidence/ritrasmissioni/v1/witness.json) · [Risultati](evidence/ritrasmissioni/v1/report.json) · [Manifesto e replica privata](evidence/ritrasmissioni/v1/manifest.json) · [SHA-256](evidence/ritrasmissioni/v1/SHA256SUMS.txt). Gli estratti sono sufficienti per il ricalcolo pubblico. Per controllare gli eventi non estratti servono i grezzi. Le sintesi originali rimangono in [SIM-07](sim07.md) e [F6](eth06-f6.md). Un eventuale trasferimento sul registro di main spetta al responsabile dell'integrazione.
