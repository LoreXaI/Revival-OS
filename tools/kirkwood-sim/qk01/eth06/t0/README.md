# ETH-06 F2.3 · Cause degli interrupt e recupero dei descrittori su H3

La raccolta distingue gli ingressi IRQ, le cause visibili e le richieste di interruzione sui descrittori. La replica host conserva gli esiti H3. Restano da verificare sul TS-419P+ copertura, effetto della sonda e tempi. L'esperimento lascia invariati la candidata, la configurazione di servizio e i parametri di interruzione.

## Fonti e replica

Riferimento Linux 6.12.119. Le impronte dei sorgenti del banco sono in linux-inputs.sha256. Per ottenere H3 applicare in sequenza C1, C2, H1, H2, H3 da tools/rc-int-01/ethernet/patches della revisione fa90289ee1a8e3f9b2740d2200a73ada5cd8c0e5 a una copia del driver originale. A ogni passaggio usare patch con fuzz zero. Controllare l'impronta finale 1898d6741ad3be5a6d1d08d7750cec2e9ea6f0c15a7a70fe94de29a90bcb86dd. Il ramo TX H3 alle righe 682–1146 coincide con r4 righe 669–1133. L'identità dei sorgenti non attesta un firmware in esecuzione.

Per il replay usare il driver H3 come file isolato e l'albero Linux originale separato. Preparare HISTORIC dalla revisione 389ded37b221669903200be7f369efce8482325c, conservando sotto la sua radice i percorsi docs/evidence/v1.91-rc1/tools/ethernet/{c0,c1,c2,eth-t0,irq-lifecycle}. Verificare historic.sha256. Dalla directory di questa fixture in una copia scrivibile, con percorsi assoluti ed esportati TREE (Linux originale), HISTORIC e H3, eseguire i due controlli seguenti.

```sh
sha256sum -c SHA256SUMS
sh verify.sh
```

La prova usa Python 3.10 o successivo, GNU patch e compilatore C host con ASan e UBSan. Esegue in una nuova directory sacrificabile. I patch completi H3→v3 e H3→v4 sono alternativi. La differenza v3→v4 si applica solo alla copia con v3. Entrambe le vie per v4 producono lo stesso file e la procedura inversa ripristina le rispettive sorgenti byte per byte. Il ripristino delle sorgenti è distinto dal recupero di una macchina fisica.

## Interpretazione

H3 usa INT_CAUSE mascherato, legge INT_CAUSE_EXT solo su riepilogo MAIN e limita EXT alle classi servite (driver righe 2178–2223, 2318, 2532). Gli istogrammi irq e napi coprono ogni raccolta a cattura attiva anche se il poll non ha un campione salvato. Lo stesso bit può riapparire. La combinazione riguarda le due letture in successione. Gli eventi fisici e i fronti della linea hanno granularità diversa.

| Indice | Significato |
| --- | --- |
| 0 | MAIN mascherata vuota, IRQ_NONE nell'handler o uscita dalla raccolta nel poll |
| 1–15 | Somma delle classi presenti, TX_END 1, TX su EXT 2, RX 4, link/PHY su EXT 8 |
| 16 | Riepilogo EXT senza classe servita e senza RX o TX_END, il driver restituisce comunque 1 |

La lettura TXQ_COMMAND già presente può escludere una coda attiva dal lavoro TX_END. La classe è rilevata prima di tale filtro. Otto code con lo stesso bit di classe valgono una osservazione. L'indice 0 non implica assenza di bit grezzi. L'indice 16 non stabilisce se la linea fosse ancora attiva alla fine del poll. La ripartizione esclusiva è in exclusive_hist. Le marginali by_class si sovrappongono, multiple conta le raccolte con almeno due classi.

Sul TX gli incrementi ie_head, ie_frag, ie_tso seguono i tre siti che impostano TX_ENABLE_INTERRUPT (H3 righe 977, 929, 781). Per SKB accettato è attesa una richiesta sull'ultimo descrittore. La sonda legge per il recupero il cmd_sts già locale (1070–1132). ie_normal e ie_forced contano il bit incontrato, ie_missing_skb segnala un dequeue vuoto. reclaim_owned registra lo stop su descrittore ancora del DMA e reclaim_empty una chiamata senza avanzamento. I due eventi possono coesistere. Nessuna modifica al bit, al riconoscimento delle cause o ai crediti del poll. Nessuna nuova lettura dei registri di porta.

Per intervalli della stessa porta usare separatamente ie_normal / ingressi IRQ, ie_normal / raccolte IRQ con TX ed eventualmente descrittori TX / poll. Mostrare numeratori, denominatori, cause miste ed estremi, omettere rapporti con denominatore zero. Sono rapporti fra somme. Il poll può raccogliere TX in assenza di un nuovo IRQ dedicato. Ingresso, richiesta, servizio NAPI, restituzione di un descrittore e completamento del DMA sono distinti. Un disavanzo fra richieste e recuperi può riflettere il lavoro in volo ai bordi. Link mutato, recupero forzato, errore di mappatura o mancato SKB richiedono arresto e conservazione separata.

