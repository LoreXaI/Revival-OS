# Preparazione del confronto fisico Ethernet sul TS-419P+

La serie per la r4 ha superato la build ARM e le review indipendenti. Il banco fisico usa ETH-04 con diagnostica attiva, il Device Tree della r4 e la RootFS1 storica abbinata alla USB r4. [Serie e misure sulla r4](kernel-mv643xx-experiment.md)

| Stadio LCD Lab | Diagnostica | zImage B | Wrapper sintetico B |
| --- | --- | ---: | ---: |
| Stock r4 | Spenta | 1.653.264 | 1.665.020 |
| ETH-00 | Spenta | 1.653.152 | 1.664.908 |
| ETH-00 | Attiva | 1.653.752 | 1.665.508 |
| ETH-01 | Spenta | 1.653.152 | 1.664.908 |
| ETH-01 | Attiva | 1.654.168 | 1.665.924 |
| ETH-02 | Spenta | 1.653.176 | 1.664.932 |
| ETH-02 | Attiva | 1.654.312 | 1.666.068 |
| ETH-03 | Spenta | 1.653.280 | 1.665.036 |
| ETH-03 | Attiva | 1.654.128 | 1.665.884 |
| ETH-04 | Spenta | 1.653.224 | 1.664.980 |
| ETH-04 | Attiva | 1.654.080 | 1.665.836 |

La ricostruzione indipendente coincide su 11 immagini ARM. Gli export coincidono sulle 6.301 righe, `depmod -n -e` non segnala simboli mancanti e Kbuild con `W=1` non riporta avvisi nel driver. Una seconda review ha confrontato byte per byte 49 moduli e 14 indici con la root r4. Le impronte `.notes` identificano la build in esecuzione anche a parità di `uname`. I wrapper con DTB sintetico verificano formato e margini del banco. I test NETPOLL di ETH-04 si limitano alla compilazione. [Impronte e risultati ARM](smb-server-data/mv643xx-lab-builds.tsv) · [Manifest e fixture](smb-server-data/mv643xx-lab.json)

## Recovery e abbinamento con la USB r4

| Riscontro | Stato |
| --- | --- |
| Recovery vendor del TS-419P+ fino a QTS 4.0.1 | Collaudata nella prima installazione e ripetuta prima della prova ETH-04 |
| Live CD vendor `live-cd-20130730.iso` | Disponibile, SHA-256 `7b1cbe7d6622d02d1a593b79dd545ab68da4bded05c6f69732e0ba890fb22def` |
| Immagine vendor `F_TS-419P+_20130611-1.1.10.img` | Verificata nell’ISO, 16 MiB, SHA-256 `1e25aed2176ed66ff1a2600c70338d68733f2f6ffd8abf759e8c87a763e4ec26` |
| Root USB r4 B | Verificata, SHA-256 `65c00ffdad2cb00efa58563571c1eae24d9935d3dbcceafa3640c78368f345fc` |
| Coppia LCD Lab per il rientro r4 | Recuperata da due copie storiche della NOR. La sezione `.notes` del kernel corrisponde a quella osservata sulla r4 in servizio. La RootFS1 include il percorso USB e la manutenzione dello stato r4, con i dodici moduli USB verificati byte per byte. |
| RESET con immagine Revival personalizzata | Fuori dal percorso qualificato |

