# ETH-06 F6 · Dove intervenire sul percorso Ethernet di H3?

**Prima ipotesi da modellare, il riuso delle strutture SKB nel refill RX.** In parallelo va controllato il riarmo IRQ prima di simulare la coalescenza software. Sono quattro proposte di confronto, ordinate per dipendenze e lavoro evitabile. Il documento lascia invariati driver, coefficienti, candidata e soglie.

## Riferimento e provenienza

[Metodo 1.1](https://github.com/LoreXaI/Revival-OS/blob/5a193c8/wiki/docs/testing/metodo-laboratorio.md), simulatore `c6cfcce`, TS-419P+ P4, Linux 6.12.119 H3 ARMv5, un core, HZ 100. Riscontro sul sorgente H3 con SHA-256 `1898d6741ad3be5a6d1d08d7750cec2e9ea6f0c15a7a70fe94de29a90bcb86dd` ([identità del driver](segmentation.py)), configurazione `e6f1dd0846f208efe38330dc95c6bc0ce3b46c450e68a847b108ae424d547d06`. I numeri di riga H3 si riferiscono a questa copia. I link Linux consentono il confronto con la base. Il controllo è H3 con C2 e correzioni H1–H3. [L'audit upstream](https://github.com/LoreXaI/Revival-OS/blob/8862a08a48305f1b35a0b4e94f209da9ad6551fb/tools/ethernet-consolidation/upstream/README.md) evita di applicare due volte correzioni equivalenti.

Le [sessioni di validazione ETH-T0](../../../../wiki/docs/testing/eth06.md#quali-osservazioni-sono-indipendenti) e le riserve restano escluse dalla scelta, dai coefficienti e dalle soglie. La ricerca usa codice e precedenti di progettazione. Nessuna nuova misura.

## Perché RX e TX hanno costi diversi?

* **RX**. Per ogni descrittore H3 legge lo stato, esegue la barriera, restituisce la mappatura DMA alla CPU e controlla la lunghezza. Solo dopo passa il pacchetto valido a `napi_gro_receive`. Il refill richiede ancora buffer, allineamento, mapping e pubblicazione ordinata del descrittore (H3 506–660, [base Linux](https://github.com/gregkh/linux/blob/v6.12.119/drivers/net/ethernet/marvell/mv643xx_eth.c#L506-L660)). [Il rapporto IPv4](../../../../wiki/docs/testing/eth06.md#quanto-aggrega-ipv4-in-ricezione) stima il raggruppamento nel namespace. Non individua né la porta né il costo del refill.
* **TX**. Un solo SKB può servire più trame. La segmentazione software Marvell costruisce comunque intestazioni e descrittori e mappa i dati. Il completamento libera le mappature e usa `TX_ENABLE_INTERRUPT` anche per ritrovare lo SKB da consumare (H3 743–889, 1070–1138, [TSO](https://github.com/gregkh/linux/blob/v6.12.119/drivers/net/ethernet/marvell/mv643xx_eth.c#L725-L889)). Sopprimere quel bit richiederebbe una nuova prova del rilascio. Dopo corruzioni NFS su Kirkwood fu [proposta la disattivazione di TSO](https://lists.openwall.net/netdev/2014/11/01/9). Il [caso SMB su NSA325](https://lists.openwall.net/netdev/2015/10/18/19) richiama allineamento e pubblicazione del primo descrittore. In [Revival](../../../../wiki/docs/testing/eth06.md) TSO spento ha raggiunto il veto IRQ a domanda libera. A 4 MiB/s la deriva CPU dei controlli ha superato la soglia.

Questo spiega una differenza strutturale nelle operazioni. Il rapporto tra velocità, le perdite e le pause dipendono anche da ACK, peer, scheduling e disponibilità del worker. Nessuna attribuzione causale da sole medie.

## Quattro confronti discriminanti

### 1. R1 contro il refill H3, poi eventualmente R1B

Riportare solo il delta [MEM-01 R1](https://github.com/LoreXaI/Revival-OS/blob/29214f170259a58575da8ffac3a038b355db3cd1/tools/kirkwood-sim/mem01/R1.md). Usare `napi_alloc_skb` nel poll in softirq servita, IRQ abilitate, fuori hardirq, con `NET_IP_ALIGN == 2`. Conservare il percorso H3 in apertura e negli altri contesti. Verificare posizione dei dati, spazio DMA, riserva di due byte, errori di mapping, retry OOM e chiusura. [Linux usa già frammenti di pagina in entrambi i percorsi idonei](https://github.com/gregkh/linux/blob/v6.12.119/net/core/skbuff.c#L729-L881). Il guadagno plausibile riguarda soprattutto la cache delle strutture SKB. Il numero di mapping rimane uguale.

Nel [confronto ARM storico](https://github.com/LoreXaI/Revival-OS/blob/8862a08a48305f1b35a0b4e94f209da9ad6551fb/tools/ethernet-consolidation/review/README.md#L10-L25) ETH-H e R1 attraversano 124 parole con un refill riuscito, 1.759 e 1.684 con sedici. Sono conteggi di percorso. R1B sposta la guardia fuori ciclo e risparmia `7n−13` parole rispetto a R1 solo per n successi a budget consumato. Modellare separatamente turni brevi, incompleti e fallback. Verificare CPU per trama, memoria di picco e pause durante il rinnovo della cache.

### 2. Rilascio TX compatibile con la cache NAPI

Confronto fattoriale H3/R1 × rilascio attuale/`napi_consume_skb`. Limitare la variante al reclaim ordinario NAPI (H3 1122 e 2333) passando il **budget NAPI originale** separato dal limite di descrittori TX. Mantenere il rilascio ordinario per link, arresto, reclaim forzato e fuori contesto. [Il kernel](https://github.com/gregkh/linux/blob/v6.12.119/net/core/skbuff.c#L1494-L1519) con budget zero usa `dev_consume_skb_any`, senza ultima referenza ritorna e gli FCLONE seguono un altro rilascio. Stimare il tetto da SKB finali idonei, mai dal numero di trame. Misurare durata sotto lock e beneficio nelle due direzioni sullo stesso core. Scartare se il costo di riciclo supera i riusi. Il payload DMA resta separato.

### 3. Riarmo NAPI prima di qualsiasi modifica dei tempi

H3 2355–2359 scrive `INT_MASK` anche se `napi_complete_done` restituisce falso. [Il contratto NAPI](https://github.com/gregkh/linux/blob/v6.12.119/Documentation/networking/napi.rst#L83-L146) richiede successo per riabilitare gli interrupt. [Il core](https://github.com/gregkh/linux/blob/v6.12.119/net/core/dev.c#L6422-L6491) può rifiutare per busy poll, servizio netpoll, evento sopraggiunto o differimento temporizzato. La [sonda T0](t0/t0-h3-v4.patch) prevede già `accepted` e `denied`. L'esistenza del ramo non ne prova la frequenza su H3.

Confrontare anzitutto il solo riarmo condizionale a tempi invariati. Provare una IRQ durante il completamento, riprogrammazione, budget zero, retry OOM, chiusura e riapertura senza perdita di progresso né accesso dopo rilascio. Solo dopo separare `gro_flush_timeout` da `napi_defer_hard_irqs`. Con HZ 100 il [repoll ordinario a peso esaurito](https://github.com/gregkh/linux/blob/v6.12.119/net/core/dev.c#L6970-L7012) scarica tutti gli aggregati ancora presenti. H3 può restituire l'intero budget anche per credito TX o refill esaurito con lavoro pendente (2314). Distinguere tali cause, eventi link, RX e poll vuoti.

Tenere 64/64/64, turni da 16 e [250/0 µs](https://lists.openwall.net/netdev/2009/02/25/44) come controlli. [Revival](https://github.com/LoreXaI/Revival-OS/blob/8862a08a48305f1b35a0b4e94f209da9ad6551fb/tools/ethernet-consolidation/review/README.md#L10-L25) ha sospeso RX 64 µs per IRQ non gestite. TX 32/64 µs ricade nella deriva dei controlli. Raddoppiare il turno ha allungato il massimo sotto lock in 376/500 episodi sintetici.

### 4. DMA persistente solo se il costo residuo lo giustifica

Confrontare con il migliore fra H3 e R1 a durata di possesso e RAM uguali. [MEM-01 R2/R3](https://github.com/LoreXaI/Revival-OS/blob/29214f170259a58575da8ffac3a038b355db3cd1/tools/kirkwood-sim/mem01/driver/README.md) evidenzia dipendenza da sincronizzazione DMA, permanenza nello stack e memoria trattenuta. [Netdev](https://lists.openwall.net/netdev/2008/11/18/81) documenta i limiti dimensionali del riciclo. [Marvell vendor](https://github.com/MarvellEmbeddedProcessors/linux-marvell/blob/c8ae519736bba6de02ace596b438f14d168648ae/drivers/net/ethernet/mvebu_net/neta/net_dev/mv_netdev.c#L1431-L1464) e [mvneta](https://github.com/gregkh/linux/blob/v6.12.119/drivers/net/ethernet/marvell/mvneta.c#L3347-L3388) sono precedenti su altri MAC. H3 non include `PAGE_POOL`. Prima di riaprire [page_pool](https://github.com/gregkh/linux/blob/v6.12.119/Documentation/networking/page_pool.rst) servono distribuzioni di vita dei buffer, sync CPU/dispositivo, fallback a pool esaurito e rientro con riferimenti pendenti.

## Confronto comune

A byte, MSS, peer, offerta e numero di porte confrontabili separare CPU totale e processo, IRQ per MiB, poll per causa, trame per SKB, mapping e fallimenti, tempi sotto lock, attese e progresso al ricevente. Riportare massimo intervallo senza progresso e minimo su 1 e 5 s dove la durata lo consente. Una riduzione locale che peggiora la coda, l'integrità o il rientro non giustifica una promozione. QEMU può verificare i contratti software. DMA, costi e contesa delle due porte richiedono il Kirkwood.

## Quanto costa il lavoro simultaneo su un solo core?

[Riduttore](f6_cross.py) e [regressioni](test_f6_cross.py). Da QK-01 eseguire `python3 -B -m unittest eth06.test_f6_cross`. La funzione `eth06.f6_cross.run()` restituisce dati, impronte degli ingressi e limiti. Nessun input dalle riserve o dalla validazione 85.

### Stessa dose TCP, due singoli a confronto con il doppio

Nel [lotto 84a](../../../../wiki/docs/testing/evidence/eth06/turn84-v1/plateau-84a.json) i due trasferimenti simultanei da 256 MiB precedono i singoli della stessa taglia su GE0 e GE1. A domanda libera il tempo è quello fra primo I/O e ultimo progresso. Per i singoli si sommano le due durate, per il doppio si prende l'unione. I costi medi usano la somma delle CPU dei **processi locali** divisa per la somma dei contatori TCP dati del NAS, `data_segs_out` o `data_segs_in` secondo il verso. Ogni confronto copre 512 MiB.

| Verso NAS | Singoli, µs CPU/segmento | Doppio, µs CPU/segmento | Δ CPU processi | Δ durata utile |
| --- | ---: | ---: | ---: | ---: |
| TX | 2,568 | 5,214 | +984,09 ms | −1.213,29 ms |
| RX | 17,448 | 17,615 | +61,65 ms | −274,62 ms |

In TX la riduzione del tempo trascorso convive con quasi un secondo di CPU in più. In RX il ricevitore confronta anche il contenuto. I contatori comprendono le ripetizioni osservate. Nessuna sottrazione di CPU dalla durata e nessuna somma dei tick globali di finestre sovrapposte. Restano ignoti costo del solo driver, ripetibilità e contributo dell'ordine.

Il [secondo estratto delle stesse osservazioni](../../../../wiki/docs/testing/evidence/eth06/gro-v1/h3.json) concorda per porta e numero di segmenti. In RX doppio, 372.705 segmenti divisi per 30.444 incrementi globali di `softnet.processed` danno 12,242. Il rapporto IPv4 in questa finestra rimane ignoto. A durata invariata, un punto percentuale di core corrisponde a 197,5 ns per segmento **oppure** 2.418 ns per incremento. Sono due denominatori dello stesso ipotetico risparmio. Per [MEM-02](../mem02/ethernet/README.md), con MTU 1500 ogni frame del percorso RX ordinario riuscito comporta una mappatura e uno smappamento di 1.536 B ciascuno e 180 B di azzeramenti espliciti. GRO può ridurre le consegne successive. La contabilità DMA resta per frame. Il numero di trame fisiche e i trasferimenti DRAM non si ricavano dai segmenti TCP.

### Quale costo può spostare la granularità SMB?

Per 49 MiB il [replay funzionale MEM-03](../../../../wiki/docs/testing/evidence/mem03-close/v1/host.json) verifica le quattro combinazioni di raccolta diretta e riuso del socket sul profilo 6 × 8 MiB + 1 MiB. Con messaggi idonei allineati a 16 B, la [raccolta diretta MEM-02](../mem02/samba/direct/README.md) conserva 122.816 B per READ. Il [conteggio delle chiamate S1](../mem03/socket/utility.py) considera genitori, figli, invio, ricezione e chiusura. Per i limiti inferiori sono confronti condizionali.

| Limite READ | READ | Raccolta diretta, B | Chiamate S1 con riuso |
| --- | ---: | ---: | ---: |
| 8 MiB | 7 | 859.712 | 1.776 |
| 2 MiB | 25 | 3.070.400 | 2.064 |
| 1.792 KiB | 28 | 3.438.848 | 2.016 |
| 1 MiB | 49 | 6.017.984 | 2.352 |
| 256 KiB | 196 | 24.071.936 | 4.704 |

A 1.792 KiB si raccolgono più byte che a 2 MiB ma occorrono meno chiamate per effetto dei lotti da 120 KiB. La stessa contabilità è disponibile per 4.097 MiB solo come scenario. Sommare al vantaggio di direct il migliore allineamento delle copie eliminate conterebbe due volte lo stesso lavoro.

In [84c](../../../../wiki/docs/testing/evidence/eth06/mixed84-v1/mixed.json) la finestra PC che racchiude HTTPS su GE1 dura 2,083 s dentro i 3,071 s fra primo e ultimo progresso SMB su GE0 (67,80%). Il client HTTPS registra 1,307 s sul proprio orologio. I tempi documentano la contemporaneità osservata dal PC. Mancano tempi di esecuzione per servizio, taglie delle READ in questa prova e controllo isolato per attribuire una penalità.