Occupazione per evento dopo submit e dopo ogni chiamata di reclaim. Soglie inferiori 0/1/16/64/148/256/295/384, interpretazione stop e wake specifica per ring 512 e MAX_SKB_FRAGS 17. I contatori single aggregano teste ordinarie e dati TSO in unmap. Le pagine delle frag ordinarie sono distinte. Header e piccole copie coerenti saltano l'unmap. I fallimenti simulati di mapping sui percorsi ordinari mostrano l'assenza del controllo prima della pubblicazione. Nel secondo fallimento TSO il primo mapping valido non viene restituito nella funzione di submit e il cursore risulta avanzato. Prove esclusivamente sintetiche. Nessun errore va provocato sul banco.

## Lettura e confini

Build dedicata UP PREEMPT_NONE, softirq, porte stabili nello stesso namespace, senza NETPOLL, NAPI threaded o C0 separata. Il simbolo sperimentale CONFIG_MV643XX_ETH_T0 va definito per il solo oggetto del driver su copia di laboratorio. Nessun cambiamento a Kconfig predefinito. Inizio disattivato. Un unico controllore usa i parametri del modulo, previa verifica del profilo e del permesso di scrittura. Le due porte possono condividere port_num zero, quindi verificare gli ifindex e i percorsi fisici.

1. Fissare t0_ifindex per la prima banca, t0_peer per la seconda o zero per escluderla. Scrivere il passo positivo in t0_capture per azzerare e iniziare. I primi 256 campioni di ciascuna banca sono i poll 1+k×passo. I successivi selezionati incrementano lost. Il metodo può aliasare le raffiche.
2. Congelare con t0_capture a zero. Selezionare t0_port 0 oppure 1. Leggere t0_capture per t0_offset 0,2,4,… inferiore a saved. Con zero campioni leggere comunque pagina 0. Conservare le pagine concatenate nell'ordine per singola banca. La v3 usava quattro campioni per pagina. La v4 ne usa due. Preservare separatamente identità, boot e orari del controllore. Non mescolare catture anche se le intestazioni coincidono.
3. Dalla directory con historic/ disponibile usare `python3 -B decode_h3.py BANK` per dati sintetici. Il flag --physical richiede attestazione esterna. Il decodificatore riusa v1, verifica le somme, le maschere conservate e le pagine. Per letture omesse conserva il conteggio. Le cause IRQ e NAPI e i delta degli ingressi IRQ sono u32. Limitare la finestra ben sotto 2³² eventi, anche in presenza di riattivazioni. Non recuperare campioni persi e non usare per fit.

I due istogrammi per banca hanno scrittori distinti. L'handler aggiorna solo campi a 32 bit. Le letture per banco degli ingressi IRQ ai bordi del poll non sono simultanee. Il timestamp del riarmo segue la scrittura MAIN, non misura la deasserzione del livello. body_return_ns è interno al wrapper dopo il corpo noinline e prima delle ultime operazioni. I campioni comprendono attese e interferenze. Il tempo IRQ sovrapposto, i tempi di mapping per taglia e allineamento, le attese del bus e il tempo autonomo DMA restano ignoti.

## Verifiche e prossime qualifiche

Il replay in REPLAY.txt confronta H3 con v4 a simbolo assente, runtime spento e attivo. I risultati coincidono per 1.750 tracce Orion e 2.688 casi ring con 30.762 callback. La matrice sintetica prova 17 indici in entrambi i punti, comprese due code, bit estranei, TX_END con coda attiva e numero di letture e scritture MMIO. Prova anche la capienza dei dati esportati su pagina da 4 KiB. La fixture TX confronta 12 casi e 5 recuperi, incluso ring circolare, 499+499+2 byte e frammento a cavallo di segmento, con funzioni tso_* del sorgente Linux. Una verifica separata esercita arresto per ownership e recupero forzato. Il decoder copre tre banche sintetiche, 17 indici e 19 alterazioni rifiutate. I mock di tempo, locking, DMA, checksum e hardware non misurano il silicio.

Prima della qualifica servono build pulita ARM originale e diagnostica, controllo dimensioni e simboli, prova NETPOLL separata senza T0, regressioni dei servizi nel guest e verifica di rientro. Il guest VersatilePB esercita la 8139cp. Solo dopo accordo con operatore e titolare del banco si può valutare il turno fisico con soccorso RAM, smoke breve e guardie. L'immagine H3 corrente rimane invariata.

Verificare il clock effettivo. In drivers/clocksource/timer-orion.c righe 147–164 timer0 è un contatore MMIO discendente a 32 bit con frequenza letta dal clock. Per tale sorgente il periodo grezzo è 2³²/f secondi, distinto dai nanosecondi monotoni estesi di ktime_get_ns. Misurare monotonicità oltre due giri, quota di delta zero, minimo positivo e distribuzione dei costi della coppia di letture. Il delta di due clock adiacenti non stima l'intera sonda. Con stessa domanda e ordine bilanciato confrontare H3, diagnostica runtime spenta e accesa a passi diversi. Se cambia l'ordine osservato, limitarsi a intervalli e vincoli causali. Nessun costo unitario è deducibile dai soli contatori.
