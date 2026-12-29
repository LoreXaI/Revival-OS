# R-ML-02 · Quale composizione trasferire al Kirkwood?

**Per la controprova sul NAS conservare REF, C4 e LDMIA originali.** LDMIA con R e riuso a 64 KiB rimane la finalista sperimentale per la continuità a velocità regolata. Il risparmio CPU non è ripetibile in tutti i confronti e la memoria aggiuntiva resta impegnata. Nessuna aggiunta supera la [selezione primaria](evidence/r-ml-02/v1/ranking.json). Nessuna promozione nella 96.

Il risultato che cambia la lettura del rischio riguarda le [pause da 16 ms](r-ml-02-pause.md). Il fenomeno si riproduce anche a pool nativo. Nel guest emerge una dipendenza dal costo degli aggiornamenti persistenti di MD sui dischi virtuali. Sarebbe prematuro escludere l'assembly o il riuso per questa sola firma. Resta invece un controesempio indipendente con lo scrittore.

## Quali costi stiamo confrontando?

Esperimento offline di C con revisioni indipendenti di pool, carichi, fasi, recupero, code, clock e percorso ARM. [Metodo Revival 1.1](https://github.com/LoreXaI/Revival-OS/blob/9b23c442bbd9886ce3a7eca41c83107bad93c1a0/wiki/docs/testing/metodo-laboratorio.md). Base [R-ML-01](r-ml-01.md) a 877b5ef, comune a [RAID1-OPT-01](raid1-opt-01.md) fino a 0efa96c. Il confronto con b79d163 conserva identici i sorgenti del guest e le patch dei due helper. Da questa seconda revisione provengono i nuovi dati fisici dei pannelli v13 e v15. [RAM1](https://github.com/LoreXaI/Revival-OS/blob/295f13f24b0ab5d30ae929c0906ff4b455eb888c/wiki/docs/testing/mem04c-ram1.md) e QK-01 restano distinti dal nuovo guest. Nessun accesso al banco.

Linux 6.12.119 su ARM926 UP, 256 MiB, PREEMPT_NONE e 100 Hz, RAID1 1.0 su due membri SCSI sintetici, volume da 130.944 settori. Una fase verifica 63,9375 MiB logici, in 1.023 blocchi da 64 KiB su entrambe le copie. Restano 0008, 0009 a 512 settori e profondità interna 32. Quattro slot per oggetto. Medesima immagine kernel nella selezione, moduli verificati per impronta e nota. Contatori di decisione, barriere, pool ed estremi del lettore anche col trattamento spento. Nessuna sonda per pagina nella selezione.

| Profilo | Scorta | Cessione dopo drenaggio |
|---|---|---|
| A | Nativa | Spenta |
| B | Nativa | R |
| C | +32 oggetti | Spenta |
| D | +32 oggetti | R |
| E e F | Nativa e +32 | Controllo appreso congelato |

Dopo contesa e drenaggio, R offre al massimo una cessione se i tre bit ordinari differiscono da 1, con maschera 0xfdfdfdfd sui 32 stati. Il controllo 0x55555555 usa solo l'assenza di progresso. Nessun riaddestramento né riuso della riserva di verifica a 512 MiB. Le condizioni di sicurezza e avanzamento rimangono fuori dalla scelta. Il successo del cambio di task non è obbligatorio. Il profilo A conserva il costo comune delle osservazioni. La sua prestazione non equivale a quella di un firmware privo della strumentazione.

Protocollo preventivo in `tools/r-ml-02/PLAN.md` a d2055ed e congelamento prima di U32 in `RANK.md` a 6592c76. Le [116 fasi](evidence/r-ml-02/v1/results.json) sono 68 iniziali, 32 con controllo di fase e 16 di replica. Quattro avvii per serie, C4, LDMIA, LDMIA inverso e C4 inverso. L'unità di replica è l'avvio. Ogni pread diretto controlla anche il contenuto. Massimi inclusi. P95 di rango 61 su 64 oppure 973 su 1.024. P99 solo con 1.024 letture. L'intermittente consegna otto gruppi di otto ogni 375 ms. Il continuo lungo legge 128 MiB ripassando sedici volte su 8 MiB a passi di 128 KiB. La fase traslata attende 125 ms.

I 17 test e i replay storici di R-ML-01 sono stati ripetuti senza modifiche agli estratti. La CPU globale occupata vale 10 ms per tick, normalizzata sul volume logico del check e comprensiva del servizio. Mancano tempi esclusivi per singolo produttore nelle serie leggere. La velocità durante le letture sottrae i settori ordinari dal totale dei membri e divide per due. I bordi sono sequenziali e includono l'incertezza delle richieste in volo. Controllare insieme velocità complessiva ed esposta, ciascuna entro ±3%. Il limite nominale da solo non abbina una prova. Le finestre libere usano un massimo impostato alto, 200.000 KiB/s. La velocità può superarlo. Il guest non prevede la banda del NAS.

## Cosa passa il confronto primario?

Risparmio CPU per il riuso almeno 5%. Per R, guadagno p95 almeno 5% oltre la dispersione fra repliche e almeno il 95% della velocità MD libera. Per ogni composizione tempi applicativo e totale e p95 entro +5%, massimo entro +10%. Servono entrambi gli ordini. La tabella conta le coppie che superano le condizioni necessarie nel continuo lungo iniziale e ripetuto. Una coppia fuori velocità non dimostra l'effetto a pari avanzamento.

| Effetto isolato | C4 abbinabili | C4 superate | LDMIA abbinabili | LDMIA superate |
|---|---:|---:|---:|---:|
| Riuso senza R, C/A | 3/4 | 2/4 | 1/4 | 1/4 |
| Riuso con R, D/B | 0/4 | 0/4 | 0/4 | 0/4 |
| R senza riuso, B/A | 0/4 | 0/4 | 0/4 | 0/4 |
| R con riuso, D/C | 0/4 | 0/4 | 0/4 | 0/4 |

- **Isolato libero.** Su LDMIA da A a C, 396,0 → 308,3 e 399,2 → 308,7 ms, 28 → 19 e 27 → 19 tick. Su C4, 360,8 → 288,2 e 361,8 → 290,6 ms, 29 → 16 e 24 → 15 tick. Dose uguale, pochi tick. L'accelerazione e il risparmio a saturazione non sono due conferme indipendenti.
- **Controlli C4 preesistenti.** Nelle [28 fasi ripetute](evidence/r-ml-02/v1/controls.json) con R il riuso libero porta il p95 da 2,837 a 3,619 e da 2,708 a 4,229 ms, mentre il totale scende da 390,95 a 365,65 e da 387,43 a 350,70 ms. Si ripete il segno del precedente 2,73 → 8,95 ms. Con limite basso p95 da 3,183 a 2,404 e da 3,683 a 2,554 ms, 37 → 28 e 33 → 26 tick. Manca il secondo bordo storico di velocità esposta.
- **Continuo lungo con limite nativo.** Su LDMIA da A a B la velocità globale cresce del 15,1 e 15,5%, durante il lettore scende del 12,6 e 14,5%. Il p95 migliora del 16,2 e 8,3%. Da B a D, velocità complessive 20,41 → 17,92 e 20,58 → 18,01 MiB/s. CPU da 21,27 a 19,55 e da 19,86 a 18,77 ms/MiB. Il p95 cambia di +6,6 e −3,8%. Con partenza ritardata le velocità complessive tornano entro soglia, quelle esposte restano fuori di circa il 4%. I massimi crescono del 375,9 e 94,4%.
- **Controllo appreso.** LDMIA E/B peggiora il p95 del 14,6 e 8,2%. F/D peggiora il massimo del 10,8 e 202% circa. Nessun motivo per sostituire R. Il limite nativo e la diversa velocità esposta impediscono un'attribuzione esclusiva alla regola.

Nelle [cronologie brevi](evidence/r-ml-02/v1/windows.json) la prima lettura LDMIA B da 14,7 ms include una deselezione prima dell'invio, primo completamento a 12,034 e rientro a 13,722 ms. Su D il massimo da 5,568 ms cade sulla seconda lettura senza drenaggio intersecato. Anche su C4 c'è una punta senza drenaggio. La fase della lettura conta più della sola frequenza delle cessioni.

## Cosa cambia se MD distribuisce lo stesso lavoro?

Il [controllo frazionario](evidence/r-ml-02/v1/paced.json) riprende SIM-08 nel solo guest. Mantiene l'obiettivo di 16 MiB/s. Con obiettivo di credito 8 tick e tetto 12 tutte le coppie D/B sono abbinabili. I valori sono andata e ritorno. Il risparmio CPU rappresenta la riduzione relativa dei tick globali per MiB.

| Helper | CPU risparmiata | P95 ms B → D | Massimo ms B → D |
|---|---|---|---|
| C4 | 9,2% e 8,9% | 1,883 → 1,771 e 1,953 → 1,688 | 7,033 → 5,866 e 7,254 → 7,780 |
| LDMIA | 8,9% e 13,7% | 1,800 → 1,745 e 1,897 → 1,702 | 4,275 → 6,831 e 7,166 → 16,278 |

Nella replica LDMIA i massimi passano da 16,328 a 4,190 e da 5,528 a 8,171 ms. La prima coppia manca l'abbinamento durante il lettore. La [localizzazione delle code](r-ml-02-pause.md) motiva il controllo del supporto host, senza eliminare valori sfavorevoli.

Nelle [96 fasi successive](evidence/r-ml-02/v1/latency.json), passare a 2/3 tick riduce il massimo di invii logici in 10 ms da 24–26 a 6 ma perde credito, circa 12,5 MiB/s. Il tetto 5 lascia spazio al riporto. Con **2/5** il massimo in 10 ms è 8 blocchi in entrambe le direzioni e l'attesa del produttore ricorre 144 volte contro 44. Ritornano velocità comparabili, rimane una punta da 16,338 ms. Questi contatori riguardano il produttore, non la profondità SATA.

| LDMIA D/B 2/5 su file | MD D MiB/s | Tick B → D | Banda lettore B → D MiB/s | P95 B → D ms | Massimo B → D ms |
|---|---:|---|---|---|---|
| Andata | 15,866 | 115 → 116 | 91,14 → 91,79 | 2,006 → 1,883 | 5,956 → 4,427 |
| Ritorno | 15,945 | 119 → 117 | 91,64 → 93,66 | 1,991 → 1,795 | 16,257 → 16,299 |
| Replica andata | 15,899 | 120 → 109 | 92,58 → 91,31 | 1,905 → 2,008 | 7,569 → 7,002 |
| Replica ritorno | 15,902 | 124 → 120 | 88,04 → 93,72 | 2,039 → 1,919 | 16,683 → 4,353 |

Le quattro coppie passano il controllo di velocità. Il p99 migliora in tutte. La replica andata supera di poco la tolleranza sul p95. Il singolo risparmio di 11 tick coincide con 12 tick utente in meno e uno di sistema in più. Il campionamento non consente di attribuirlo al pool. Su C4 la CPU varia di −7,1 e +13,0% e il p95 di −11,9 e −4,6%.

Una [lettura alternativa del servizio](evidence/r-ml-02/v1/sliding.json) confronta 8/12 con 2/5, stesso helper e profilo. Su 24 coppie ne restano 14 entro ±3% sui due ritmi. In tutte e 14 migliora il p95 per consegnare 8 e 16 richieste contigue, inclusi gli intervalli. In 12 peggiora il p95 della singola lettura. Le finestre mobili sono correlate. Servono a distinguere la continuità su 1–2 MiB dal tempo interattivo, senza sostituire la metrica primaria.

### Come si comporta il controllo su immagini in RAM?

[16 fasi senza cronologia interna](evidence/r-ml-02/v1/ram.json), stessi moduli 2/5, 1.024 letture verificate per fase, massimi da 2,361 a 5,913 ms. LDMIA B → D rispetta entrambi gli abbinamenti. Il p95 passa da 1,740 a 1,591 e da 1,913 a 1,686 ms. Il massimo da 3,340 a 2,361 e da 3,746 a 3,998 ms. Banda +3,66 e +3,44%. CPU da 16,266 a 15,797 e da 15,953 a 16,266 ms/MiB, ossia −2,88 e +1,96%. In questo confronto il servizio rispetta le tolleranze, il risparmio CPU manca in entrambi gli ordini. Su C4 il massimo in andata cresce da 3,391 a 5,912 ms. Il supporto volatile isola un costo di laboratorio, senza simulare la persistenza fisica dei dischi.

## Il lavoro amministrativo scompare davvero?

Sì, per le allocazioni di pagina a regime. [Undici avvii funzionali ammessi](evidence/r-ml-02/v1/safety.json) comprendono nove diagnostici e due conferme con i moduli esatti delle misure. La base nativa fa 65.472 chiamate alloc_page durante 63,9375 MiB, cioè 1.024 per MiB. Con +32 il contatore a regime scende a zero, anche con memoria sotto pressione. Si contano 31 primi prestiti e 992 riusi effettivi. Il picco di pagine vive passa da 15,75 a 16 MiB. La prenotazione iniziale raddoppia da 8 a 16 MiB, oltre agli oggetti amministrativi. Il costo è anche la permanenza della scorta inattiva. Il bilancio diagnostico integra il tempo effettivo, i pannelli leggeri riportano un limite di 8 MiB per durata della fase.

Il laboratorio ha trattenuto 80 MiB di pagine alternate dopo averne toccati 160. Ha esaurito una scorta ridotta a +8, forzato un fallimento in emergenza e uno durante la crescita. In quest'ultimo caso mempool_resize restituisce zero ma solo 36 elementi sono presenti con minimo 64. Alla fine sono 63, tutti restituiti e distrutti. Si preleva anticipatamente solo sopra 32. Questa separazione fra verifica e prelievo presuppone il consumatore unico del guest. Prima di un porting escludere corse, condivisione involontaria fra volumi e pressione prolungata. I contatori sperimentali globali non sono adatti a più array.

- REF, C4 e LDMIA concordano su 512 settori per quattro blocchi divergenti e 8 per l'ultimo byte della regione finale di 4 KiB, in check e repair. Le due iniezioni di errore di lettura restituiscono 768 e 128 settori, poi check pulito.
- Annullamento, ripartenza, lettura degradata, recovery, verifica separata, riassemblaggio, payload ed e2fsck completati. Nessun errore di restituzione osservato. Controllo a maschera nulla e avanzamento anche senza cambio utile. Non si è forzato lo scheduler a riselezionare MD a ogni chiamata. Tre [console incomplete](evidence/r-ml-02/v1/safety-exclusions.json) restano escluse.
- L'helper e il riuso riguardano raid1.ko. Il generatore isola il codice per le pagine di RAID1 rispetto a RAID10. Nessun nuovo collaudo di altre personalità. R e il regolatore richiedono anche il componente comune MD, integrato nella zImage del guest e modulare sulla 96. I prototipi diagnostici non vanno installati. Il [precedente a 256 KiB e il folio](r-ml-01.md) restano fuori selezione. Il primo altera i settori di mismatch per una differenza singola. Il secondo cambia i vincoli di contiguità senza dimostrare un beneficio aggiuntivo a parità di protocollo.

## I servizi confermano la scelta?

Nei [128 carichi misti](evidence/r-ml-02/v1/mixed.json) si confrontano secondo lettore, lavoro CPU, scrittura diretta o buffered, fsync ogni otto o a fine lavoro e drenaggio finale. Array nominale di 192 MiB, check nell'ultima regione. Il gruppo verificato di manutenzione è 782. Le posizioni a 40 e 52 MiB ricadono nell'indice 0, quelle a 140 e 152 MiB nel 782. Con scrittore si osservano attese di barriera in 63/64 fasi sullo stesso gruppo e 0/32 sull'altro.

LDMIA D/B con scrittore diretto e fsync ogni otto è il controesempio decisivo. Sul gruppo esterno i tick scendono da 36 a 29 e da 38 a 27, i massimi del lettore salgono da 6,530 a 9,298 e da 8,942 a 11,248 ms. Sul gruppo condiviso scendono da 8,446 a 5,594 e da 10,547 a 8,536 ms. Cambiano anche le posizioni del lettore. Vietare la cessione in base alla sola collisione delle barriere non risolve il primo caso. La serie è libera, senza abbinamento di velocità durante i job.

Nei quattro avvii di servizio A/D in loopback sono integri 12/12 trasferimenti da 8 MiB con progresso del check. SMB 3.1.1 cifrato da tmpfs e NFSv3 da cache senza letture su md0. Su SMB da ext4 rimontato 16.386 settori e una cessione per ciascuna fase D. Nessuna sulle altre sorgenti. Non si possono dedurre tempi o vantaggi SMB su rete reale. Conservati il ripiego CP850 su ASCII e l'avviso al secondo arresto NFS dopo rpc.nfsd 0. Manca una misura intermedia dei thread. Riassemblaggio, verifica integrale ed e2fsck completati.

## Qual è il margine fisico?

Il [bilancio per settori](evidence/r-ml-02/v1/bus.json) riprende il primo ordine isolato disponibile. REF 35,976, C4 70,236 e LDMIA 78,037 MiB/s. CPU globale rispettivamente 27,790, 14,209 e 12,768 ms/MiB. Il vantaggio LDMIA rispetto a C4 vale 5,186 punti sul costo REF, prima dell'incertezza. Il risparmio sul solo confronto RAM spiega aritmeticamente 0,499 di 1,441 ms/MiB. Restano 0,942 senza attribuzione. Dimensioni medie simili di C4 e LDMIA non rendono equivalenti profondità, regioni, interrupt e osservatori. Anche REF in allestimento ha raggiunto 216,59 KiB.

Lo [storico RC25](https://github.com/LoreXaI/Revival-OS/blob/56bb486a7326969ef323299769ba5337a6293c44/docs/evidence/storage-native/sata-block.md#L11-L14) documenta Gen1 x1 e la [mappa SATA](https://github.com/LoreXaI/Revival-OS/blob/56bb486a7326969ef323299769ba5337a6293c44/docs/evidence/v1.91-rc1/sata-mv/hardware.md) il controller comune. Sulla 96 occorre riconferma. Con quel link i 156,063 MiB/s fisici LDMIA utilizzerebbero il 65,46% di 250 MB/s per direzione dopo codifica. Con payload effettivo 128 B e 20–28 B di overhead la stima sale al 75,7–79,8%, prima di altre perdite. Massimo di intervallo 169,730 MiB/s. La [stima dei pacchetti](https://cdrdv2-public.intel.com/655013/an-456-1_4.pdf#page=2) e i [limiti di throughput PCIe](https://cdrdv2-public.intel.com/666287/an855-683504-666287.pdf#page=3) non forniscono la distribuzione osservata. MPS è un massimo, MRRS riguarda le richieste di lettura. Nessuna equivalenza fra payload TLP, letture SATA e quattro elementi della cache del [driver EDMA](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/sata_mv.c#L1604-L1625).

Con quel payload il tetto logico ottimistico vale 103,10 MiB/s a 20 B e 97,81 a 28 B. Per 90 e 100 MiB/s servirebbero, anche senza altri colli, almeno circa il 13% e il 21,7% di riduzione CPU sul costo LDMIA. A 100 MiB/s, 20 B e nessun'altra perdita servirebbe payload medio di almeno 104,1 B. I 312,14 MiB/s DDR ipotizzano letture CPU tutte a freddo oltre al DMA, il 20,46% del picco teorico a 800 MT/s. La frequenza reale, l'arbitraggio e i trasferimenti aggiuntivi restano ignoti. Il precedente RAM1 a 2 MiB raggiunge circa 438 MiB/s sulle due sorgenti e non misura la DDR isolata. Nessuna prova di saturazione né estrapolazione del guadagno TCG.

## Cosa passa ad A?

1. **Prima la controprova degli helper originali.** Conservare REF, C4 portabile e LDMIA. Stesso tratto e settori, ordine inverso e ritorno REF, regime libero di almeno 40 s, controllo a velocità effettiva entro 5% e SMB simultaneo. Almeno 5% CPU risparmiata nei due ordini, LDMIA preferibile solo oltre due punti aggiuntivi sul costo REF superiori anche a dispersione e incertezza. Tempi e p95 entro +5%, massimi entro +10%. In dubbio mantenere il riferimento. Verificare anche sul tratto comune comandi, settori, fusioni, IRQ e profondità. All'inventario già previsto lasciare a B i riscontri disponibili su collegamenti negoziati e massimi, MPS, MRRS, SATA, mappa membri, clock DDR e L2.
2. **R e riuso esclusi dalla proposta generale.** D resta in competizione come variante di servizio regolato. Prima di un eventuale turno distinto confrontare D con B e C sullo stesso helper, con ritmi globali ed esposti entro 3%, risparmio CPU almeno 5% per D/B, controllo dei massimi, picchi in prossimità delle sincronizzazioni e scrittore esterno. D/C deve isolare R. Con 2/5 il picco di oggetti attivi osservato è otto. Una scorta più piccola potrebbe bastare in questo profilo, previa nuova verifica del ripiego. Nessuna riduzione della riserva di progresso.
3. **Kit RAM2 separato.** Dopo il congelamento, due build concordi, 73.764 verifiche, 56.962 ripieghi e prova a secco di 128 righe. Le posizioni di istruzione eseguite su una pagina uguale sono 5.139 per C4, 2.323 per LDMIA, 1.939 per U32 e 2.192 per U32 con PLD. Controllati ABI, disallineamenti, regioni protette, divergenze e coda senza hint oltre pagina. Conteggi A32, non cicli reali. Dalla [copia Feroceon](https://github.com/gregkh/linux/blob/v6.12.119/arch/arm/mm/copypage-feroceon.c) si riprende un anticipo di una linea da 32 B per sorgente. Nessun motivo per ampliare ora a U64.
4. **Solo per eventuale qualifica RAM autorizzata.** Binario statico da 598.040 B, argomento ram-v2. Quattro passaggi bilanciati, otto geometrie, 4 MiB logici per riga. Primarie 16 pagine per sorgente, distanze virtuali di 16, 17, 256 e 257 pagine. Richiedere almeno 5% di risparmio CPU in entrambe le coppie per ogni geometria rispetto a LDMIA, per PLD anche rispetto a U32. Escludere sessioni incomplete, errori, fault maggiori o CPU sopra il tempo trascorso di oltre 5% e 100 µs insieme. Un nuovo helper richiede riconferma del check. A verifica impronte, reversibilità e integrazione. B conserva l'esclusiva del NAS. Nessun avvio o cambio firmware autorizzato da questa pagina.

## Riproduzione e provenienza

Ramo experimental/r-ml-02, codice e procedure al commit `2ec030db304137cf351bbe714b5656e8105a8879` nel checkout locale. Per la verifica senza banco, dalla radice con Python 3.11 o successivo e pexpect, eseguire `bash tools/r-ml-02/verify.sh`. Con lo storico locale dei rami eseguire anche `python3 -B tools/r-ml-02/manifest.py wiki/docs/testing/evidence/r-ml-02/v1 --check`. Le istruzioni per nuove acquisizioni, i precedenti upstream e gli strumenti sono in tools/r-ml-02/README.md. Il replay pubblico usa estratti anonimizzati. Per ripetere l'estrazione occorrono le console e i log originali privati. Alcuni gruppi hanno condiviso il PC su core separati e il primo avvio C4 ha avuto una breve sovrapposizione con la fine del controllo storico. Il clock emulato, la traduzione e lo scheduling dell'host limitano ogni inferenza temporale. Rientro tramite arresto dei guest e rilascio delle sole immagini temporanee sintetiche.

- **Provenienza** · [manifest.json](evidence/r-ml-02/v1/manifest.json) · [SHA256SUMS.txt](evidence/r-ml-02/v1/SHA256SUMS.txt)
- **Ripetizione e confronto** · [replay.json](evidence/r-ml-02/v1/replay.json) · [controls.json](evidence/r-ml-02/v1/controls.json) · [samples.json](evidence/r-ml-02/v1/samples.json) · [results.json](evidence/r-ml-02/v1/results.json) · [ranking.json](evidence/r-ml-02/v1/ranking.json) · [gate.json](evidence/r-ml-02/v1/gate.json) · [paced.json](evidence/r-ml-02/v1/paced.json) · [trace.json](evidence/r-ml-02/v1/trace.json) · [windows.json](evidence/r-ml-02/v1/windows.json)
- **Latenze** · [tails.json](evidence/r-ml-02/v1/tails.json) · [read-recovery.json](evidence/r-ml-02/v1/read-recovery.json) · [pause-samples.json.gz](evidence/r-ml-02/v1/pause-samples.json.gz) · [latency.json](evidence/r-ml-02/v1/latency.json) · [sliding.json](evidence/r-ml-02/v1/sliding.json)
- **Code e supporto host** · [queue-samples.json.gz](evidence/r-ml-02/v1/queue-samples.json.gz) · [queues.json](evidence/r-ml-02/v1/queues.json) · [queue-exclusion.json](evidence/r-ml-02/v1/queue-exclusion.json) · [ram-samples.json](evidence/r-ml-02/v1/ram-samples.json) · [ram.json](evidence/r-ml-02/v1/ram.json)
- **Pool e servizi** · [safety-samples.json](evidence/r-ml-02/v1/safety-samples.json) · [safety.json](evidence/r-ml-02/v1/safety.json) · [safety-exclusions.json](evidence/r-ml-02/v1/safety-exclusions.json) · [mixed_samples.json](evidence/r-ml-02/v1/mixed_samples.json) · [mixed.json](evidence/r-ml-02/v1/mixed.json)
- **Kirkwood e RAM2** · [bus.json](evidence/r-ml-02/v1/bus.json) · [arm-build.json](evidence/r-ml-02/v1/arm-build.json) · [arm-asm.txt](evidence/r-ml-02/v1/arm-asm.txt) · [arm-verify.json](evidence/r-ml-02/v1/arm-verify.json)
