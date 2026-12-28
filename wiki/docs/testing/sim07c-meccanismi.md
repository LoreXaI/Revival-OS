# SIM-07C · Come distinguere le firme TCP?

**Le firme da 376 e 1.448 B con DSACK hanno un meccanismo comune dimostrato in ARM926. Il rapporto 526 = 35 × 15 + 1 ammette più storie di perdita. Il passo di 16 compare sia alla produzione sia alla ricezione per ragioni distinguibili.** Ricerca del 28 dicembre 2026, experimental/kirkwood-sim, de81400. I risultati riguardano il laboratorio virtuale e la rilettura di archivi. Per l'effetto sul servizio, il percorso Ethernet e la proposta a B vedere [SIM-07C](sim07c.md). Per le partizioni numeriche vedere il [report completo](evidence/sim07c/v1/report.json).

## Dove nasce il passo di 16 sul Ryzen?

Nel solo GET 94 ON, la [sonda](https://github.com/LoreXaI/Revival-OS/blob/c18f8df/tools/kirkwood-sim/qk01/eth06/peer92/observer.c#L36) legge il clock del kernel all'ingresso di napi_gro_receive per i dati e a net_dev_start_xmit per i riscontri. La prima marca segue l'arrivo sulla scheda e il DMA. La seconda precede la ricezione del riscontro sul NAS. A 1 Gbit/s con timestamp TCP, 1.448 B più 90 B di intestazioni e occupazione Ethernet danno 12,304 µs. Sedici trame occupano 196,864 µs e fra prima e sedicesima marca equidistante passano 184,560 µs. In 100 µs entrano al massimo nove di queste marche. Il [flusso fisico](evidence/eth06/physical-94-v1/igb.json) ha payload massimo 1.448 B e nessun evento multi-GSO. Il lavoro già arrivato può essere consegnato al software molto più rapidamente.

G12 usa [35.526 eventi nelle 49 risposte](evidence/sim07c/v1/gro.json) su 35.553 dati del server. Il massimo pre-GRO nel tratto 640–704 KiB è 16 in 48 risposte e 15 nella READ 47 per tutte le ampiezze provate da 20 a 181,837 µs. Il tratto fu scelto a posteriori. In 745 delle 784 porzioni da 64 KiB il massimo a 100 µs è 16. Estendendo la ricerca all'intera risposta cambia il risultato.

| Finestra mobile | READ con picco 16 | Estremi dei picchi |
|---|---:|---:|
| 10 µs | 7/49 | 13–16 |
| 20 µs | 40/49 | 16–23 |
| 50 µs | 33/49 | 16–27 |
| 100 µs | 20/49 | 16–32 |

Il picco della READ 47 intera è 18. Le READ 15 e 45 raggiungono 30 e 32. L'autocorrelazione degli intervalli raggiunge il massimo fra i ritardi da 1 a 80 eventi a passo 16 in tutte le risposte. La soglia fra i due gruppi di intervalli su scala logaritmica è 12,057 µs, ricavata dalle prime 24 READ senza vincolare il numero di eventi. Si separa quando il delta la supera e si escludono i due gruppi estremi di ciascuna risposta.

| READ | Gruppi interni | 14 eventi | 15 | 16 | Oltre 16 | Mediana fra inizi |
|---|---:|---:|---:|---:|---:|---:|
| 1–24 | 1.168 | 107 | 260 | 705 | 5 | 191,997 µs |
| 25–49 | 1.190 | 115 | 244 | 762 | 3 | 191,932 µs |

I **181,837 µs** sono la mediana dei massimi silenzi nel prefisso dei 48 controlli. Cambiando domanda, 2.129 dei 2.358 intervalli fra inizi cadono entro ±2 µs da 192 µs, solo 6 attorno a 184,560 e 20 attorno a 196,864. I gruppi da 14, 15 e 16 hanno mediane di 190,987, 191,058 e 192,592 µs. I tre salti della READ 47 si vedono dentro i gruppi, dopo 690, 770 e 810 ns dal dato precedente. La sonda da sola non può datare uno scarto sul filo.

### Quale meccanismo del driver è compatibile?

Il [lotto di refill igb](https://github.com/torvalds/linux/blob/v7.0/drivers/net/ethernet/intel/igb/igb.h#L191-L192) governa il rifornimento dei descrittori. Il [ciclo di ricezione](https://github.com/torvalds/linux/blob/v7.0/drivers/net/ethernet/intel/igb/igb_main.c#L8459-L8570) può continuare a consegnare SKB. Una previsione più specifica viene dalla [moderazione dinamica multivettore](https://github.com/torvalds/linux/blob/v7.0/drivers/net/ethernet/intel/igb/igb_main.c#L5458-L5510) in Gigabit. Se il massimo delle medie RX e TX è 1.514 B, sommando 24 e dividendo per due si ottiene 769. La [maschera di scrittura](https://github.com/torvalds/linux/blob/v7.0/drivers/net/ethernet/intel/igb/igb_main.c#L6680-L6707) lascia 768. Con il campo EITR 14–2 in µs documentato per [Intel I211, §8.7.14](https://cdrdv2-public.intel.com/333017/333017%20-%20I211_Datasheet_v_3_4.pdf#page=296) si ottengono **192 µs**, circa 15,60 trame a piena linea. È una previsione condizionata. Un inventario Ryzen precedente riporta igb e rx-usecs e tx-usecs pari a 3, modalità dinamica. Nel turno 94 mancano modello esatto della scheda, numero di vettori effettivi, modalità e registro attivi. A vettore singolo il ramo cambia. Il dato privilegia la verifica della cadenza temporale rispetto a un tetto rigido di refill.

### Il ritmo passa agli ACK?

G13 allinea [gli ACK del Ryzen](evidence/sim07c/v1/windows.json) sul medesimo clock. Fra due inizi consecutivi si richiede un solo ACK, successivo o simultaneo all'ultimo dato del gruppo, con avanzamento esattamente dal primo byte alla fine dei dati contigui a MSS pieno.

| Dimensione | Corrispondenze esatte | Totale |
|---|---:|---:|
| 14 | 205 | 222 |
| 15 | 468 | 504 |
| 16 | 1.436 | 1.467 |

Nella READ 47 coincidono 35/36 prima del gruppo col primo salto, poi 1/15. Un vuoto può bloccare da solo l'avanzamento cumulativo. Solo 39 gruppi interni contengono almeno due ACK a distanza ≤20 µs. **Il PC riscontra spesso un gruppo intero con un ACK.** La compressione di una serie di ACK durante il ritorno richiede anche i tempi al NAS. Per chiudere il circuito servono poi credito effettivamente liberato, stato TCP, produzione e tempi delle nuove emissioni.

**Verifica del modello.** SIM-07B usa il clock pre-GRO per prefissi ed episodi del PC. In SIM-07C physical, progress, tso, gro e ackclock lo usano per collocare dati e riscontri locali. Nessuna conversione di questi delta in arrivi fisici o costo CPU Kirkwood. Il modello a slot path separa porta e servizio RX, ma non dettaglia DMA e ACK di ritorno. G13 aggiunge una simulazione separata con linea, disponibilità descrittori, completamento DMA a 1 µs, servizio a 800 ns per trama, refill, ACK per gruppo o anche ogni due dati e credito restituito al mittente. Ipotesi di sensibilità, senza calibrazione del controller.

- A credito di 32 MSS e ring 64, passando da 0 a 96, 192 e 256 µs di intervallo minimo, il massimo rilascio con ACK per gruppo passa da 1 a 8, 16 e 22. A 192 µs cambiare il lotto di refill fra 1, 8, 16 e 32 conserva la distribuzione. Ring da otto, prima perdita alla decima trama. Il simulatore interrompe questo confronto al primo scarto.
- A servizio immediato, trattenere i riscontri inversi fino al successivo multiplo di 192 µs porta il picco di ritorni in 20 µs da 2 a 16. Ciascuno libera un MSS. Con il solo drenaggio periodico basta un ACK a liberarne 16. Le due cause producono la stessa punta di nuove immissioni nella coda del mittente. Con produzione ogni 350 µs la concentrazione sul ritorno scompare. La linea rimane seriale.

## Il mittente può produrre autonomamente il 16?

Anche il mittente virtuale presenta un confine mobile. G11 usa [undici sessioni Samba cifrate](evidence/sim07c/v1/half.json) ARM926, 8139cp e proxy usernet senza timestamp, scala o SACK. Si contano trame TX fra due ingressi visibili. Su 99 READ dalla seconda alla decima le prime due raffiche seguono entrambe K = floor(W / (2 × MSS)). Nel vecchio W02–W03 si ritrovano 72/72. Le undici prime READ di G11 iniziano tutte con 5, 5, 10. Nessun byte ritrasmesso. La taglia cambia insieme alla MTU, distinta dalla prova G6 sul buffer.

| W annunciata in B | MSS effettivo in B | Prime due raffiche | Terza |
|---:|---:|---|---|
| 46.208 | 1.448 | 15, 15 | 2 |
| 46.336 | 1.448 | 16, 16 | 32 |
| 46.464 | 1.448 | 16, 16 | 33 in 8/9 |
| 46.336 | 1.200 | 19, 19 | 36–39 |
| 46.336 | 1.024 | 22, 22 | 2 |

Il contrasto a 32 MSS meno 128 B e a 32 MSS esatti sposta 15 a 16 per tutti e tre gli MSS. Un 16 costante spiega 54/99, un terzo della finestra 0/99. La previsione secondaria del primo taglio riesce 95/99 incluse 27 assenze attese. La [mezza finestra](https://github.com/gregkh/linux/blob/v6.12.119/include/net/tcp.h#L728-L747) dipende da max_window. Un massimo precedente di 65.535 B porta l'obiettivo da 16 a 22. La [quota di congestione e il rinvio TSO](https://github.com/gregkh/linux/blob/v6.12.119/net/ipv4/tcp_output.c#L2181-L2275) agiscono separatamente. Con cwnd 32 e 24 in volo restano otto segmenti. Il divisore interviene nel test di rinvio. Con 17.376 B disponibili la soglia è superata per divisore 3 e mancata per 2. Il valore 3 è predefinito, il runtime del NAS manca. [Pacing, RTT minimo e limiti GSO](https://github.com/gregkh/linux/blob/v6.12.119/net/ipv4/tcp_output.c#L2020-L2051) possono stringere ancora il limite.

Per la [geometria SMB storica](ritrasmissioni.md) i 136 B di involucro lasciano code da 1.384, 360 e 480 B per 120 KiB, 1 MiB e 8 MiB allineati. A 120 KiB, 18/18 deficit positivi SIM-06 multipli di 64. I sei delta ACK P0 ammettono unità da 123.016 e 129 B, otto ingressi sono multipli di 169 B. Nessuna decodifica univoca dei controlli. In 9/10 risposte virtuali taglio a 65.535 B, 45 MSS più 375 B. Nel 94 osservate 49 code da 360 B. I frammenti SKB disallineati fino a 8 B sono un'altra grandezza.

W02–W04 prevedono il primo taglio 108/108 volte, la coda da sola geometria 12/108 e con il primo taglio 34/108. Nelle 15 coppie discordanti su 48, in otto cambia prima l'alternanza RX/TX, nelle altre sette cambia subito una lunghezza TX. A 96 KiB il bordo RX recente migliora la previsione su W04 da 22/36 a 32/36 ma solo in due connessioni su quattro. Fallisce il criterio primario. Prima della divergenza non separa i membri ancora uguali. Servono [avanzamenti parziali di sendmsg e ritorno alla scrivibilità](https://github.com/samba-team/samba/blob/samba-4.22.11/source3/smbd/smb2_server.c#L4790-L4955), carico del socket, [autocorking](https://github.com/gregkh/linux/blob/v6.12.119/net/ipv4/tcp.c#L706-L751), [TSQ e completamenti](https://github.com/gregkh/linux/blob/v6.12.119/net/ipv4/tcp_output.c#L2621-L2667) collegati alle sequenze.

## Quando 376 e 1.448 B condividono il timer?

Le scritture allineate da 32, 64 e 128 KiB lasciano 912, 376 e 752 B. Due da 32 hanno prodotto 912 B. Sul collegamento diretto verso i3 la famiglia RX rimane presente. I confronti GE0 LAN / GE1 diretta nei turni 83, 84 controllato, 84 libero, 84a simultaneo e singolo danno rispettivamente 22/24, 2/5, 82/81, 313/303 e 28/53 repliche RX, zero TX. Nel 94 GE1 registra 148 copie, 55.648 B, 148 DSACK e zero RTO. A sonde spente le posizioni 30–48 danno 51/48, i riscontri 51 e 52 separatamente 2/5. Cambiano anche le porte e gli estremi.

Nel [blocco 189](evidence/eth06/f6-86-v1/block189.json) il poll termina a +50,935 µs, il duplicato arriva a +3.947,170 e l'ACK nel driver a +3.992,275. Dopo il poll restano 3.941,340 µs. Fra 75 controlli con tre poll e pari avanzamento finale tre raggiungono entrambi i tempi di raffica e coda nel poll senza copia. Nessuno supera 2.773,245 µs dopo il poll. Il fenomeno si riproduce anche da Ryzen a guest senza Marvell. Nelle sei iniezioni ammesse il DSACK aumenta sempre, quattro volte nel primo ACK cumulativo. L'ACK naturale avrebbe potuto essere già imminente. Mancano consegna sopra GRO, possesso e rilascio del socket, backlog, lettore e decisione ACK. Nel modello anticipare il lettore aiuta solo se è lui a trattenere il riscontro.

- [G6, kernel invariato](evidence/sim07c/v1/mss.json). Tre MSS, quattro buffer, tre interventi e due versi. Lettore pronto, 0/24 connessioni con repliche. ACK trattenuto e pausa produttore, 20/24 con copia a fine scrittura. Lettore fermo, 18/24 con 26 repliche a credito esaurito, prima della finestra nulla. Allargando il buffer la prima copia si sposta verso byte maggiori nei sei confronti. In entrambe le condizioni ogni copia ha DSACK.
- [G7, kernel diagnostico separato](evidence/sim07c/v1/timers.json). Stessa matrice, 33.447 eventi. Il [timer LOSS_PROBE](https://github.com/gregkh/linux/blob/v6.12.119/net/ipv4/tcp_timer.c#L690-L713) scatta 64 volte. In 45 il [mittente ripete](https://github.com/gregkh/linux/blob/v6.12.119/net/ipv4/tcp_output.c#L2883-L3014) l'ultimo intervallo e [riconosce DSACK_TLP](https://github.com/gregkh/linux/blob/v6.12.119/net/ipv4/tcp_input.c#L3878-L3905). Le altre 19 sonde inviano un MSS nuovo con packets_out pari a cwnd. Nessun RTO.

| Stato alla scadenza G7 | MSS 1.448 | MSS 1.200 | MSS 1.024 | ACK |
|---|---|---|---|---|
| write_seq = snd_nxt, credito residuo | 7 × 376 B | 7 × 736 B | 4 × 1.024 B | Cumulativo, poi DSACK |
| Dati accodati, credito residuo zero | 8 × 1.448 B | 9 × 1.200 B | 10 × 1.024 B | DSACK nel primo riscontro della sequenza |

Con MSS 1.024 persino la dimensione coincide. Con ACK trattenuto, sei casi a un solo segmento pendente hanno termine a 21 tick e nessuna replica. Gli altri 18 a un tick producono la copia. Il meccanismo comune è verificato nei guest. Il ramo del mittente fisico nel 189 resta da osservare.

## Quando diventa necessaria la ritrasmissione?

In [G10](evidence/sim07c/v1/transition.json), 36 connessioni e 432 blocchi integri, sospensione virtuale dell'uscita per 35 ms e capacità pari a 24 trame massime. Con otto trame iniziali il picco di lavoro è 36.306 B su 36.912. Coda da 376 B e replica passano entrambe, un DSACK. Con nove trame iniziali e 15 MSS successivi si satura la FIFO. Sia l'originale breve sia la prima copia sono scartati. La seconda copia arriva, un RTO e zero DSACK. Nei due versi l'intervallo fra consegne 3 e 4 passa da 56,244 e 55,638 ms a 354,987 e 305,430 ms. La medesima pressione può quindi avere esiti diversi. La soglia dipende dal modello. Nessun frame PAUSE fisico inferito.

In [G8](evidence/sim07c/v1/pressure.json), 72 flussi integri, un solo sorpasso produce un fuori ordine senza replica. Con quattro e otto si ha una copia e DSACK. Nella seconda serie la sola sovrapposizione di ingressi produce in 15/22 esposizioni copie piene, fuori ordine, zero DSACK e reord_seen, un RTO. Nessuna riproduce insieme 526 e 35.

## Che cosa impone davvero 526 = 35 × 15 + 1?

Il [censimento degli originali e delle proiezioni](evidence/sim07c/v1/census.json) verifica il digest 48c62d3c del testimone B2. Entrambe le fotografie ai due estremi conservano snd_cwnd, snd_wnd, unacked e notsent_bytes. Gli ultimi due valgono zero. Mancano snd_ssthresh, delivery_rate e pacing_rate. NAS da 10 a 266 MSS e da 64.512 a 1.828.864 B, PC da 10 a 10 e da 62.976 a 56.704 B. In 401 JSON distinti per impronta ci sono 1.788 valori cwnd con unacked, 1.636 con snd_wnd e 1.730 con notsent. Gli altri tre campi mancano sempre. Nessun valore 30–33 o 45. Per 46–49 ci sono 4, 40, 20 e 5 occorrenze. I file possono proiettare le stesse misure. Una fotografia ai bordi non vincola il massimo interno.

Tre volte 21.720 B fanno 65.160 B, con resto 376 su 64 KiB. Nel [censimento MEM-03](evidence/eth06/retrospective-v1/mem03.json) 225 e 195 senza riscontro ricevente e 30 con **660** fuori ordine e zero RTO hanno deficit nullo. Fra i 42 socket storici positivi su 85, tre sono multipli di 15 e tre di 16. Sui 34 valutabili con fuori ordine positivo solo B2 soddisfa la relazione sottraendo gli RTO. In G8 zero su 52. La scelta dei divisori è retrospettiva. Anche 9 + 9 + 12 fa 30 senza un buco da 15.

I [contatori di segmentazione](evidence/sim07c/v1/tso.json) impongono almeno 149, 237 e 227 SKB TSO sopra 16 nelle tre banche 85 singola, 94 singola e 94 doppia. Medie da 21,55 a 22,79 segmenti per SKB. Mancano le lunghezze puntuali. Un MSS può richiedere più descrittori. Il limite di 16 del recupero Marvell si applica alla singola chiamata nel poll. Nel GET 94 gli ACK cumulativi avanzano di 15 e 16 MSS rispettivamente 481 e 1.457 volte, in tutte le risposte. Sono altri punti di misura.

**Esperimento inverso [G9](evidence/sim07c/v1/joint.json).** TCP Linux Reno ARM926, 100 Mbit/s, buffer richiesti di 4 MiB, errori imposti. Le sequenze di scarto sono scelte per cercare i contatori. Le prove valutano possibilità, senza stimare frequenze.

1. In dieci casi ridotti si ottengono 526 copie e 35 fuori ordine **senza timeout**. Quindi il +1 non identifica un RTO. Due controlli esclusi per mancate ricezioni virtuali sul mittente.
2. In 14 interventi successivi si ottengono anche un RTO e un recupero. Bastano 524 assenze anche contigue nel quinto blocco più l'originale isolato e la prima copia persi nel sesto. Due casi usano una sola regione. Ritardare il riscontro terminale di 10 ms sposta il tempo in recupero da 2–3 a 12–13 ms. Il tempo in recupero esclude l'attesa prima della scadenza.
3. A volume intero si riproducono le 69 lunghezze del proxy con dati sintetici. Nella 42, scelta per costruzione, dopo 164 MSS si scartano 525 originali su 560 e la copia numero 525. Prima mappa, 35 buchi da 15. Seconda, uno da 15 poi 17 coppie da 7 e 23. In entrambe **36.071 emessi, 35.545 entrati, 526 ritrasmissioni, 761.648 B, 35 fuori ordine, zero DSACK e reord_seen, un RTO e un recupero**. Il controllo e la variante continua hanno 12 e 4 mancate ricezioni e restano esclusi.

Nel terzo confronto rimangono 2 ms in recupero contro 11, cwnd finale 726 contro 266 e circa 400 ms alla 42 sul ponte contro 237,460 ms al proxy fisico, punti di osservazione differenti. Mancano Samba e i tempi reali di emissione. Gli stessi conteggi ammettono perdite concentrate o distribuite e la perdita di una copia. Il solo ritardo con tutti gli originali e tutte le copie ricevuti entro la finestra contrasta col bilancio, assumendo unità comparabili e nessuna compensazione. B2 merita classificazione separata dalle sonde spurie. La [prova proposta a B](sim07c.md#qual-e-il-minimo-confronto-futuro-per-b) deve seguire ciascun intervallo di sequenza.
