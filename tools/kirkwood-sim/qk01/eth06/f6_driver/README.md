# ETH-06 F6 · Un solo driver diagnostico per otto assetti

**Uso esclusivamente sperimentale, TS-419P+ H3 su Linux 6.12.119 UP PREEMPT_NONE.** Il generatore parte dal driver ETH-T0 v4 + F2.5 v2 del turno 85. L'oggetto ARM ricostruito e i rami C provati offline permettono di preparare un turno fattoriale. Restano da verificare IRQ, DMA, costo, riuso effettivo delle strutture e rientro sulla macchina. Solo B opera sul banco. Nessun selettore fa parte della candidata.

## Qual è il contratto?

Su ogni interfaccia del driver, `/sys/class/net/<nome>/f6_mode` è un attributo 0600. Tre cifre binarie obbligatorie nell'ordine **NAPI, R1, TX**, con un solo LF facoltativo. Lo stato iniziale è `000` per ciascun nuovo dispositivo. I valori `000 001 010 011 100 101 110 111` sono indipendenti fra porte. Validare nome, ifindex e parent prima e dopo l'uso. Le due istanze Kirkwood hanno entrambe `port_num=0`. La scelta risiede nella struttura privata del dispositivo e sopravvive a chiusura e riapertura dello stesso oggetto. Una nuova registrazione riparte da zero.

* **NAPI**. Se il completamento è negato con bit attivo, nessuna scrittura di INT_MASK. Con bit inattivo resta il riarmo H3. Salviamo maschera, base e selezione prima di `napi_complete_done`, senza riprendere la proprietà delle code dopo la chiamata. Il retry OOM, i crediti 64/64/64 e il caso budget nullo restano invariati.
* **R1 RX**. Nel solo refill da poll, in softirq servita, IRQ abilitate e NET_IP_ALIGN=2, usare `napi_alloc_skb` con due byte in meno. Linux riserva già quei due byte. In H3 il DMA copre anche il prefisso che il MAC scrive, poi il driver lo salta. Su SKB nuovo lineare vuoto, ripristiniamo inizio e coda prima del mapping e manteniamo il riallineamento e la riserva finali H3. Il delta MEM-01 R1 riguardava un diverso ordine di mapping. In apertura o fuori contesto resta `netdev_alloc_skb`. Il fallimento segue il retry nativo, senza seconda allocazione immediata.
* **TX**. Usare `napi_consume_skb` per lo SKB a fine catena, in softirq servita con IRQ abilitate, dopo il rilascio DMA. Passare il budget NAPI originale, separato dal credito per i descrittori. Gli errori sono ricordati sulla coda fino a fine SKB anche se divisi fra due reclaim. Arresto, errore, budget nullo e reclaim forzato conservano il consumo ordinario. La chiamata può lasciare riferimenti o seguire il percorso FCLONE. Una chiamata non prova quante teste siano rientrate nella cache o abbiano servito l'altra porta.

## Quando si può cambiare assetto?

1. Terminare il trasferimento, chiudere gli endpoint e verificare drenaggio e guardie. L'esclusiva esterna di B resta necessaria anche a sonde spente. Il driver ignora quali servizi abbiano un carico in corso. Terminare eventuali catture, esportare le evidenze congelate, chiudere i lettori e rilasciare le banche con il comando storico `f25_sizes=0`. Un vettore di cinque zeri è un'altra sintassi, non accettata.
2. Leggere entrambe le configurazioni e saltare ogni scrittura già soddisfatta. Per i cambiamenti usare la stessa custodia sysfs del turno 85, includendo i soli attributi netdev esplicitamente autorizzati. Richiesti CAP_NET_ADMIN, sistema operativo e dispositivo registrato. RTNL è preso senza attesa per evitare lo stallo su unregister. Il mutex F2.5 e l'esclusione locale dei bottom half serializzano il cambio rispetto a preparazione, catture, esportazione e poll su H3. Scrittura vietata se T0 è attivo, pendente o congelato, oppure F2.5 è preparato, attivo o aperto. Il percorso di sola verifica dello stesso valore lascia intatte le banche.
3. Rileggere **entrambe** le porte e verificare il ripristino del mount prima del traffico. I due aggiornamenti non costituiscono una transazione atomica. Se uno fallisce, niente carico. Ripristinare gli assetti iniziali e verificarli su entrambe le interfacce. In caso di rinomina, sostituzione o dubbio sul proprietario, sospendere le mutazioni. Prima dell'uscita dal turno tornare a `000` su entrambe, rilasciare le sonde e provare il ritorno H3/P4.
4. Nessuna riscrittura o rimappatura dei ring durante la selezione. Tutti gli assetti mantengono lo stesso contratto di proprietà e geometria. Separare il riscaldamento dalla misura. Su configurazione attestata a **una coda attiva** per verso verificare avanzamento di almeno due giri per ring e porta interessati con il traffico previsto. Usare le dimensioni reali, i valori predefiniti sono 128 RX e 512 TX. Per RX controllare anche i refill riusciti, per TX i descrittori reclamati e le code finali. Con più code un totale per porta non dimostra i giri di ogni coda. A sonda spenta distinguere dose imposta da giri direttamente attestati. Uno SKB TSO può coprire molti descrittori. L'avanzamento non dimostra l'eliminazione di tutti gli SKB in uso altrove.
5. Confrontare H3 esterno con `000` a sonde spente per il costo complessivo della build. A pari assetto e allocazione, OFF → ON → OFF misura la perturbazione aggiuntiva delle sonde, con F2.5 separata. Il controllo `000` conserva i rami diagnostici e la memoria relativa. Per l'eventuale integrazione estrarre solo i delta approvati senza selettori e ripetere la regressione.

