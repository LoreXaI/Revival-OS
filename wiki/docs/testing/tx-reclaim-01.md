# TX-RECLAIM-01 · Quando conviene recuperare i descrittori TX?

**Conservare H3 RX128/TX512. Prima patch da qualificare separatamente, [guard](https://github.com/LoreXaI/Revival-OS/blob/e42770a7f6406d5edfa167af6b8997c35c2ab728/tools/kirkwood-sim/txreclaim01/patches/guard.patch).**
Evita la lettura del comando TX quando la causa principale contiene RX senza
TX_END. Non sopprime notifiche. Sulla traccia GE0 diagnostica avrebbe evitato
688 letture a parità di eventi. Il risparmio netto di CPU e il comportamento
delle scritture MMIO sul 6282 restano da misurare.

Laboratorio offline per candidata 1.91, Linux 6.12.119. Nessuna modifica
operativa. [Piano e soglie](https://github.com/LoreXaI/Revival-OS/blob/e42770a7f6406d5edfa167af6b8997c35c2ab728/tools/kirkwood-sim/txreclaim01/PLAN.md) fissati prima dei confronti,
SHA-256 `16e6e017670ae4855c5cda2ed3f20f5e4c05c6286bc93eb75d6de2e063f7b10f`.
[Riproduzione](https://github.com/LoreXaI/Revival-OS/blob/e42770a7f6406d5edfa167af6b8997c35c2ab728/tools/kirkwood-sim/txreclaim01/README.md) e [consegna ad A e B](https://github.com/LoreXaI/Revival-OS/blob/e42770a7f6406d5edfa167af6b8997c35c2ab728/tools/kirkwood-sim/txreclaim01/BANK.md).
Il kernel DIAG esistente permette il riferimento e la prova nativa T1 se
supportata. Per le varianti C serve ricompilare il kernel con il driver incorporato.

## Quale riferimento resta valido?

A e B confermano la configurazione di [HR-SOFTIRQ-01](https://github.com/LoreXaI/Revival-OS/blob/32ac9874ee041d58bc73e54ec7714f5bf17f6b01/wiki/docs/testing/hr-softirq-01.md).
H3/96, credito RX, TX e refill di 64 ciascuno, quanto 16, riarmo condizionale,
TSO e offload invariati. RX250/TX0 µs, a TCLK 200 MHz la richiesta RX
produce 781 unità da 320 ns, ossia 249,92 µs. Orion event e clocksource,
HZ100 senza timer ad alta risoluzione. NET_RX 300 pacchetti e 20.000 µs,
nessuna promozione della prova HR a 2 ms. Mantenere separati tick, limite
softirq, servizio NAPI e risveglio di ksoftirqd.

Il [profilo misurato e le cause](evidence/tx-reclaim-01/v1/observed.json)
mantengono le singole origini. N256, CTR e LDMIA-U restano attivi nella
composizione di riferimento. LCD-EVENT e supervisore C seguono [OPT-03](https://github.com/LoreXaI/Revival-OS/blob/9a8e73e16184e16a1b5879b95654eea0cff85bab/wiki/docs/testing/opt-03.md).
Evitare di trasferire queste condizioni ai turni precedenti. Nessuna
ritaratura dei costi sintetici.

| Finestra | Cosa discrimina | Limite |
|---|---|---|
| GE0 RX 16 MiB, diagnostica S1/S9 | 971 IRQ, 602 R, 349 ET, 17 ETR, 3 E. In NAPI altre 128 raccolte non vuote, 86 R, 37 ET, 2 ETR, 3 T | Le letture di causa principale ed estesa sono successive. Finestra esclusa dal confronto di servizio |
| Stesso lotto | 36 dei 557 poll aperti da solo R recuperano 37 dei 482 descrittori TX. Tutti i 36 incontrano T nel poll. 408 kick, tutti con puntatore uguale | Mancano OWN all'ingresso e il controfattuale senza notifica. Il tempo inclusivo dei kick, 230.925 ns su 322.080.965, copre solo lo 0,072% della finestra |
| [ETH-T0 85](eth06.md), GE0 TX 02 a 4,006 MiB/s | 474 E isolati su 3.575 IRQ di banca, 991 kick, 48.080 descrittori, 1.302 SKB, 1.096 TSO, 77 repoll, nessuno stop o wake | 3.945 IRQ esterni, 38 poll dettagliati su 3.652. I 2.240 descrittori RX includono controllo. Nessuna sequenza completa di ACK puri |
| GE1 FULL 12 dosi HR | RX256 a raffiche ha p99 interni 10,94 e 11,12 ms e 63 repliche per ordine. RX128 9,14 e 1,31 ms, 36 e 1 repliche | Mancano sonde S9. Resta RX128 |

R indica RX, E indica END, T indica completamento. Le celle sono esclusive.
La [sensibilità](evidence/tx-reclaim-01/v1/work.json) usa le frequenze delle
cause osservate e costi ipotetici. Anche attribuendo 1 µs netto a ciascuno
dei 352 IRQ solo TX nella finestra diagnostica, il margine sarebbe circa
0,109 punti CPU. La sottrazione di pacchetti TX dagli IRQ non identifica
gli interventi evitabili. L'inventario delle sonde è nel [riduttore HR](https://github.com/LoreXaI/Revival-OS/blob/e42770a7f6406d5edfa167af6b8997c35c2ab728/tools/kirkwood-sim/txreclaim01/observed/README.md).

### Che cosa cambia con traffico nei due versi?

[Confronto GE0 a passo imposto](evidence/tx-reclaim-01/v1/bidi.json), 16 MiB
per flusso a 2 MiB/s, TX da solo e insieme a RX. In entrambi i TX si contano
11.776 segmenti dati senza repliche. In direzione inversa 1.075 e 1.153
segmenti senza payload, che possono comprendere controllo. Nel flusso dati
verso il NAS del bidirezionale, 6 repliche per 2.256 B e 6 DSACK, 6 sonde
sul mittente e nessun RTO. Il totale è compatibile con sei resti da 376 B,
senza dimostrare la lunghezza di ciascun segmento.

La finestra dei socket dà 39,375 e 49,375 ms CPU/MiB aggregato. Includendo
la preparazione il confronto si inverte, 199,375 e 152,5. I totali non
isolano il costo dei completamenti. Queste prove sono a passo limitato e
senza S9. Mancano ancora la distribuzione dei poll RX indipendenti durante
TX massivo, la sequenza degli ACK puri e i tempi TSQ per socket.

## Un ACK tardivo può favorire una sonda del mittente?

Il [replay TLP](evidence/tx-reclaim-01/v1/tlp.json) distingue socket, stack e
conferma del custode. Dal primo GE1 con 30 errori driver, 32 repliche e
2 DSACK non si ricavano i delta per tipo di errore MAC. Quel caso resta
separato. I risultati seguenti appartengono al verso i3 verso NAS.

| Serie GE1 FULL | Repliche / DSACK socket | Byte | LossProbes host | Fast / Recovery / RTO |
|---|---:|---:|---:|---:|
| Storiche senza quell'episodio, 9 | 99 / 99 | 108.992 | 106 | 0 / 0 / 0 |
| Di cui 6 DRAINED | 58 / 58 | 64.192 | 61 | 0 / 0 / 0 |
| Nuove HR, tutte e 12 DRAINED | 279 / 279 | 309.064 | 311 | 0 / 0 / 0 |

In v5-7 c'è una sonda senza replica. Nelle nuove dosi 276 repliche sono
già contabilizzate alla lettura dopo l'accodamento, tre ulteriori emergono
al drenaggio. Delta dei segmenti dati e fuori ordine ricevuti nulli.
I passaggi a finestra zero sul NAS, 63 e 157 a livello host, suggeriscono
di mantenere il credito fra le spiegazioni possibili. Nessuna corrispondenza
uno a uno fra TLP e DSACK. I [dettagli per dose](https://github.com/LoreXaI/Revival-OS/blob/e42770a7f6406d5edfa167af6b8997c35c2ab728/tools/kirkwood-sim/txreclaim01/tlp/README.md)
distinguono le firme isolate da quelle ipotizzate. A MSS 1.448 il resto di
sette blocchi allineati da 64 KiB è 1.184 B. Per 1.056 B il primo multiplo
compatibile è 153. Uno spostamento del punto iniziale cambia entrambe le letture.

Le [controprove](evidence/tx-reclaim-01/v1/probe.json) incrociano
[SIM-07C G6/G7](sim07c.md) e [ASYM-01](asym01.md). Se la sonda è eleggibile
e la coda ha dati inviabili, può partire nuovo contenuto. Dati esauriti o
credito insufficiente possono indurre la ripetizione della coda. Un clone
locale trattenuto può rinviare la prova. Un buco precedente ritarda il
cumulativo anche in presenza di SACK. Le scadenze residue simulate sono
distanze da un timer già armato, senza modifica ai timer TCP.

Con 75 descrittori pronti e ACK subito inviabile, [il modello](https://github.com/LoreXaI/Revival-OS/blob/e42770a7f6406d5edfa167af6b8997c35c2ab728/tools/kirkwood-sim/txreclaim01/probe/README.md)
porta il riscontro al peer a 15,09 µs servendo prima RX, 57,17 con la priorità
H3 e 64,44 con un quanto TX aggiuntivo. Se lo stack attende il drenaggio,
tutti e tre arrivano a 67,51 µs. Nel controesempio con un arrivo 32 µs
prima, la notifica TX apre il poll e anticipa il completamento RX da
222,29 a 46,45 µs. Una verifica dentro il poll non può anticiparne l'avvio.
Il segno dipende dalla fase. Nessuna prova che il recupero opportunistico
riduca i TLP fisici.

Anche i servizi alterano l'esposizione. In OPT-03 COPY, COPY osservata e FULL
danno 0/1/2 repliche col supervisore C e 0/3/12 aggiungendo LCD-EVENT. Entrambe
le FULL mancano di un ciclo completo. Intervalli residui di 10,855 e 11,434 ms
nelle COPY osservate si sovrappongono a 2/15 e 3/28 intervalli lenti.
Mancano i TcpExt del mittente e una seconda COPY pulita. Nessuna attribuzione
al monitor.

## Bastano 64 descrittori per restituire credito TCP?

[ETH-06 84a](evidence/eth06/turn84-v1/plateau-84a.json) misura TX singolo GE0
a 112,12 MiB/s e 185.396 segmenti dati per 256 MiB. In media 250 µs valgono
28,70 KiB e 20,30 segmenti. Il rapporto storico 19,63–19,91 trame per SKB
proviene da un altro carico a 4 MiB/s. Nella geometria di [ASYM-01](asym01.md)
20 segmenti con attraversamenti di pagina usano 47 descrittori, 32 ne usano
75. La media può stare sotto 64 anche se il primo rilascio del credito
richiede un secondo poll.

I [280 casi TSQ](evidence/tx-reclaim-01/v1/credit.json) distinguono
`sk_wmem_alloc`, THROTTLED, QUEUED e lavoro differito. H3 può fare 64+11.
Con 74 pronti su 75 il limite è OWN. Un quanto in più non basta per 94 o
107. Con un secondo socket davanti il primo rilascio può riguardare
quest'ultimo. Un ACK ricevuto può riaprire l'invio con un solo SKB residuo
in coda di ritrasmissione, anche se il clone è trattenuto. Il distruttore
nativo di un ACK puro trasmesso non ha lo stesso percorso di `tcp_wfree`.
Conservare [ricontrollo TSQ e tasklet](https://github.com/LoreXaI/Revival-OS/blob/e42770a7f6406d5edfa167af6b8997c35c2ab728/tools/kirkwood-sim/txreclaim01/credit/README.md). Nessun parsing
aggiuntivo o politica basata sul solo conteggio del ring. Per distinguere
una replica rinviata occorre anche `TCPSpuriousRtxHostQueues` al mittente.

## Quali patch restano in gara?

Il [precedente del 2008](https://github.com/torvalds/linux/commit/226bb6b732f8c2cc7004279c509333fa41186a6d)
descrive l'arresto tardivo della coda dopo una nuova pubblicazione.
[END può precedere OWN](https://github.com/torvalds/linux/commit/8fa89bf5de066b11190ac804903021700c2b1185).
Conservare il confronto del puntatore e [il recupero in NAPI](https://github.com/torvalds/linux/commit/1fa38c586e92cce4ce06bfc08ad3134b8445170b).
La [correzione TSO](https://github.com/torvalds/linux/commit/2c2a9cbd) spiega
perché `TX_ENABLE_INTERRUPT` identifica la fine dello SKB anche quando
`TX_LAST_DESC` compare più volte. Nessuna variante del driver cambia questi bit.

I [sorgenti GPL QNAP e Synology](https://github.com/LoreXaI/Revival-OS/blob/e42770a7f6406d5edfa167af6b8997c35c2ab728/tools/kirkwood-sim/txreclaim01/HISTORY.md) hanno tre funzioni HAL
identiche. Il recupero dal produttore e il timer periodico con riavvio
anche senza lavoro non sono due prove indipendenti. MVNETA dispone di
contatori diversi. MVPP2 copre il residuo con timer su domanda da 1 ms
nominale. H3 non può presumere la stessa scadenza con HZ100.

| Decisione | Intervento e lavoro | Condizione che cambia la scelta |
|---|---|---|
| Riferimento | H3 corrente con END e TxBuffer, crediti invariati | Preferirlo se il vantaggio netto resta sotto la risoluzione |
| Prima finalista | guard, +24 B di testo ARM, una readl in meno per R o TR senza E | Dopo la writel di riconoscimento la lettura potrebbe drenare scritture postate. Verificare riasserzione, nuove cause, CPU e continuità |
| Controllo nativo | T1, TX 64 µs con RX invariato e ritorno a zero | Solo se disponibile e rileggibile. Se END rimane indipendente può aumentare le notifiche |
| Riserva sperimentale | [joint](https://github.com/LoreXaI/Revival-OS/blob/e42770a7f6406d5edfa167af6b8997c35c2ab728/tools/kirkwood-sim/txreclaim01/patches/joint.patch), +100 B. Con END e TX pendenti anticipa un solo quanto, omette kick solo dopo svuotamento sotto lock e indici coincidenti | Occorre dimostrare frequenti svuotamenti entro 16, verificare puntatori, arresto tardivo e costo del ritardo del kick |
| Differita | [rx](https://github.com/LoreXaI/Revival-OS/blob/e42770a7f6406d5edfa167af6b8997c35c2ab728/tools/kirkwood-sim/txreclaim01/patches/rx.patch), +84 B. Un controllo per poll prima di RX su singola coda UP. Conta i recuperi nel credito H3 | Dimostrare OWN già restituita senza segnale T e beneficio TSQ. Può aggiungere lock e lavoro prima di RX |
| Solo modello | Produttore a 16/32/64, timer su domanda, soppressione di entrambe le cause | Il produttore può fermarsi. Il timer a un tick non soddisfa il limite di 1 ms fissato dal piano. Mantenere il repoll nativo |

Nelle [simulazioni a offerte fisse](evidence/tx-reclaim-01/v1/model.json)
le opportunità RX sono rigenerate senza importare i poll aperti da TX.
Per 100 invii corti distanti 200 µs su 16 combinazioni di fase e ritardo,
guard porta le letture del comando da 268–281 a 200 con lo stesso numero
di IRQ. Joint lascia da 0 a 100 kick. Ritardare solo TxBuffer di 64 µs può
separarlo da END anche su un solo ACK. Senza notifiche TX, con un'offerta
da 47 descrittori ogni 247 µs e RX ogni 249,92 µs il modello accetta 100
offerte con un repoll. Il residuo dopo l'ultimo RX può attendere 5,30 ms.
Senza RX ne accetta solo 21, con 79 offerte bloccate e un ritardo massimo
di 9,75 ms. Il produttore non viene risimulato dopo il blocco. Questi sono
controesempi di avanzamento tempestivo, non stime di banda o di perdite.

Le [corse](evidence/tx-reclaim-01/v1/race.json) coprono 60 sequenze e
288 casi astratti del ciclo di vita. Pubblicare prima dell'arresto tardivo
mostra perché non basta osservare lo stato subito dopo il comando. I modelli
assumono progresso hardware dopo il riavvio. Non certificano le corse fisiche.

## Come verificare e riaprire?

Gli [oggetti e i simboli](evidence/tx-reclaim-01/v1/arm.json) riproducono
il riferimento H3 `79f6b2c8` byte per byte. [Disassemblato](evidence/tx-reclaim-01/v1/listing.json)
con salto della lettura a offset 0x48. Testo REF 21.444 B, guard+joint
+116 B e tutte e tre +204 B. Dati e BSS invariati. [Prova delle funzioni estratte](evidence/tx-reclaim-01/v1/fixture.json)
su host e qemu-arm ARM926, 56.322 casi per ciascuna delle sei composizioni,
stessi contatori finali sulle due architetture. Prefissi OWN, errori,
wrap, TSO, stop e wake, riarmo condizionale, refill in OOM, completamento
tardivo iniettato senza nuovo RX. La fixture comprende anche puntatore
divergente con ring già vuoto, che spiega 16 riattivazioni in meno con
joint nel test. Non è una frequenza osservata. Nessun boot o esercizio
del MAC reale, nessuna nuova verifica della gestione errori di mapping TSO,
del watchdog o dello smontaggio della porta.

Per SCHED-01 conservare il tempo di servizio utile, il progresso del secondo
flusso e il drenaggio separati. Un IRQ in meno può spostare il lavoro o
ritardare l'ACK. Non usare il solo tasso IRQ come segnale di contesa.
Riaprire la soppressione delle notifiche solo con una garanzia autonoma
di avanzamento che copra anche il credito bloccato senza altri pacchetti.

[Manifesto](evidence/tx-reclaim-01/v1/manifest.json) ·
[Impronte](evidence/tx-reclaim-01/v1/SHA256SUMS.txt) ·
[Kit completo](https://github.com/LoreXaI/Revival-OS/blob/e42770a7f6406d5edfa167af6b8997c35c2ab728/tools/kirkwood-sim/txreclaim01/README.md). A coordina il trasferimento delle conoscenze
consolidate a main. Nessuna promozione da questo ramo.
