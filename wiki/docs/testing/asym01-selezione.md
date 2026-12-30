# ASYM-01 · Quale intervento merita il banco?

**30 dicembre 2026 · Laboratorio offline, Linux 6.12.119, candidata 1.91 a6c926c.** Provare prima il ricevitore originale e la riserva **RX256 con H3 invariata**. Tenere RX160 come alternativa. Su NFSv3 la cessione a ext4 funziona nel guest anche dopo un errore iniettato. La qualifica di integrità resta separata. Nessun aggiornamento a NAS, candidata o stabile.

[Indice](index.md) · [Limite RX e copie](asym01-rx.md) · [NAPI](asym01-crediti.md) · [MAC e DMA](asym01.md) · [NFS-04](opt02phy.md) · [Kit e replay](https://github.com/LoreXaI/Revival-OS/tree/dfc170bad97e05c9e392659198914e56b54dcf40/tools/kirkwood-sim/asym01/convergence)

## Quale lavoro pesa sul core?

Nel [bilancio Ethernet](evidence/asym01-selezione/v1/ether.json), la ricezione doppia di 512 MiB raggiunge 69,557 MiB/s. Il bordo globale GE1 conta 736 tick occupati, di cui 195 utente, 230 sistema e 311 softirq. Sono **14,375 ms/MiB**, divisi in 3,809, 4,492 e 6,074. I 12,823 ms/MiB di processo si sovrappongono a questi conti. Anche eliminando tutto il tempo utente resterebbero 10,566 ms/MiB, circa 94,64 MiB/s a parità di ogni altro costo. È una sensibilità a capacità costante. Il limite del solo trasporto rimane da misurare.

| Componente | Evidenza e limite di attribuzione |
|---|---|
| Verificatore | 16 confronti integrali per MiB. In QEMU user il controllo completo costa 1,477 e 1,443 ms/MiB in più della sola ricezione. Il tempo utente include anche lavoro estraneo al controllo. |
| DMA, allocazione, refill | Nel singolo GE1 728,50 segmenti/MiB. Con un descrittore per segmento e ring equilibrato, altrettanti rifornimenti, map e unmap. Cache dei frammenti e reintegro non equivalgono a pagine nuove. |
| ACK e RX massivo | Nella finestra 7 del turno 85 il 2,178% dei segmenti **dati** entra per taglia in RX-SYNC. A 250 ns netti per breve bastano 5,57 ns aggiunti per pieno per annullare il vantaggio. Servono conteggi ACK distinti durante TX. |
| NAPI, GRO, TCP | 62,11 eventi softnet processed/MiB nel singolo GE1. Non identificano i cicli dei singoli stadi. Confrontare full, copy, trunc e splice con le stesse dosi. |
| SUNRPC e page cache | La prima copia TCP verso le pagine RPC rimane. Il vettore unico evita spezzature. La cessione elimina una copia di 4.096 B per ogni pagina adottata e completata. |
| Filesystem | Il reintegro aggregato sostituisce pagine cedute. Rimangono allocazioni, accounting, lock, journal e writeback. I tempi comprendono fsync e close. Impossibile separare il costo di ciascuno dai soli bordi. |

## Quali opportunità conservare?

Questa graduatoria aggiorna il registro del ramo. Il responsabile A mantiene la destinazione consolidata su main. La priorità indica la prossima decisione utile, senza implicare una promozione.

| Ordine e stato | Intervento e lavoro utile | Costo, continuità, rischio e prossimo controllo |
|---|---|---|
| 1 · Pronta per qualifica fisica | H3 RX128 con RX84, separare il verificatore | Nessuna patch. Controllo di integrità distinto per i consumatori senza copia. Stimare il disturbo con due ordini. |
| 2 · Pronta per qualifica fisica | RX256, poi RX160. Assorbire le raffiche | 509 KiB nominali in più sulle due porte per RX256. Nessun lavoro risparmiato a offerta regolare. Verificare riapertura, pressione cache, scarti, latenza e servizio concorrente. |
| 3 · Finalista sperimentale | RX-SYNC per pacchetti brevi | Patch locale. Prima dimostrare proprietà DMA dell'intera area e costo del ramo sui pieni. Misurare separatamente il ritorno degli ACK. |
| 4 · Finalista sperimentale | RX-PAGE 23 tmpfs dopo il controllo nativo | Elimina la seconda copia nelle pagine assenti. Lock e controlli pesano sulle riscritture. Verificare concorrenza ed errori. |
| 5 · Approfondimento indipendente | RX-PAGE 25 ext4 su estensione | Costo di una pagina di riserva per RPC idonea. Coinvolge VFS, VM e filesystem. Integrità e recupero prima di ogni prova su disco reale. |
| 6 · Approfondimento indipendente | SDMA128, poi CB128 e riciclo R1 | Verificare errata e coerenza prima di cambiare burst. Copybreak aggiunge copia e sync device. Per R1 distinguere contabilità locale e globale. |
| 7 · Approfondimento indipendente | Regolatore di porta | Controllare disponibilità e credito, poi beneficio a banda comparabile. Mancano letture sul silicio. |
| 8 · Archiviata | Anticipo fisso del refill, MAP2, EJP e regolatore Q0 | Il primo aumenta la permanenza RX. Le altre piste richiedono identità delle code, registri e condizioni PAUSE verificati. Riaprire solo con una perdita dimostrata. |
| 9 · Esclusa come politica generale | Modo 24, fermarsi al primo riscontro della RPC | Riduce i controlli in riscrittura, ma perde tutte le 4.032 cessioni possibili nella prova mista. |

Per B, conservare crediti separati, quanti, moderazione, riarmo NAPI e TX. La p1 809b8018 contiene già ethtool. Usare GE1 isolata solo se recuperabile, modificare il ring **a porta amministrativamente giù** e verificare stato e rientro. Il [protocollo Ethernet](https://github.com/LoreXaI/Revival-OS/blob/dfc170bad97e05c9e392659198914e56b54dcf40/tools/kirkwood-sim/asym01/convergence/ether/README.md) congela 128–256–160–160–256–128. Nei 30 stress ipotetici completano 13, 30 e 23 scenari rispettivamente per 128, 256 e 160. RX256 scende a 29 con 500 ns di costo aggiunto per arrivo. Conservare il minimo sufficiente, RX128 compreso, se il vantaggio non supera la dispersione dei controlli. La sequenza di restituzione OWN richiede un osservatore dedicato.

## Cosa cambia con NFSD modulare?

Nove avvii ammessi su ARM926, RAID1 sintetico LDMIA-U a due membri metadata 1.0, solo loopback. Sette usano NFSD e SUNRPC modulari. Due isolano ENOSPC sulla base originale integrata. Ogni fase prestazionale scrive 16 MiB + 37 B, NFSv3 TCP AUTH_SYS, esportazione sync, due worker, massimo 256 KiB. Il cronometro include apertura, invio, fsync e close. Verifiche integrali locali e client fuori tempo, con pattern diverso alla riscrittura. Ogni coppia ha 130 WRITE e due COMMIT senza repliche RPC. I 10 ms del tick globale includono entrambi gli endpoint. Nessuna estrapolazione a Feroceon.

| Modo | Prima scrittura nei due ordini, ms | Riscrittura, ms |
|---|---:|---:|
| 0 · parametri spenti nello stesso kernel tmpfs | 417,083 / 394,456 | 314,986 / 321,719 |
| 20 · tmpfs vettore unico | 389,659 / 397,711 | 318,689 / 318,846 |
| 21 · reintegro immediato | 386,484 / 372,700 | 321,755 / 323,739 |
| 22 · differito con ricerca separata | 391,483 / 376,440 | 330,031 / 322,723 |
| 23 · differito al punto di allocazione | 366,403 / 376,227 | 324,646 / 337,044 |
| 24 · stop al primo riscontro | 369,374 / 368,263 | 318,876 / 318,945 |
| 20 · ext4 vettore unico | 521,766 / 504,586 | 429,465 / 432,620 |
| 25 · ext4 offerta selettiva | 487,838 / 473,084 | 430,423 / 420,377 |

Il riferimento modulare senza patch è conservato separatamente in base1. In pair1 il segno del solo allineamento cambia. Anche il beneficio storico del differito con ricerca aggiuntiva cambia segno. Il modo 23 rispetto a 20 riduce il tempo del **5,97% e 5,40%** sulla prima scrittura, cedendo 4.096 pagine e lasciando 37 B. Sulla riscrittura costa **1,87% e 5,71%** in più. Con prefisso breve, short1, la prima riduzione vale 5,74% e 6,00%. Popolando la prima pagina di ciascuna RPC da 256 KiB, 22 e 23 adottano 4.032 pagine. Il modo 24 evita 4.032 tentativi di offerta in riscrittura piena, ma nel caso misto si ferma prima dei buchi.

La media oltre al payload, tolto il padding finale, include il marker TCP di 4 B. È 132 B su tmpfs, 116 B nel controllo breve e **128 B su ext4**, compatibili rispettivamente con prefissi XDR da 128, 112 e 124 B. La prova fault2 riporta il totale ext4 a 132 B variando il nome del guest. La media fisica NFS-04 suggerisce 128 B di XDR. La conferma puntuale richiede un singolo record completo. [Fixture e otto stati del file](https://github.com/LoreXaI/Revival-OS/blob/dfc170bad97e05c9e392659198914e56b54dcf40/tools/kirkwood-sim/asym01/convergence/nfs/fixture.md). Il file già popolato di NFS-04 rimane il controllo negativo.

## Come si salva la sorgente se ext4 deve azzerare il blocco?

L'[esperimento ext4](https://github.com/LoreXaI/Revival-OS/blob/dfc170bad97e05c9e392659198914e56b54dcf40/tools/kirkwood-sim/asym01/convergence/nfs/RX-EXT4.patch) limita l'offerta a estensione all'EOF, blocco e pagina da 4 KiB, ordine zero, pagina privata, intera e allineata. Esclude inline, cifratura, verity, DAX, journal dei dati e mapping utenti osservati. Rimangono il lock dell'inode e la preparazione delayed allocation. Il registro temporaneo conserva il contesto della sola chiamata. Il costo di propagazione resta nel confronto.

1. Il percorso prova la ricerca ordinaria con FGP_WRITEBEGIN senza creazione. Un riscontro mantiene il folio originale. Su assenza offre la pagina a filemap_add_folio, conservando lock, addebito e LRU. Una collisione EEXIST rimanda alla ricerca con creazione e conserva lo slot. Questo ramo è stato esaminato nel codice.
2. Una pagina di riserva viene richiesta prima della cessione. Senza riserva si usa la copia. Con inserimento riuscito si separa lo slot RPC, trattenendo il riferimento finché la preparazione ext4 non è conclusa. Nel caso ammesso il blocco è coperto per intero. Non servono letture o azzeramenti dei margini.
3. Su errore di preparazione, prima di folio_zero_new_buffers, il prototipo copia la sorgente nella riserva, sincronizza la cache, aggiorna slot e vettore, poi permette sblocco, troncamento e decisione nativa di retry. La riserva consumata disabilita altre cessioni nella RPC.
4. Su successo il codice avanza l'iteratore solo per il folio riconosciuto, conserva flush_dcache_folio e lascia write_end e sincronizzazione ordinari. L'adozione viene contabilizzata prima di write_end. Un ritorno corto o negativo dopo cessione interrompe il ciclo e riporta il cursore senza rileggere il payload sbloccato. Non è stato iniettato un guasto a questo stadio.

In guard1, estensione su ext4 con journal ordinato, passano **4.031 e 3.966 pagine su 4.096**. Restano 266.277 e 532.517 B alla copia ordinaria. Il contatore non distingue tutti i motivi di ripiego. La durata scende del **6,50% e 6,24%** rispetto al vettore unico. CPU globale 48→44 e 46→44 tick, circa 30,00→27,50 e 28,75→27,50 ms/MiB. In riscrittura zero cessioni, tempo +0,22% e −2,83%, CPU 38→38 e 37→39 tick. Il risultato include il reintegro SUNRPC nel lavoro del guest entro i bordi. L'eventuale lavoro rinviato oltre il bordo resta da separare. Due ordini non identificano la variabilità né il costo fisico per pagina.

**Prova di recupero.** Una patch esclusiva del guest impone ENOSPC una volta, a preparazione riuscita con BH_New. In fault1 e fault2 il folio originario risulta azzerato, la nuova sorgente contiene dati, lo slot identifica una pagina distinta ed ext4_should_retry_alloc concede il primo retry. Il contenuto completo supera il confronto. In fault1 segue la riscrittura. In fault2 si controlla direttamente il primo contenuto, con 3.967 cessioni, dopo smontaggio, e2fsck -fn e rimontaggio ro,noload. La copia di soccorso aggiunge 4 KiB una volta. La prova non simula l'esaurimento reale dei blocchi, né un'interruzione di alimentazione.

**Trasferibilità.** Sul profilo H3/96 della candidata, compilati kernel e moduli NFSD, SUNRPC ed ext4 con gli stessi quattro livelli sperimentali, senza iniezione. Simboli risolti e configurazione invariata. Il guest usa ext4 integrato. Nessun caricamento su Kirkwood. Servono ancora concorrenza, truncate, collisione, errore di allocazione reale, journal, writeback, scritture corte e recovery. Il prototipo rimane indipendente dalle finaliste Ethernet.

## L'anomalia precedente su tmpfs è risolta?

Resta aperta. Su kernel originale, due sequenze da nove casi confrontano worker mantenuti o riavviati, troncamento locale e remoto, inode nuovo, posizione di sync, fsync e scrittura riuscita. In 16 casi la richiesta da 256 KiB restituisce ENOSPC con 128 KiB corretti visibili. Nei due controlli si scrivono direttamente 128 KiB. Tutte le close registrate restituiscono zero. Dopo il ripristino e la nuova scrittura da offset 1 il primo byte è zero in tutti i 18 casi, anche dopo smontaggio e sync. Il byte 57 osservato nel [lotto precedente](asym01-rx.md) non è ricomparso. La sequenza cambia anche le attese. Nel caso ET del secondo ordine i byte scritti NFSD crescono di altri 131.072 fra i due bordi. Il contatore aggregato non identifica l'autore o l'istante di un'eventuale riscrittura.

## Come controllare le evidenze?

[Osservazioni e impronte](evidence/asym01-selezione/v1/observations.json) · [Riduzione e contrasti](evidence/asym01-selezione/v1/results.json) · [Manifesto](evidence/asym01-selezione/v1/manifest.json) · [SHA-256](evidence/asym01-selezione/v1/SHA256SUMS.txt)

Il kit contiene il replay Ethernet, la rigenerazione dei guest e dieci controprove del riduttore. Ricostruiti identici quattro zImage ARM926 e i rispettivi sei moduli. Tre esclusioni restano nel manifesto, compresa la prima bozza ext4 anteriore alla guardia sul mapping del file. I log completi restano nel deposito privato di C. Per tornare alla base basta usare il guest originale e scartare gli output della build di prova. Nessun cambiamento persistente da revocare.