## Come distinguere configurazione e percorsi esercitati?

Con T0 attivo le banche sono attribuite per ifindex. Dopo lo stop e prima del rilascio, leggere `/sys/class/net/<nome>/f6_stats` (0400). Una banca assente o non congelata non equivale a zero eventi. Il formato ASCII è `f6-v1 IFINDEX MASK_DEC R1_CALLS R1_MAP_OK TX_NAPI_CALLS NAPI_REARM_SUPPRESSED`. La maschera è qui decimale. Le ultime quattro colonne sono contatori a 64 bit azzerati all'armamento T0.

Il decoder [decode.py](decode.py) verifica l'identità, i contatori e le righe originali. Nel formato storico il motivo `write` identificava il ramo di completamento. F6 conserva il codice e indica una scrittura omessa con timestamp zero solo per rifiuto a riarmo condizionale attivo. Per riusare i controlli cronologici v4 in memoria, il validatore verifica lo zero nei due originali e confronta l'estremo del completamento con se stesso. Il risultato esportato usa `reason=suppressed`, `rearm_ns=None` e impronte degli ingressi originali. La validazione storica resta immutata. Separare letture scartate, salti di campionamento e perdita di copertura. L'assenza di completamenti negati lascia il beneficio del riarmo non identificato.

## Riproduzione

Dalla radice QK-01, con sorgente T0.c v2 originale, albero e directory Kbuild H3, compilatore ARM e QEMU user. Usare una cartella privata nuova. La ricetta [build.py](build.py) riusa direttamente [objects.py](../f25/build-v2/objects.py) e richiede prima la riproduzione esatta dell'oggetto storico.

```sh
python3 -B eth06/f6_driver/build.py "$T0_SOURCE" "$TREE" "$BUILD" "$WORK/arm"
python3 -B eth06/f6_driver/replay.py "$T0_SOURCE" "$WORK"
python3 -B -m unittest eth06.f6_driver.test_decode
python3 -B eth06/f6_review/replay.py "$WORK/arm/T0.c"
```

[Il replay](replay.py) estrae dal sorgente derivato i corpi effettivi di poll, refill, reclaim e contabilità. Host ASan/UBSan e ARM926 in QEMU user, riallineamento 0 e 16, otto configurazioni con contatori spenti e accesi. Include due ricambi del ring RX sintetico, un giro TX, errore DMA, fallimento di allocazione, timer, rifiuto e successivo completamento, errori TX tra descrittori e ripieghi. A credito esaurito si attende il repoll completo. Il servizio di allocazione, i registri MMIO, i lock e il completamento del core sono sostituiti. Il [replay indipendente](../f6_review/replay.py) controlla anche i setter e il formato binario ARM.

Su ARM l'oggetto F6 cresce di 1.445 B text, 44 B data e 64 B BSS rispetto a ETH-T0/F2.5. Il frame massimo resta 200 B. Il refill passa da 40 a 56 B di stack, il reclaim da 64 a 72 B. Sono dimensioni statiche. Servono ancora le misure di CPU, IRQ, memoria, perdita, integrità e continuità del servizio sul silicio.