La sequenza senza UART passa dal recupero vendor a QTS e poi dalla procedura storica di installazione Revival. Il RESET vendor ripristina il firmware in flash. Il soccorso Revival in RAM si avvia con il kernel e la RootFS1 già installati. Il kernel in servizio ha il driver Ethernet incorporato e non offre kexec. [Recovery ufficiale QNAP](https://www.qnap.com/en/how-to/faq/article/nas-recovery-guide-for-legacy-arm-based-nas) · [Guida QNAP alla programmazione della flash](https://eu1.qnap.com/Storage/Support/QNAP_x10_x19_NAS_flash_memory_Recovery_Guide.pdf#page=1) · [Esperienza fisica Revival da QTS](../../../wiki/docs/flows/first-install.md)

Per la strada NOR preparare prima il ritorno alla coppia r4 e tenere USB e dischi produttivi fuori dalla finestra di recupero. Usare le due copie NOR e la tabella MTD richieste dal preflight. La fase Revival riguarda il prefisso di `mtd1` e `mtd2`; rileggere anche U-Boot, ambiente, configurazione, ultimo blocco di `mtd1` e RootFS2. La preservazione nel recupero vendor va verificata per quella fase distinta. Avviare il soccorso e verificare termica, porte e root di prova prima di collegare i dati. Con una sola prova NOR, usare le fixture offline per attribuire gli stadi e congelare una sola variante fisica dopo le review, riducendo così le riscritture. [Preflight NOR](../../../kit/README.md#check-the-nor-footprint-offline)

## Piano di misura

1. Confermare il ritorno e identificare il kernel tramite `.notes`. Verificare link, moduli, storage, termica ed entrambe le interfacce. Conservare il Device Tree r4 e il pinmux GE1 su MPP20–23. La prova non include cambi al SATA integrato. [Censimento controller e pinmux](https://github.com/LoreXaI/Revival-OS/blob/388222a/docs/evidence/v1.91-rc1/sata-mv/hardware.md)
2. Con avvio temporaneo disponibile, confrontare stock, ETH-00 con e senza contatori, TX e refill separati, ETH-03 e recupero ETH-04. Misurare la candidata finale con diagnostica disattivata.
3. Ripetere in ordine bilanciato SMB isolato, NFS isolato, contesa su file distinti, contesa a cache calda e traffico RX sostenuto e bidirezionale. Rilevare SHA-256, pause e progresso dei servizi, residenza delle pagine e settori MD. Usare il misto con domanda NFS limitata e il check MD come prove successive.
4. Rapportare CPU e softirq ai MiB utili verificati. Registrare IRQ Ethernet, SATA e CESA, RX per poll, refill riusciti, tentativi e differimenti, ripoll senza RX e scarti per frame. A ring e identità stabili, `Δpoll_rx_desc − Δpoll_refill_ok` dà la variazione del debito. Tenere separati eventi di link, riaperture e reset.
5. Fermare lo stadio in caso di debito crescente, link instabile, timeout TX, errori DMA, regressione storage o digest errato. La prova integrata con Samba si giustifica solo se ciascuna variante porta un beneficio ripetibile.

Nel precedente banco r4 di circa 29 s, NFS concorrente ha portato Ethernet da 9.311 a 55.998 IRQ, circa 1.916/s, e SATA da 17 a 19 IRQ a parità di 360 settori MD letti. È un riferimento per CPU e IRQ, con lievi variazioni nelle scritture. Per IRQ disabilitati durante transizioni EDMA e contesa DMA o cache, il sorgente individua percorsi plausibili. L’effetto reale richiede prove con disco attivo e check MD, oltre alla prova con i file residenti. [Confronto IRQ r4](https://github.com/LoreXaI/Revival-OS/blob/388222a/docs/evidence/v1.91-rc1/sata-mv/smb-comparison.tsv) · [EDMA e coalescenza](https://github.com/LoreXaI/Revival-OS/blob/388222a/docs/evidence/v1.91-rc1/sata-mv/driver.md)

## Review indipendenti

La review del driver ha riapplicato la serie senza fuzz e ripetuto fixture NAPI e refill sotto ASan/UBSan. ETH-03 conserva le tracce di ETH-02. ETH-04 ha superato anche 254 maschere miste di code sane e differite con budget zero fra i poll attivi. Il refill ordinario è limitato a 64 tentativi, o 80 se ci sono buchi idonei all’ingresso. La scadenza del timer è condivisa per le code differite. Il limite TX ordinario esclude il recupero forzato dopo la perdita del link.

La review di avvio ha verificato build, ABI, configurazioni, wrapper, pinmux e disponibilità del recupero vendor. Lo studio delle due copie storiche ha confermato il riempimento a zero nel prefisso scritto di `mtd1`. Il banco ha riprodotto esattamente quella disposizione.

## Sessione fisica del 19 dicembre 2026

Il TS-419P+ ha ricevuto l’immagine ufficiale tramite il recupero RESET ed è tornato in QTS 4.0.1 con USB e vassoi rimossi. In QTS sono state scritte le sole regioni previste dalla procedura Revival, sette blocchi iniziali di `mtd1` e la RootFS1 in `mtd2`. Due letture integrali sono risultate identiche alla ricostruzione verificata. U-Boot, ambiente, configurazione NAS acquisita in QTS, ultimo blocco di `mtd1` e RootFS2 sono rimasti identici alla lettura precedente quella scrittura.

Il successivo avvio con USB e vassoi ancora rimossi ha esposto il soccorso autenticato su `eth0`. La root era in RAM, l’impronta `.notes` corrispondeva a ETH-04 con diagnostica e il SoC riportava 34,5 °C. Entrambe le interfacce erano presenti. Il solo collegamento cablato in questa fase era `eth0`.

Dopo il reinserimento dei supporti a NAS spento, la r4 è ripartita dalla USB. Il banco ha confermato il kernel ETH-04, i 29 contatori NAPI, il RAID1 completo e zero errori ext4 registrati. L’importazione del volume è rimasta in sola lettura. Il superblocco ext4 era marcato `clean` e riportava `needs_recovery`. La guardia del benchmark ha fermato la prova prima della creazione dei file sintetici. Il proprietario ha autorizzato la procedura nativa limitata al replay del journal. Il volume è tornato in lettura-scrittura con zero errori ext4. L’autorizzazione temporanea e il marcatore di replay sono stati rimossi. SMB e NFS sono ripartiti secondo le impostazioni di avvio esistenti.

| Finestra fisica ETH-04 | SMB MiB/s | NFS MiB/s | IRQ Ethernet | IRQ/s osservati | Poll NAPI |
| --- | ---: | ---: | ---: | ---: | ---: |
| SMB isolato | 3,20 | — | 427.933 | 15.715 | 4.728 |
| SMB e NFS, dopo preriscaldamento | 1,28 | 25,48 | 3.309.087 | 122.809 | 36.072 |

Le finestre nominali erano di 25 s. I campioni di IRQ coprono rispettivamente 27,230 s e 26,945 s. Il conteggio IRQ somma la classe Ethernet del sistema. I contatori NAPI provengono da `eth0` e sono acquisiti separatamente. L’esecuzione mista ha letto ancora 1.184 settori da MD e perciò la condizione rigorosa di cache residente è risultata falsa. Le copie completate hanno superato la verifica d’integrità. I contatori `rx_overrun`, `rx_dropped` e `tx_errors` sono rimasti a zero. I totali IRQ e poll differiscono di circa un fattore 91. Le finestre appartengono a sessioni diverse e non isolano il singolo handler, la causa né lo stadio responsabile.

La prova NFS isolata è stata interrotta e il misto su file distinti è stato omesso. La chiusura del banco ha rimosso file sintetici, account isolato e listener di prova, con servizio produttivo verificato invariato. La decisione è tornare al kernel r4 e conservare ETH-04 nel solo ramo sperimentale. [Dati aggregati](smb-server-data/r4-eth04-physical.tsv)

La review indipendente ha confermato il totale con i delta di `/proc/interrupts` e `/proc/stat`. Nel riferimento e in ETH-00 il top half riconosce le cause prima di mascherare la sorgente. Da ETH-01 a ETH-04 il top half verifica causa e maschera, maschera la sorgente e lascia il riconoscimento delle cause al poll. Il percorso dell’IRQ è identico nei quattro stadi. Il contatore di sistema comprende anche le invocazioni che restituiscono `IRQ_NONE`. [Diff ETH-01](../../../kernel/patches/6.12/ethernet/0001-mv643xx-separate-tx-reclaim-credit.patch)

La regressione offline compila i gestori estratti dalle sei versioni del driver e rivaluta la linea otto volte prima di eseguire il poll. Nei 48 casi, il modello in cui ogni evento passa dalla maschera principale produce un ingresso per evento per tutti gli stadi. Nel modello in cui una causa estesa può mantenere la linea attiva con maschera principale azzerata, un solo completamento TX produce otto ingressi per ETH-01–04, sette dei quali restituiscono `IRQ_NONE`. Stock ed ETH-00 ne producono uno. Con riconoscimento anticipato, RX isolato o TX_END isolato, tutti gli stadi rientrano a un ingresso. I due modelli sono ipotesi e non determinano il cablaggio reale di Kirkwood. [Fixture e comando di esecuzione](tools/ethernet/test-irq-level.py)

Prima di un altro caricamento occorrono una baseline per singola linea e una variante che isoli il momento del riconoscimento della causa. Acquisire ingressi, `IRQ_NONE`, riarmi e completamenti NAPI riusciti e attribuirli alla porta e al vettore Linux. Le verifiche attuali contano le chiamate a `napi_complete_done()` e lasciano da misurare i ritorni riusciti.

## Confronto delle correzioni offline

Nel 2009 il driver upstream ha acquisito una correzione per Pegasos. In chiusura della porta, azzerare la sola maschera principale poteva lasciare attiva la sorgente estesa. Il fix azzera prima la maschera estesa e poi quella principale, con rilettura di quest’ultima. Il precedente riguarda l’arresto dell’interfaccia su Pegasos. La manifestazione durante il poll sul TS-419P+ rimane da verificare. [Linux, commit fe65e70](https://github.com/torvalds/linux/commit/fe65e704534de5d0661ebc3466a2b9018945f694)

| Variante | Gestione delle cause e del riarmo | Risultato offline |
| --- | --- | --- |
| ETH-05A | Riconosce le cause abilitate nell’IRQ e le accumula sotto lock. NAPI acquisisce il lavoro e mantiene i crediti separati. | Un ingresso su TX0 isolato nel modello con linea estesa indipendente. |
| ETH-05B | Maschera entrambe le banche e riconosce le cause nel poll. Il poll legge le cause estese anche quando la maschera ne nasconde il sommario. | Un ingresso sullo stesso evento. Superate 3.175 combinazioni di riarmo e 10 interazioni W0C. |

Entrambe le varianti drenano le scritture prima di esaminare i ring. A rilegge `INT_MASK` dopo il mascheramento nell’IRQ e `INT_CAUSE_EXT` dopo il riconoscimento nel poll. B rilegge `INT_CAUSE_EXT` nel poll prima di esaminare i ring. Nel modello con scritture ritardate la rilettura impedisce che il riconoscimento di un TX cancelli il successivo evento sullo stesso bit dopo la scansione del ring. Un progressivo di completamento impedisce a una callback precedente di riabilitare gli IRQ dopo che una callback più recente ne ha rinviato il riarmo.

La suite indipendente ASan/UBSan ha eseguito 1.136 casi sui tre driver e su quattro combinazioni di linea e sommario. Copre cause TX, RX e link, IRQ condiviso, riarmo, arrivo di eventi durante il riconoscimento, budget zero e arresto con riapertura. Le due alternative hanno completato i casi con cause abilitate senza ripetizioni o perdita di lavoro. I due guasti introdotti nel simulatore sono stati riconosciuti. Nel caso avverso di un bit fuori maschera che mantiene il sommario alto, entrambe riportano `IRQ_NONE` ripetutamente e preservano il bit estraneo. Ogni alternativa ha superato anche quattro compilazioni dell’oggetto ARM con `W=1`, con diagnostica e NETPOLL attivi e disattivi. [Riproduzione e limiti](tools/ethernet/irq-lifecycle/README.md)

Le build ARM LCD Lab complete, con e senza contatori, conservano 6.301 export del kernel e 7.362 simboli di `Module.symvers`. I controlli delle dipendenze dei moduli sono passati. I wrapper sintetici entrano nei sette blocchi verificati del kernel con almeno 168.932 byte di margine. [Misure di build](smb-server-data/r4-eth05-builds.tsv)

La valutazione di una riprogettazione parte dai contratti già provati. ETH-05A separa acquisizione e riconoscimento nell’IRQ dal lavoro in NAPI. ETH-05B limita gli ingressi durante una raffica e legge le cause estese abilitate indipendentemente dal sommario. Nel modello una TX isolata richiede 7 accessi MMIO in A e 14 in B. Con un RX seguito da otto riasserzioni TX prima del poll, A gestisce 9 ingressi e B uno. Un eventuale ETH-05C deve mantenere il comportamento sulle raffiche di B e ridurre il costo sui casi isolati, con gli stessi crediti TX, RX e refill. I conteggi MMIO del modello sono distinti dai tempi CPU del NAS.

Il confronto fisico futuro parte dalla r4 originale, con contatori per vettore e una breve prova TX e RX separata. Il banco locale può interrompere il carico se la frequenza su quel vettore supera una soglia ricavata dal riferimento o se perde il monitoraggio. Il controllo è stato provato sinteticamente con superamento del limite, dati malformati e campioni assenti. La valutazione applicativa richiede integrità, CPU per MiB, progresso SMB/NFS e latenza delle code.

## Rientro alla r4 originale

Il secondo recupero vendor ha avviato QTS con USB e vassoi estratti. Le due riletture della coppia r4 ripristinata concordano con il preflight e preservano le regioni protette. Riavviato il NAS con i supporti, l’impronta del kernel coincide con il riferimento r4 originale e la root USB è disponibile.

L’importazione automatica del RAID1 ha incontrato entrambi i membri con metadata `active`, ruoli distinti, checksum validi, stesso contatore eventi e UUID corrispondenti alle policy registrate. Il journal ext4 risultava pendente e il volume è rimasto smontato. Dopo autorizzazione è partita la normale risincronizzazione MD con entrambi i membri presenti. Il collaudo di carico è sospeso durante il recupero. Questo caso mette in evidenza un percorso separato dall’assemblaggio degradato. Un primario completo con metadata coerenti ma sporchi richiede una procedura guidata che mostri verifica, conferma, avanzamento ed esito del recupero.

## Confronto r4, ETH-05A ed ETH-05B

Il banco fisico di prosecuzione ha utilizzato la stessa root r4, lo stesso Device Tree e kernel senza contatori aggiuntivi. La prova breve è stata eseguita nel soccorso in RAM con i supporti rimossi. Prevede quiete, trasmissione e ricezione di 4 MiB via SSH con SHA-256. Nella prova sostenuta SMB 3.1.1 cifrato, NFS e telemetria HTTPS hanno condiviso il NAS. Archivio sintetico separato, RAID1 inattivo e tre finestre di 60 s per ciascuna condizione NFS, libera e limitata a 8 MiB/s. La guardia osserva il vettore `eth0` e arresta il banco in caso di anomalie o telemetria mancante.

| Driver | Prova breve | Prova sostenuta |
| --- | --- | --- |
| r4 originale | 2/2 trasferimenti integri, zero IRQ non gestiti osservati | 6/6 finestre valide, `unhandled=0` a tutti gli estremi, 98 heartbeat del guardiano di stato e 419 del monitor IRQ senza interruzioni |
| ETH-05A | Ripetuta su due avvii, 4/4 trasferimenti integri, zero IRQ non gestiti osservati | Guardiano di stato terminato nella prima finestra dopo 9,9 s. Picco IRQ 2.121/s sotto la soglia e valore `unhandled=176` subito dopo. La condizione esatta che ha terminato il guardiano non è registrata. |
| ETH-05B | Arresto in quiete. 2.143 IRQ in 2,03 s per 25 pacchetti netdev, con IRQ non gestiti osservati. Seconda lettura passiva coerente. | Differita in seguito all'arresto della prova breve. |

Sulla r4 originale, con NFS libero, le mediane erano 1,07 MiB/s SMB, 24,40 MiB/s NFS, 40,95 ms CPU/MiB e 73,94 IRQ/MiB. Con domanda NFS di 8 MiB/s, 2,40 MiB/s SMB, 7,90 MiB/s NFS, 101,88 ms CPU/MiB e 70,42 IRQ/MiB. I p95 dashboard mediani per finestra erano rispettivamente 2.484 e 1.817 ms. Tutti i contenuti completati nella r4 sono stati verificati. Il banco interrotto su A e il controllo in quiete su B non forniscono una misura comparabile del costo CPU. Il campo Linux `unhandled` può essere azzerato fra gruppi di IRQ. Il tasso è calcolato sul contatore cumulativo del vettore.

A e B restano in sperimentazione. L'analisi offline parte dalle modifiche condivise nei percorsi IRQ e NAPI e dal riarmo dell'IRQ a livello da parte di Orion e del core Linux. In un controllo sintetico, l'effetto tardivo della maschera EXT con rilettura della sola banca indirizzata produce per B un ingresso aggiuntivo non gestito, con TX completata. I ritardi simulati della linea MAC o del pendente Orion possono produrre ingressi non gestiti anche su altre varianti. La causa fisica non è stata isolata. [Modello di propagazione e risultati](tools/ethernet/irq-lifecycle/README.md#propagazione-mac-e-controller)

La r4 può registrare `IRQ_HANDLED` per il solo sommario EXT, anche senza causa posseduta né lavoro eseguito. La stessa situazione può risultare `IRQ_NONE` su A e B. Prima di attribuire la differenza al silicio occorrono ingressi per vettore, esiti dell'azione, cause e descrittori trattati. Nei primi 9,9 s dei tre carichi r4 con NFS limitato, la media dei campioni IRQ era fra 642 e 683/s per 92–93 MiB osservati. Nell'unico passaggio A interrotto la media era 843/s per 88 MiB. Il campione rimane insufficiente per attribuire la differenza alla sola classificazione o per stimare un effetto prestazionale.

Il valore `unhandled=176` su A è lo stato esposto dal core IRQ alla lettura dopo l'arresto. `last_unhandled` colloca l'ultimo evento intorno a 112,70 s dall'avvio, compatibile con la finestra interrotta. Il numero totale di azioni non gestite e la causa MAC restano indeterminati. La r4 ha completato tutte le repliche con la stessa strumentazione, con un picco campionato di 3.338 IRQ/s e nessuna interruzione. Le misure per replica sono disponibili in formato TSV. `nfs_offer=0` indica NFS libero e `8` indica una domanda limitata a 8 MiB/s. I percentili della dashboard sono calcolati per finestra. [Misure r4](smb-server-data/r4-eth05-reference.tsv) · [Contatori Linux e audit NAPI](tools/ethernet/irq-lifecycle/napi-audit.md)

La coppia r4 è stata ripristinata e verificata con due riletture. Al ritorno da USB, il RAID1 completo si è montato automaticamente in lettura-scrittura, con zero discrepanze MD e zero errori ext4. Dashboard, Samba, NFS e rTorrent erano operativi. Le fixture temporanee e il TFTP di laboratorio sono stati rimossi.

## Esperimenti offline della serie C

| Esperimento | Evidenza | Limite da verificare |
| --- | --- | --- |
| C0 base | Contatori cumulativi per azione e per poll su r4, A e B. Le 24 compilazioni ARM comprendono diagnostica spenta, base, snapshot e riferimento nei profili normale e NETPOLL. Le tracce del modello con C0 base coincidono con quelle originali nei 5.443 scenari. | Gli accessi diagnostici e l'esportazione dei contatori hanno un costo da misurare sul NAS. I contatori di lavoro registrano i poll arrivati al punto di rilevazione. |
| C0 con snapshot | Quattro riletture MAC aggiuntive, abilitate separatamente, distinguono cause osservate ed esiti dell'azione. Nei controlli sintetici hanno cambiato il numero di ingressi in 1.885 scenari. | Le letture possono influire sulla propagazione delle scritture. Questo modo va qualificato in un confronto separato. |
| C1 | Solo il credito TX nel poll r4. Con budget 64, 63 descrittori TX, 16 RX già assegnati e 16 refill, la fixture osserva un poll contro due del riferimento. Superate quattro compilazioni ARM, 1.750 scenari Orion e 1.660 prove sui ring per variante. | Un RX ancora nel registro può attendere sotto TX continuo. Il diverso `work_done` può cambiare il completamento con differimento NAPI attivo, pur conservando la sequenza locale di ACK, mascheramento e riarmo. |
| C1 16–64 | Il credito 32 chiude il misto leggero in due poll con un picco di 96 operazioni contro 127 con 64. Nell'offerta sostenuta solo 64 conserva il primo servizio della RX ancora nel registro al poll 10 come r4. | La durata e l'attesa di Samba richiedono misure fisiche. Il primo confronto mantiene il credito 64 e la base comune a C2. |
| C2 | Il poll e gli helper estratti seguono il modello per 65.318 callback. La serie C dispone di 28 contatori C0 comuni, verificati su r4, C1 e C2 con 2.688 casi per stadio. | Una coda RX alta continuamente alimentata può tenere in attesa una coda bassa già assegnata. I limiti DMA di r4 restano riproducibili. |
| C3 | La patch separata recupera 64 buchi in quattro callback nel banco a estratti. Usa fino a 16 tentativi aggiuntivi per poll solo quando ha consumato RX ed esaurito budget e credito ordinario. | L'extra recupera il deficit aggregato e può concentrare ulteriore lavoro nella callback. |

A resta candidata di ricerca. B resta sospesa dopo l'anomalia osservata in quiete. Il riferimento operativo è la r4 originale. La qualifica futura richiede delta IRQ e byte utili riferiti alla stessa finestra, esiti dell'azione e del completamento, riarmi MAC e avanzamento dei descrittori. BQL, batching TX e Page Pool restano interventi indipendenti, successivi alla stabilizzazione IRQ.

## Sequenza per le prossime qualificazioni

| Fase | Oggetto | Evidenza richiesta |
| --- | --- | --- |
| C0 | Qualifica fisica della diagnostica sulla r4 | Confrontare diagnostica spenta e C0 base con lo stesso carico e una misura esterna del progresso. Misurare il costo dello snapshot MMIO in un confronto distinto. |
| C1 | [Credito TX indipendente](tools/ethernet/c1/README.md) | Gli scenari Orion e sui ring conservano la sequenza locale di ACK, mascheramento e riarmo. Misurare descrittori per poll, riarmi e IRQ per MiB per valutare la diversa cadenza sul silicio. |
| C2 | [Credito refill indipendente](tools/ethernet/c2-refill.md) | Sul NAS verificare ring e scarti a coda singola e quantificare il costo del passaggio finale. Per l'adozione generica resta aperto il caso a più code. |
| C3 | [Recupero controllato dei deficit](tools/ethernet/c3/README.md) | Confrontare progresso dei ring e costo del recupero sotto RX sostenuto e sotto pressione di memoria. |
| C4 | Raccolta delle cause durante il polling | Misurare letture MMIO aggiuntive, attesa massima di una RX ancora nel registro e progresso bidirezionale con la sequenza delle maschere originale. Trattare eventuale riarmo e correzione di `napi_complete_done()` come differenziali successivi. |
| C5 | BQL | Verificare simmetria fra accodamento, completamento e reset anche con TSO o errori. |
| C6 | Batching TX | Verificare che i descrittori diventino visibili alla periferica anche quando la coda si ferma o termina una raffica. |
| C7 | Page Pool | Qualificare ownership, mappature DMA, sincronizzazione, allineamento e rilascio durante stop e riapertura. |

Il prossimo banco fisico parte dalla r4. Prima si verificano offline il [guardiano](tools/ethernet/guard/README.md), il differenziale C1 e gli invarianti del progetto C2. I prototipi si provano con una sola modifica per gruppo. I crediti possono spostare il momento in cui NAPI termina anche quando la sequenza locale di ACK e riarmo è identica. La valutazione separa questi due effetti. Per C5–C7 il riferimento progettuale è `mvneta` in Linux 6.12.119. [Audit NAPI, BQL e Page Pool](tools/ethernet/irq-lifecycle/napi-audit.md)

Per C0 confrontare OFF e base con repliche bilanciate e stessa root, Device Tree, link, durata, carico e osservatore. Rilevare contatori di piattaforma e tempi CPU agli estremi. Tenere `ethtool -S` agli estremi della stessa finestra su tutti i gruppi, dato che la chiamata legge i registri MIB. Verificare integrità, throughput, pause dei client, IRQ e CPU per MiB, lavoro per poll e costo del monitoraggio. Un poll che rimane bloccato prima della registrazione richiede la sorveglianza del progresso da parte di un osservatore esterno. Il confronto base con snapshot resta distinto, perché le letture aggiunte possono cambiare il momento in cui diventano visibili le scritture MMIO.

### Controlli di avanzamento

| Proprietà | Cosa osservare nel modello |
| --- | --- |
| Accesso al lavoro RX | Distinguere le code RX già acquisite dalle cause ancora nel registro. Ripetere TX e RX su code diverse e sulla stessa coda. Rilevare stati ripetibili che lasciano una RX in attesa. |
| Deficit RX | Contare slot mancanti all'inizio e alla fine di ogni poll. Con allocazioni disponibili e domanda di refill entro il credito, distinguere nuovo deficit dal debito iniziale che C3 deve recuperare. |
| Poll senza progresso | Distinguere il rientro nel poll da un singolo poll che continua a rileggere una causa. Esigere quiescenza dopo l'ultimo lavoro consegnato nei carichi finiti. |
| Consegna al riarmo | Iniettare cause durante completamento e riarmo. Verificare il lavoro servito e quello eventualmente ancora pendente, incluse le transizioni con NAPI già schedulata. |
| Lavoro per callback | Controllare separatamente limite RX, recupero TX ordinario e tentativi di refill. Annotare i casi ereditati che eludono questi limiti, fra cui il recupero forzato dopo perdita del link e la rilettura di sommari estranei. |
| Recupero dopo OOM | Far fallire allocazioni consecutive, poi renderle disponibili e verificare il drenaggio del deficit con retry consegnati. Provare a parte il richiamo a budget zero e il caso del timer. |

Un carico finito che si esaurisce entro l'orizzonte del test verifica il progresso per quel carico. Una sequenza prolungata può esporre un limite o un controesempio quando ritorna allo stesso stato con lavoro in attesa. I risultati restano condizionati ad arrivi, disponibilità della memoria e consegna dei retry simulati. Il banco sul NAS dovrà misurare anche la durata dei poll e il progresso dei servizi, perché i crediti contano operazioni e non tempo CPU.

I casi di avanzamento includono [input finiti e TX continuo sui ring](tools/ethernet/c1/README.md), [deficit RX e memoria temporaneamente indisponibile nel modello C2](tools/ethernet/c2-refill.md#avanzamento-e-arresto-nel-modello-c2) e [consegna e quiete dopo completamento e riarmo](tools/ethernet/irq-lifecycle/README.md#progresso-intorno-al-completamento-e-al-riarmo). Il [confronto del lavoro per poll](tools/ethernet/compare-poll-work.md) espone separatamente le operazioni contate negli estratti r4/C1 e quelle modellate per C2 e l'ipotesi C3.

### Matrice fisica

| Configurazione | Confronto previsto | Stato |
| --- | --- | --- |
| r4 OFF ricostruita | Riferimento con il guardiano aggiornato | Kernel completo e wrapper verificati offline |
| r4 + C0 base | Costo e comportamento della diagnostica a parità di driver | Kernel completo e wrapper verificati offline |
| C1 + C0 base | Effetto del credito TX con la stessa strumentazione | Kernel completo e wrapper verificati offline |
| C1 + C2 + C0 base | Effetto del credito refill | Kernel completo e wrapper verificati offline |
| C1 + C2 + C3 + C0 base | Effetto del solo recupero dei deficit preesistenti | Patch separata e verifica offline. Inclusione fisica dopo il confronto C0–C2. |
| Configurazione selezionata, diagnostica spenta | Costo e comportamento della candidata per l'uso normale | Dipende dai confronti precedenti |

Lo snapshot MMIO di C0 ha una misura separata. Il guardiano aggiornato va usato prima sulla r4 di riferimento per tenere costanti strumentazione e criteri di arresto. La [scheda del banco](tools/ethernet/c-series-qualification.md) registra immagini, differenziali, identità di avvio e condizioni di rientro.
