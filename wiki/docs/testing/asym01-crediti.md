# ASYM-01 · Quando finiscono i crediti NAPI?

**[ASYM-01 · Limite RX e riserva](asym01-rx.md)** · Verifica del ricevitore 84a e confronto RX128/160/256 per B.

**Conservare TX64 e il quanto da 16.** Sul TS-419P+ il campionamento conferma esaurimenti del credito TX. Manca l'associazione fra ogni esaurimento e l'ultimo descrittore di uno SKB già restituito dal MAC. In simulazione anticipare un rilascio può ritardare RX. Prima di anticipare il refill conviene confrontare la maggiore riserva con la latenza pagata dai pacchetti già ricevuti.

[Indice](index.md) · [ASYM-01](asym01.md) · [Campioni anonimi](evidence/asym01-crediti/v1/polls.json) · [Confronti](evidence/asym01-crediti/v1/credits.json) · [Manifesto](evidence/asym01-crediti/v1/manifest.json) · [Impronte](evidence/asym01-crediti/v1/SHA256SUMS.txt)

## Quale lavoro contiene la 1.91?

Linux 6.12.119 su H3/96, una coda attiva. Nel 2015 [Schichan](https://lists.openwall.net/netdev/2015/03/04/95) proponeva di sottrarre TX e refill al budget NAPI ed eliminare i due limiti locali. [Romieu](https://lists.openwall.net/linux-kernel/2015/03/04/1402) sollevò la questione della contabilità sotto lock e del momento in cui azzerare il lavoro TX. La [replica](https://lists.openwall.net/linux-kernel/2015/03/06/688) e il [seguito](https://lists.openwall.net/linux-kernel/2015/03/06/930) distinguono interrupt mascherati e timer OOM.

La [serie Revival](https://github.com/LoreXaI/Revival-OS/tree/9f4f3725be36c198c47c5e835ca22c55e9f7131d/tools/rc-int-01/ethernet/patches) limita esplicitamente le tre voci. C1 isola 64 descrittori TX ordinari. C2 isola 64 tentativi di refill, compreso quello fallito, e conserva il recupero a RX pieno. RX segue il budget del chiamante. Il lavoro bloccato resta pendente e può richiedere un altro poll. I 192 elementi nominali con budget 64 non garantiscono una durata massima. Restano eventi tardivi, link, TX_END e letture senza progresso. C3 aggiungeva fino a 16 tentativi oltre il tetto. Qui si cambia solo l'ordine del refill.

Conservare H1 per retry OOM, budget zero e avvio del timer, H2 per errori di mapping e smontaggio, H3 per i limiti di lunghezza, riarmo condizionale dopo completamento accettato. Mantenere il ciclo IRQ qualificato. Il precedente ETH-05B si fermò con 2.143 IRQ in circa 2 s e 25 pacchetti. Nessun cambiamento alle maschere.

| Evidenza | Indicazione trasferibile |
| --- | --- |
| [Serie C e controlli C0](https://github.com/LoreXaI/Revival-OS/blob/8862a08a48305f1b35a0b4e94f209da9ad6551fb/tools/ethernet-consolidation/review/README.md) | 18 finestre da 60 s con C0. NFS libero e SMB, mediane r4/C1/C2 di 58,41/73,98/53,36 IRQ per MiB e 41,98/42,92/41,91 ms CPU per MiB. C2 batte C1 in 6/6 per IRQ e poll. A NFS limitato la dashboard peggiora contro r4 in 3/3. C0 modifica la misura. |
| [K5 e K6](kirkwood-sim.md) | A fase 320 µs C2 risparmia 82,8 µs su 6 ms contro C1 ma il p95 RX sale da 404,02 a 480,48 µs. A 402 µs vince C1. K6 conserva le cronologie senza inventare le sequenze mancanti. |
| [ML-01](https://github.com/LoreXaI/Revival-OS/blob/fb5bef5daa0a9059251bd892900b46a2f67f2681/tools/kirkwood-policy/README.md), [ML-02](https://github.com/LoreXaI/Revival-OS/blob/0a2005424135a423e7c2c3cc8c48110efdad6287/tools/kirkwood-policy/ml02/README.md), ML-03 | Nessun guadagno ideale sui 144 test ML-01. Su 384 terne il selettore ML-02 risparmia 0,524% nel test ma supera il tetto di validazione, 138,56 contro 107,232 µs. A credito fisso il quanto 32 porta 10.578 chiamate a 5.965, con massimo sotto lock maggiore in 376/500 casi, inclusi 100/100 test. |
| [MEM-01](https://github.com/LoreXaI/Revival-OS/blob/29214f170259a58575da8ffac3a038b355db3cd1/tools/kirkwood-sim/mem01/R1.md), [MEM-02](qk01.md), [F6](eth06-f6.md) | I prezzi assunti favoriscono R1. Cache delle teste, pagina dati e DMA seguono cicli diversi. Le copie e i conteggi TSO non forniscono il prezzo marginale del reclaim. |

## Quanti SKB restano in attesa?

Il [decodificatore F2.5](https://github.com/LoreXaI/Revival-OS/blob/00f6a49/tools/kirkwood-sim/qk01/eth06/f25/sim/decoder/poll_decode.py) controlla gli archivi privati ammessi, passo 97 da poll 1. Nell'85 TX singolo si osservano 0/38 esaurimenti, massimo 54. Nel 94 si trovano 4/39 in TX singolo e 3/39 in TX doppio. Nei cinque controlli RX il massimo campionato è 4. Campionamento periodico soggetto ad alias. La banca misura le code SKB recuperate con ie_normal solo in totale. Senza recuperi forzati o SKB mancanti, i conteggi coincidono con gli invii nelle otto finestre. Rimane ignota la posizione della coda dentro il poll. Per l'evento più stretto, con lavoro pendente che forza il repoll, il limite superiore è il minimo fra repoll e descrittori diviso 64 arrotondato in basso. È possibile anche zero.

Nel replay da 64 KiB, MSS 1.448, TSO 32 e offset zero, gli SKB occupano 75 e 32 descrittori. Con 74 già pronti nessuna variante supera il descrittore 74. Con 107 pronti il primo passaggio tratta 64, 80 o 75 elementi. Tutte richiedono un secondo passaggio. Sulle 107 fasi equiponderate TX64 non rilascia alcuno SKB in 11 casi. Su 128 ripetizioni sature TX64 e l'estensione richiedono 214 passaggi utili, TX80 ne richiede 172. A TSO 40 la prima coda cade a 94 e 14 estensioni su 30 non raggiungono alcuna coda. La fase uniforme non stima la frequenza fisica.

## Quanto costa cambiare ordine?

La [griglia riproducibile](https://github.com/LoreXaI/Revival-OS/tree/42c7e856ede5aa771205d8f49188d80825eb8f95/tools/kirkwood-sim/asym01) usa 512 frame dati ogni 12.304 ns, gruppi 8/16/24/32 separati da altri 64 o 191,971 µs, più un solo controllo continuo. Tre fasi, quattro ritardi iniziali da 0 a 1.400 µs e notifiche TX per uno o due SKB nell'altro verso. Si suppone che al segnale sia pronta l'intera unità. Ogni turno costa 120 ns ipotetici, i prezzi per elemento sono quelli di ASYM-01. Il massimo RX sotto indica il tempo fra arrivo ed elaborazione. Prima restituzione misura dall'inizio della prima elaborazione RX di ogni poll alla pubblicazione del suo posto. Il tempo dall'arrivo include anche l'attesa iniziale.

| Profilo | Massimo occupato /128 | Prima restituzione max µs | Max poll µs | Max RX µs |
| --- | ---: | ---: | ---: | ---: |
| H3 | 125 | 233,18 | 422,01 | 1.446,45 |
| TX80 | 126 | 233,18 | 432,41 | 1.456,97 |
| TX64 fino alla coda, al massimo altri 16 | 126 | 233,18 | 429,16 | 1.453,72 |
| Stessa estensione se RX e debito vuoti | 125 | 233,18 | 422,01 | 1.446,45 |
| EARLY32 | 116 | 117,74 | 421,89 | 1.446,45 |
| Isteresi 32→0 | 116 | 117,74 | 421,89 | 1.446,45 |
| Fine lotto da 16 | 111 | 60,02 | 421,77 | 1.446,45 |

Sono massimi sui 212 confronti comuni. Negli altri quattro, solo gli anticipi evitano l'esaurimento, tutti a flusso continuo dopo stallo di 1,4 ms. Nei 10.040 poll H3 dei confronti comuni ci sono 1.381 esaurimenti senza rilascio con coda già pronta. L'estensione risparmia 45 poll ma peggiora il massimo del poll in 211 casi. La guardia ideale RX non risparmia alcun poll. TX80 risparmia 591 poll ma aumenta il massimo RX in 181 confronti. Nessun vantaggio applicativo dimostrato.

A debito 32 restituire fino a 16 equivale a un anticipo di un quanto intero in questi lotti pieni. Drenare fino a zero cambia invece sequenza. A fine lotto da 16 i turni complessivi scendono da 48.341 a 47.275, i cambi di stadio dentro il poll salgono da 27.161 a 28.745. Basterebbero circa 81 ns aggiuntivi per cambio per cancellare i 127.920 ns teorici recuperati. La stima esclude il prezzo della decisione.

## Conviene comprare riserva con la RAM?

**Prima griglia storica a 128, 144 e 160. Selezione aggiornata per B a 128, 160 e 256.** Tenere TX e i crediti invariati. [Prova di riserva](evidence/asym01-crediti/v1/reserve.json) e [sorgente](https://github.com/LoreXaI/Revival-OS/blob/1662621b264d35c5b6ede026eaea93c7632e334b/tools/kirkwood-sim/asym01/reserve.py). La permanenza RX corre dalla fine dell'arrivo al termine dell'elaborazione nel modello, per ciascuno dei 512 dati e 256 ACK. È diversa dall'attesa per restituire un buffer al MAC e dalla latenza applicativa. La prima serie riproduce il generatore storico con 750 µs di indisponibilità iniziale. La seconda impone FIFO a 1 Gbit/s in RX, occupazione di 1.538 B per dato e 90 B per ACK, intervallo e preambolo compresi. Il primo dato finisce a tempo zero. Le notifiche di completamento TX restano sul proprio asse. Quantili per rango superiore.

| Politica | Liberi minimi originali | Media / p95 originali µs | Liberi minimi serializzati | Media / p95 serializzati µs |
| --- | ---: | ---: | ---: | ---: |
| H3-128 | 6 | 181,25 / 638,05 | 10 | 163,30 / 618,92 |
| EARLY48 | 12 | 184,78 / 638,05 | 16 | 166,38 / 618,92 |
| EARLY32 | 18 | 192,51 / 648,49 | 22 | 173,10 / 630,01 |
| EARLY16 | 25 | 204,20 / 676,71 | 28 | 185,33 / 658,23 |
| Occupazione ≥104, debito ≥16 | 18 | 183,55 / 648,49 | 21 | 164,84 / 630,01 |
| H3-144 | 22 | 181,25 / 638,05 | 26 | 163,30 / 618,92 |
| H3-160 | 38 | 181,25 / 638,05 | 42 | 163,30 / 618,92 |

Nel primo scenario l'oracolo a 104 interviene due volte contro undici di EARLY32. A soglia 108 e 112 interviene una volta con 17 e 12 posti liberi. Dopo serializzazione a 104 interviene una volta. Con 500 ns ipotetici per verifica si pagano 20 osservazioni per una sola decisione. La media RX sale a 166,95 µs. A 850 e 900 µs H3-128 esaurisce la riserva in entrambe le serie. A 900 H3-144 conserva 3 posti nella prima, 8 nella seconda.

### Quanto si trasferisce ad altri ricevitori?

Si confrontano sei profili sintetici di ACK per 1, 2 o 16 segmenti, consegnati subito o raggruppati a 128, 191,971 o 320 µs, due fasi per il periodo intermedio. Ogni profilo attraversa stalli iniziali di 0, 750, 900, 1.100 e 1.400 µs. Un caso si arresta al primo arrivo senza posto. I casi completi riforniscono tutti i descrittori e drenano TX. Le frequenze di questa griglia di stress non sono probabilità sul NAS.

| Ring H3 | Incremento nominale B per porta | Completi su 30 | Con almeno 16 liberi sempre |
| --- | ---: | ---: | ---: |
| 128 | 0 | 13 | 8 |
| 144 | 32.576 | 18 | 13 |
| 160 | 65.152 | 23 | 18 |
| 192 | 130.304 | 25 | 24 |
| 256 | 260.608 | 30 | 29 |

EARLY32-128 completa 17 casi, l'oracolo 104 ne completa 19. H3-160 completa tutti quelli dell'oracolo e altri quattro. A 160 due casi arrivano esattamente a zero liberi. I 16 segmenti osservati sul Ryzen riguardano il ricevitore remoto. Qui 16 è un controllo di sensibilità. Aggiungere 16 posti copre 196,864 µs di trame piene o soltanto 11,52 µs di ACK da 90 B. Una coda più lunga non risolve un deficit sostenuto.

**Controllo strutturale.** Se il servizio resta identico, la traiettoria con 256 posti indica la capacità minima necessaria per ogni finestra. Il replay verifica su ogni taglia sia l'esito sia l'uguaglianza esatta di tutti i tempi prima dell'esaurimento. L'invarianza è conseguenza del modello. Addebitando 100 o 500 ns supplementari a ogni RX a 144 posti si completano rispettivamente 18 e 17 casi. Accreditando invece 500 ns agli ACK, o anche 250 ns ai dati, non cambia il numero di successi a 128, 144 e 160. Sono sensibilità separate. Nessun prezzo del silicio per RX-SYNC o SDMA128. Restano da verificare coerenza e proprietà dell'intera area DMA, sicurezza del burst e consumo globale.

Il conteggio per posto è 1.824 B di frammento, 192 di testa, 16 di descrittore e 4 di puntatore ARM. Misurare separatamente slab, allineamenti, pagine trattenute, cache e dispersione dei frammenti. Il [driver](https://github.com/gregkh/linux/blob/v6.12.119/drivers/net/ethernet/marvell/mv643xx_eth.c#L1640-L1695) consente fino a 4.096 descrittori RX, usa collegamenti espliciti e ritorno a zero per confronto. Verificare anche la soglia SRAM rispetto a DMA coerente. Sulla porta attiva il setter ferma e riapre il dispositivo e può fallire senza ripristinare il vecchio assetto. La presenza dell'interfaccia kernel non attesta la disponibilità dello strumento in root.

### Cosa possiamo prendere dai driver più recenti?

[mvneta SWBM](https://github.com/gregkh/linux/blob/v6.12.119/drivers/net/ethernet/marvell/mvneta.c#L2041-L2069) conserva il debito e restituisce fino a 64 elementi a [fine lotto](https://github.com/gregkh/linux/blob/v6.12.119/drivers/net/ethernet/marvell/mvneta.c#L2529-L2534). [mvpp2](https://github.com/gregkh/linux/blob/v6.12.119/drivers/net/ethernet/marvell/mvpp2/mvpp2_main.c#L3987-L4076) rifornisce il Buffer Manager durante il trattamento del pacchetto. Le [code](https://github.com/gregkh/linux/blob/v6.12.119/drivers/net/ethernet/marvell/mvpp2/mvpp2_main.c#L810-L826) e i [pool](https://github.com/gregkh/linux/blob/v6.12.119/drivers/net/ethernet/marvell/mvpp2/mvpp2_main.c#L915-L929) hanno campi distinti con le stesse costanti START e STOP. Entrambi isolano il reclaim TX dal conteggio RX. La 1.91 offre già il recupero a fine budget. Il controllo fine lotto da 16 è un riordino fra quanti, senza imitare il firmware mvpp2.

### Scaletta MAC per A e B

1. **Riserva statica.** Confermare configurazione, dimensioni reali, memoria dei ring e riempimento iniziale. Se è disponibile un percorso di gestione indipendente, preferire GE1 isolata. Alternare H3 128/160/256 con ritorno a 128, stessa offerta dati e ACK, MTU, TX, offload e moderazione. Controllare scarti, errori RX, IRQ, memoria, integrità, CPU globale/MiB, avanzamento dell'altro flusso e code di latenza. Se la porta non riparte o il refill è incompleto, fermarsi e ripristinare dal percorso indipendente. Nessun cambio sulla porta di gestione. Conservare 128 se manca pressione dimostrata.
2. **Ordine dei descrittori.** Le acquisizioni OPT-02 e il profilo passivo non registrano OWN futuro. Occorre una build diagnostica separata. Il [manuale 6281, sezioni 8.3.4.1–3](https://lafibre.info/images/free/201101_Marvell_Kirkwood_88F6281_3_Functional_Spec.pdf#page=127) descrive il primo descrittore di un frame multiplo restituito per ultimo. Sul 6282 isolare prima frame singoli validi. Registrare errori e FIRST/LAST nell'ordinaria consumazione, estremi dell'intervallo attivo, indici, debito, ordine di restituzione, giri del ring, buchi e retry. Non riprogrammare il puntatore. Misurare con sonda spenta, attiva e spenta, ring preallocato e scarti della sonda contati. Tenere separati i cicli con down/up, OOM e recupero.
3. **Controprova a una lettura.** Con N posti, C pubblicati e K = 25 per la soglia 104/128, C < K basta come allarme. Altrimenti, a indici stabili, il posto da osservare è `(rx_used_desc + N - K) % N`. Se i completamenti visibili formano un prefisso, OWN azzerato lì significa meno di K posti ancora in mano al DMA. Il conteggio esclude i buchi solo dopo pubblicazione completa. Il replay controlla 1.770.240 confronti ai confini con wrap e due controesempi con visibilità fuori ordine. Un bit a uno non dimostra che il posto sia libero per un nuovo frame.
4. **Criterio di scarto.** Campionare solo lo stato, con accessore idoneo a SRAM o memoria coerente e ordine delle letture verificato. Nessun payload futuro, unmap, scrittura o modifica della proprietà. Validare il descrittore sentinella contro una ricostruzione indipendente a campione e riletture ordinate, scartando istantanee instabili. Conservare gli avanzamenti e le barriere normali. Prima di ogni uso stimare falsi allarmi, mancate rilevazioni e perturbazione. Una contraddizione stabile esclude il classificatore esatto. L'assenza di contraddizioni non dimostra FIFO universale. Nessuna decisione di correttezza o riarmo affidata a questa stima.

## Cosa si può calibrare?

La [serie 85 usata per lo sviluppo 89](evidence/eth06/freeze-89-v1/clock.json) contiene 3.376 intervalli F2.5, 226,492 ms con IRQ e osservatore, al massimo 38 unità RX su 64. I 3.513 poll T0 hanno confini diversi. Se l'intero costo fisso e il costo lineare per unità cadessero nell'intervallo, la loro somma non potrebbe superare la durata. Il minimo di 1.385 ns e il minimo rapporto positivo di 6.684 ns per unità sono vincoli condizionati. L'ipotesi alta di 6.900 ns fissi più 1.800 ns per RX eccede 862 intervalli. Le due inferiori non ne eccedono nessuno. Il tratto marcato non garantisce di coprire tutto il costo fisso. Conservare i prezzi sintetici senza tararli su questi intervalli.

In ciascuna delle due serie il rango dei quattro conteggi poll, RX, TX e SKB restituiti è quattro. Aggiungere refill riusciti, map RX e unmap RX lo lascia a quattro. Queste tre colonne coincidono con RX. Aumentare di 100 ns il prezzo RX e sottrarli al refill darebbe lo stesso totale. Quattro finestre non lasciano gradi di libertà per controllare un fit a quattro prezzi. La validazione 89/91 del 94, con errore medio assoluto percentuale di 7,04% sugli IRQ e 6,57% sui poll, resta separata.

Nei [controlli 91](evidence/eth06/cache-91-v1/clocks85.json) 139 coppie ammesse distano 140 ns. I turni 92–93 verificano strumenti e percorsi, senza un costo indipendente per stadio. Il [blocco 94](evidence/eth06/char-94-v1/cost.json) conserva 50/54 pagine temporali, 48/52 finestre della campagna. Restano escluse 07, 28, 49 e 50. Mancano il controllo sched_clock 07, il riferimento ordinario 28 e la frequenza indipendente del timer. Le coppie vuote TX/RX valgono 27,59/27,34 tick Orion o 329,86/311,63 ns con ktime. La CPU OFF/contatori/OFF varia da 21,5 a 22,5 a 25,4%. Il riduttore parziale mantiene le classi e le unità originali. Neppure il supplemento 95 o i confronti applicativi successivi separano i prezzi.

**Prova futura per B.** Sullo stesso boot, prima OFF/contatori/OFF e controllo dell'orologio. Campionare separatamente callback vuote, RX a parità di byte con taglie diverse, TX a pari numero di descrittori ma diversa densità di fine SKB. Conservare ai bordi di ogni poll RX, debito e refill, tentativi e fallimenti, descrittori recuperati, SKB liberati, motivo di uscita, IRQ sovrapposti, tempo fino alla prima ripubblicazione e durata sotto lock. Stratificare per ACK e dati. Per distinguere operazioni collineari alternare per lotto marcatori interni ai soli stadi RX, refill, map e sync con coppie vuote. Separare i test DMA descritti in ASYM-01. Confrontare a sonde spente CPU globale per MiB, progresso TX e code RX, a domanda uguale e ordine inverso. Nessuna stima se mancano contrasto, clock o controllo della deriva.

## Come si riproduce?

Da `tools/kirkwood-sim/asym01` eseguire `./check-credits.sh`. L'argomento opzionale è la radice privata ETH-06 per rigenerare anche i campioni. `python3 -B credits.py --rows` restituisce le singole simulazioni. I valori sono ns, descrittori e conteggi. Nessuna prova ARM926 sostituisce le misure sul MAC. Ritorno operativo invariato, nessuna patch alla candidata.
