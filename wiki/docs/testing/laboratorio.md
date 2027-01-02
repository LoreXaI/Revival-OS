# Laboratorio e ricerca

**TS-419P+ · 2 gennaio 2027.** Il registro segue le ricerche verso la 1.91. Per il sistema distribuito consultare la [qualifica della 1.90](v1.90.md). Il [metodo di laboratorio](metodo-laboratorio.md) spiega quali conclusioni si possono trarre da ciascun ambiente.

**Quale intervento provare per primo?** Il [registro delle opportunità](opportunita.md) collega le due sessioni PHY-01, le simulazioni e le dipendenze fra servizi alle modifiche minime, ai criteri di esclusione e alle prove mancanti.

Le prove sul NAS, i controlli funzionali in QEMU e le stime del simulatore hanno scopi diversi. Le righe collegano il dossier alla revisione esaminata. Le campagne in corso riportano solo risultati già documentati.

**Sigle del registro.** RX e TX indicano ricezione e trasmissione. NAPI è il meccanismo Linux che elabora gli eventi di rete con un budget per ciclo. MD gestisce il RAID software di Linux. C2 è il profilo Ethernet con crediti separati per ricezione, recupero TX e rifornimento dei buffer RX. H3 aggiunge le guardie usate nella r5. S0 è il percorso Samba precedente. S1 usa il percorso incrementale di cifratura delle risposte idonee. QK-01 collega le catture del guest ARM926 al simulatore Kirkwood. K5 e K6 identificano le campagne e i relativi contratti di scambio dati.

## 1.91 RC2 · Quali interventi entrano? {#rc2}

Sul Feroceon la p1 `464d73db` ha completato il turno esteso **2/2** dopo migrazione a metà turno, con GPT e p2 conservate. Include SMART-CORE con DRIVEDB-ADAPTIVE, SMART-ADMIN con rinnovo e OPT-04 Policy termica. Il [tag RC2](https://github.com/LoreXaI/Revival-OS/tree/v1.91-rc2) identifica la candidata. La p1 privata `67d1d758` cambia solo l’etichetta RC1 della combinata e ha superato G13 su ARM926. Nessuna installazione di questa nuova etichetta. Ritorno previsto alla combinata RC1 con una coppia dedicata. Resta aperto lo storico vuoto nella pubblicazione finale, con copertura confermata su p2.

[Misure fisiche](evidence/laboratorio/rc2-v1/feroceon.json) · [Metodo e limiti](https://github.com/LoreXaI/Revival-OS/blob/v1.91-rc2/wiki/docs/testing/smart-final-01.md) · [Archivio](evidence/laboratorio/rc2-v1/rami.json) · [Manifesto](evidence/laboratorio/rc2-v1/manifest.json) · [Impronte](evidence/laboratorio/rc2-v1/SHA256SUMS.txt). Usare `sha256sum -c SHA256SUMS.txt` nella cartella. I tick a 100 Hz misurano il lavoro locale di Health. Mancano l’attribuzione puntuale del processo OPT e la conferma PIC finale di BUILTIN.

**RAID1-READ-03 conclusa.** [Confronto sul Feroceon](https://github.com/LoreXaI/Revival-OS/blob/3fa8a98bbdd8ae2d7852976672845b712a0b2b8a/wiki/docs/testing/raid1-read-03.md). Mantenuto MD128. La qualifica [G512](https://github.com/LoreXaI/Revival-OS/blob/3fa8a98bbdd8ae2d7852976672845b712a0b2b8a/wiki/docs/testing/grow512-191.md) ha poi dimostrato una riduzione del 70,3% delle richieste locali rispetto al riferimento READ-03. TX guard resta differita in attesa di una prova dell’ordine MMIO. Restano aperte le due prese eSATA.

**Rami attivi** · main, candidate/1.91, maintenance/1.90, experimental/kirkwood-sim e experimental/raid1-read-03. Le altre otto linee pubbliche sono conservate con tag `archive/191-rc2/experimental/<nome>`. Per riprendere una linea usare un nuovo ramo dal tag corrispondente. I riferimenti sotto questa tabella descrivono le campagne alle rispettive date.

| Linea | Fonte Git | Decisione |
| --- | --- | --- |
| diag-v3-rx | [`7f7d030d`](https://github.com/LoreXaI/Revival-OS/tree/7f7d030df64d4496cf3346c54281fff864cafea5/wiki/docs/testing) | Rinviate ALIGN, PAGE e CB128. Prima di RX servono prova DMA e recupero coerente di p1 e RootFS1. |
| phy01-diag | [`01728f3f`](https://github.com/LoreXaI/Revival-OS/tree/01728f3fee48c6d4e506a11a4c54e12a95b4410a/wiki/docs/testing) | Conservate le misure di contesa e le sonde S5/S7 fuori dal firmware ordinario. |
| sched-01 | [`d3b533ef`](https://github.com/LoreXaI/Revival-OS/tree/d3b533ef502f64671da3cd5d55ccc6287745ec86/wiki/docs/testing) | SCHED-00 resta il riferimento. Riaprire il tetto dinamico solo con prova di continuità simultanea. |
| raid1-bbl-01 | [`6c6458af`](https://github.com/LoreXaI/Revival-OS/tree/6c6458aff1f6f43839f5ce0285a31bc949374076/wiki/docs/testing) | Classificazione e protezioni incluse con le revisioni della candidata e gli allarmi LCD. |
| raid1-bbl-02 | [`818fee73`](https://github.com/LoreXaI/Revival-OS/tree/818fee736b27b6f822be6cc7f5a94b4e970e3d58/wiki/docs/testing) | Inclusa la revisione fisica. Due riserve da 4 KiB, verifica indipendente anche se mdadm restituisce successo. |
| opt-04 | [`57502cc2`](https://github.com/LoreXaI/Revival-OS/tree/57502cc2a34a9f1dad0ee3502554d20d5699aa83/wiki/docs/testing) | Integrata Policy termica. Il worker SAT16 separato resta da valutare. |
| smart-01 | [`f49370ff`](https://github.com/LoreXaI/Revival-OS/tree/f49370ff1db56f94e2a255de70dd01f41d271619/wiki/docs/testing) | Conservati i confronti ATA e il caso del raffreddamento massimo con attributi scaduti. |
| smart-final-01 | [`d2abdafc`](https://github.com/LoreXaI/Revival-OS/tree/d2abdafc9f0daf34566bde141fb039defd1ebacf/wiki/docs/testing) | Integrati CORE e ADMIN con rinnovo, recupero protetto e prove di migrazione. |

## GROW-PHY-01 · Quale profilo usa la candidata? {#grow-phy-01}

**E256-M16 è installata e consolidata nella candidata 1.91.** [Dossier e matrice P1–P10](https://github.com/LoreXaI/Revival-OS/blob/3fa8a98bbdd8ae2d7852976672845b712a0b2b8a/wiki/docs/testing/grow-phy-01.md) e [ricetta 525409f2](https://github.com/LoreXaI/Revival-OS/commit/525409f2193589d8c03b05f03f9f53f520c4fd98). La stabile 1.90 resta invariata. Finestra di 512 KiB, coda asincrona di 256 KiB e credito di 16 MiB. Il ritorno G512 usa la stessa p1 RC2 e richiede il ripristino presidiato della NOR.

Sul TS-419P+ con RAID1 MD128, NFSv3 TCP N256 e due worker, il client ordinario con letture da 128 KiB è passato da 58,39 a 77,65 MiB/s (+33% su 264 MiB, due aperture per profilo). Con chiamate da 256 KiB il guadagno medio è 16,8% con maggiore dispersione. Il divario fra le medie dei tre profili P2, P4 e P5 scende da 36,87 a 14,11 MiB/s. Le letture fisiche locali passano da 628 a 627. Il concorrente da 1 MiB completa in meno di 18 ms nei due sfasamenti P7 e P8.

Compromessi accettati. In P3 il p99 medio di consegna di un MiB sale da 26,21 a 61,00 ms, con una sola apertura G512 pulita e tre E256. In P10 CPU globale per MiB +31,7% includendo il precarico. A parità di pagine residenti lo spostamento di 128 KiB coincide con 595 → 961 letture. La pausa di circa 400 ms resta al MiB 249. L'origine meccanica e il momento del cambio di membro restano ipotesi. Digest validi per le copie SMB isolate, CIFS cifrata e HTTPS. ReadyMedia 206 e File Manager autenticato restano senza prova completa.

### Ricalcolo locale

Scaricare gli allegati nella stessa cartella, eseguire `sha256sum -c SHA256SUMS.txt`, poi `python3 -B matrix.py` e `python3 -B latency.py`. I tempi cumulativi sono in ns. Il confronto ordinario esclude le letture NFS con archiviazione PC concorrente. Per la trasformazione iniziale servono i grezzi privati GROW-PHY-01. Le istruzioni e le impronte delle due immagini sono nel dossier.

[E256-P10.json](evidence/grow-phy-01/v1/E256-P10.json) · [E256.json](evidence/grow-phy-01/v1/E256.json) · [G512-clean.json](evidence/grow-phy-01/v1/G512-clean.json) · [G512-rsync.json](evidence/grow-phy-01/v1/G512-rsync.json) · [SHA256SUMS.txt](evidence/grow-phy-01/v1/SHA256SUMS.txt) · [compare.py](evidence/grow-phy-01/v1/compare.py) · [latency.py](evidence/grow-phy-01/v1/latency.py) · [matrix.py](evidence/grow-phy-01/v1/matrix.py) · [reduce.py](evidence/grow-phy-01/v1/reduce.py) · [series.py](evidence/grow-phy-01/v1/series.py) · [services.json](evidence/grow-phy-01/v1/services.json)

## Candidata 1.91 · H3 installata sul TS-419P+ {#h3-191}

**30 dicembre 2026.** La [candidata](https://github.com/LoreXaI/Revival-OS/blob/candidate/1.91/wiki/docs/testing/h3-191.md) con p1 `2dbe2c52` ha completato l’avvio ordinario. La stabile resta 1.90. La sigla `1.91-rc1` da sola non distingue questa installazione dalle anteprime. Il [changelog](https://github.com/LoreXaI/Revival-OS/blob/candidate/1.91/wiki/docs/changelog.md) riepiloga le modifiche.

La composizione conserva RAID1 LDMIA-U, CTR/CESA, MC-14 e NFS N256. Include il supervisore C, il monitor LCD a eventi e RAID1-BBL-01 con gli avvisi sulle copie. RAID1-READ mantiene l’anticipo MD a 128 KiB. DIAG-V3 e RAID1-BBL-02 restano separati. La qualifica ordinaria prosegue con l’operatore.

- **LCD-EVENT.** Sul Feroceon l’operatore ha visto sul display la perdita della rete, il ritorno del collegamento e il nuovo indirizzo IP senza ritardi percepibili né interventi sul servizio. La prova è qualitativa. La rimozione del polling a 300 ms è documentata in [OPT-03](https://github.com/LoreXaI/Revival-OS/blob/candidate/1.91/wiki/docs/testing/opt-03.md).
- **eSATA.** SATA-01B abilita due porte Kirkwood. DTB `5864b79f` presente nelle due riletture della NOR. Restano da [provare le prese con disco dedicato](https://github.com/LoreXaI/Revival-OS/blob/candidate/1.91/wiki/docs/testing/sata-01-r.md#scheda).

L’[estratto](evidence/laboratorio/h3-191-v1/status.json) identifica la [ricevuta di installazione](https://github.com/LoreXaI/Revival-OS/blob/candidate/1.91/wiki/docs/testing/evidence/h3-191/installation-v1/status.json) e il resoconto della verifica LCD con le rispettive impronte. Verificare l’estratto con `sha256sum -c SHA256SUMS.txt` nella cartella delle [impronte](evidence/laboratorio/h3-191-v1/SHA256SUMS.txt).

## Candidata 1.91 · CTR, MC-14 e SATA {#opt-01}

La [1.91 Standalone di OPT-01](https://github.com/LoreXaI/Revival-OS/blob/4734d020ddaf403c74d56a5a42178eb82eaf291a/wiki/docs/testing/opt-01.md) conserva RAID1 LDMIA-U. Il [riscontro del riavvio](https://github.com/LoreXaI/Revival-OS/blob/4734d020ddaf403c74d56a5a42178eb82eaf291a/wiki/docs/testing/evidence/opt-01/v1/install.json) identifica la p1 `f831bdda` con CTR in C e MC-14, precaricamento disabilitato. La coppia NOR della 96 conserva il DTB SATA-01B. Il [changelog](https://github.com/LoreXaI/Revival-OS/blob/8c18797d74b81813ff5fdf2dbec0e931226179e3/wiki/docs/changelog.md) distingue la candidata dalla stabile.

La [revisione SATA-01-R e la scheda per Lore](https://github.com/LoreXaI/Revival-OS/blob/8c18797d74b81813ff5fdf2dbec0e931226179e3/wiki/docs/testing/sata-01-r.md) confermano il DTB 01B ricostruito byte per byte, i due PHY Kirkwood e il RAID1 sul 7042. Le porte Ethernet hanno negoziato insieme 1 Gbit/s full duplex. Su GE1 si sono osservati sei frame in ingresso senza configurare IP. Nessuna scrittura NOR. Restano distinte la prova delle prese eSATA e la mappatura delle spie SATA-02.

Su sei GET SMB cifrati da RAM, 49 MiB a profondità uno, CTR guadagna il 7,31% e il 12,98% di banda nei due ordini rispetto al riferimento. Il worker risparmia 10 e 18 tick. Il limite READ resta 8 MiB. La prova usa librerie isolate sulla precedente p1 `2e6dee83`. La presenza dei file dopo il riavvio è verificata separatamente. La scrittura su RAID sintetico in ARM926 lascia aperta la prova fisica su disco con una radice isolata.

Il [consolidamento 02](consolidamento-02.md) conserva le alternative scartate, la verifica delle implementazioni assorbite, la diagnostica e il replay R-ML-03.

## Candidata 1.91 · NFS, lettura anticipata e interrupt {#opt-02-phy}

**OPT-02-PHY.** Sul Feroceon, sei letture locali a freddo da 128 MiB confermano che l’anticipo di MD raggiunge il controller. Nei due confronti in ordine inverso da 128 a 256 KiB si passa da 1.024 a 512 letture e da 1.024 a 512 interrupt del 7042, a parità di settori. Legge un solo membro. Nessun cambiamento sul controller, sulle code dei singoli dischi o su Ethernet.

**Conservare 128 KiB sul volume.** Il [dossier e i replay della candidata](https://github.com/LoreXaI/Revival-OS/blob/9b26a3348e6188a10e50f35fa5820e375d6f7bf5/wiki/docs/testing/opt-02-phy.md) distinguono i contatori sul NAS dalle 60 controprove ARM926. Con due flussi brevi nel guest l’eccedenza cresce da 320 a 832 KiB. Nel [confronto HTTP e ReadyMedia](https://github.com/LoreXaI/Revival-OS/blob/7f28d58faefa5c9be93c1d14d5ce8d599387732b/wiki/docs/testing/opt02phy.md) l’aggregazione migliora sul sequenziale, mentre la latenza del secondo lettore HTTP peggiora nei due ordini. La pipe resta invariata.

**NFSv3 a 256 KiB nella candidata.** Con due worker e lo stesso export temporaneo in RAM il Feroceon legge 32 MiB a 110,99 / 108,85 MiB/s contro 103,68 / 96,97 a 64 KiB. La scrittura di 1 MiB e 37 byte fino alla sincronizzazione scende da 18,73 / 16,32 a 15,11 / 15,03 ms. I sei contenuti scritti sono stati verificati sul server. A 512 KiB si ottengono 110,80 / 110,77 MiB/s ma la prima consegna da 1 MiB richiede altri 3–4 ms rispetto a 256 KiB. Il [replay del simulatore](https://github.com/LoreXaI/Revival-OS/blob/eed8418f8551475bac0e0605b2dcd30e4e42629d/wiki/docs/testing/opt02phy.md) conferma 16, 4 e 2 READ per MiB con domanda ampia. Restano aperti il costo CPU del solo servizio, il confronto NFS sul volume e la durabilità. La prova in RAM si è chiusa con il ritorno esplicito a 64 KiB. Il launcher aggiornato imposta e verifica 256 KiB prima dell’ascolto.

**HW-TX-01.** Il kernel in servizio espone una sola coda TX per porta. Il [risultato software del probe](https://github.com/LoreXaI/Revival-OS/blob/ba616bf2e97c6f21c811730357ea5429ffc26e71/wiki/docs/testing/hw-tx-01.md) resta da leggere in una sessione diagnostica separata. In ASYM-01 tenere distinte l’identificazione del layout e la codifica della coda sul 6282. Nessuna modifica di registri per questa prova.

**Prossimi riscontri su Ethernet.** Il [riesame dei crediti NAPI](https://github.com/LoreXaI/Revival-OS/blob/4f7c41580b0ba04bde7b0b43e029b3096fe07ad6/wiki/docs/testing/asym01-crediti.md) conserva TX64 e il quanto da 16. La prima analisi considerava 128, 144 e 160 descrittori RX. La [controprova RX84](https://github.com/LoreXaI/Revival-OS/blob/7cf2268a02cbd27cb829e5e99c4ca2e4e2d7a9d7/wiki/docs/testing/asym01-rx.md) propone 128, 160 e 256 per il prossimo confronto statico senza sonda. Se resta un dubbio sull’ordine di restituzione dei descrittori, acquisire separatamente scarti ed errori del MAC, dimensione effettiva del ring, indici stabili, OWN, FIRST/LAST, avanzamento della ricezione e del reintegro, ritorni a inizio anello e buchi. Confrontare sonda spenta, accesa e nuovamente spenta, con recupero indipendente.

## Candidata 1.91 · check e servizi {#sched-00}

**Decisione SCHED-00.** Conservare il regolatore nativo, la soglia 4 della 0009 e i limiti MD di sistema. Resta aperta la continuità del servizio durante il check. Il [dossier con estratto e replay](https://github.com/LoreXaI/Revival-OS/blob/b91e2f88ebcf1495e5d9201666c8a39709bf2191/wiki/docs/testing/sched-00.md) distingue annullamento, validità delle misure e ripristino.

La manutenzione controlla il carico per ammettere i lavori. Durante il check, un servizio tardivo non riapre la finestra di ammissione. Il rilevatore del kernel osserva la domanda di I/O ordinario. La lettura cifrata da RAM può occupare CPU senza attivarlo. Nei [quattro avvii ARM926](https://github.com/LoreXaI/Revival-OS/blob/8e61ed1618b9891e8da4d6809d1475f5d3bf1a5e/wiki/docs/testing/sched00.md), a ritmo medio simile, il p95 del lettore dipende dalla fase della raffica. Il riporto frazionario riduce i picchi solo quando interviene il limite. Con il tetto distribuito di 200.000 KiB/s il modello non lo raggiunge.

Sul NAS due check con osservatori attivi avanzano a 53,42 e 57,50 MiB/s fra gli estremi dei rispettivi marcatori. Un altro tentativo si ferma prima dell'avvio per il lock del pianificatore. **Nessun GET valido sotto check.** La correzione di una variabile omonima nel custode consente due rinnovi della protezione a identità invariata. Nell'ultima prova il supervisore riceve due letture IRQ con il medesimo centesimo NAS. Rifiuta correttamente il tasso indefinito. Il RAID torna inattivo, con entrambi i membri sincronizzati. Prima di scegliere un regolatore serve il [riscontro di lavoro simultaneo](opportunita.md#regolatore).

### Quali attività seguono?

1. Il prototipo che distanzia la seconda richiesta IRQ di almeno 50 ms dalla prima risposta ha superato le prove offline. Prima di attribuirgli un beneficio verificare sul NAS la disponibilità dei campioni e ottenere un GET concorrente valido. La progettazione di un coordinatore SCHED-01 dipende dalla necessità dimostrata.
2. Trattare HTTP e NFS in OPT-02. Tenere separati ASYM-01, la rivalutazione RX di RC7 ed ETH-06 e la lettura anticipata selettiva.
3. Per le prese eSATA seguire la scheda SATA-01-R con i dischi dedicati di Lore. Le spie SATA-02 richiedono una mappa fisica distinta. Revival Cluster resta successivo alla standalone.

## Candidata 1.91 · RAID1 LDMIA-U {#raid1-191}

**La [candidata sperimentale fb45983](https://github.com/LoreXaI/Revival-OS/blob/a8ee03e11eb2261b8072eaa66cfa91dcbaca3073/wiki/docs/testing/raid1-191.md) è stata avviata sul TS-419P+ il 29 dicembre.** La [lista delle modifiche rispetto alla 1.90](https://github.com/LoreXaI/Revival-OS/blob/a8ee03e11eb2261b8072eaa66cfa91dcbaca3073/wiki/docs/changelog.md) distingue sistema, applicazioni, Manager e strumenti di sviluppo. L'etichetta `1.91-rc1` accomuna immagini diverse. La [distinta](https://github.com/LoreXaI/Revival-OS/blob/a8ee03e11eb2261b8072eaa66cfa91dcbaca3073/wiki/docs/testing/evidence/raid1-191/v1/candidate-release.json) identifica la root USB `2e6dee83` e le note caricate di `raid1` e `md-mod`. La distribuzione stabile resta 1.90.

| Prova | Risultato e limite |
| --- | --- |
| [RAID1-OPT-01](https://github.com/LoreXaI/Revival-OS/blob/b79d1630ad4456c58223d8be8f7c869d3c143759/wiki/docs/testing/raid1-opt-01.md) | Primo check libero su Feroceon a 35,98 MiB/s con il riferimento, 70,24 con C4 e 78,04 con LDMIA. C4 resta un dato storico. |
| [R-ML-01](https://github.com/LoreXaI/Revival-OS/blob/877b5ef9f40f741ed0ed07fb0ba9ff4078f9bb2d/wiki/docs/testing/r-ml-01.md) e [R-ML-02](https://github.com/LoreXaI/Revival-OS/blob/bfaff82c86a7f30978f093dc150697c92462238e/wiki/docs/testing/r-ml-02.md) | Il guest separa riuso dei buffer, cessione del core e pause legate ai metadati sul disco virtuale. L'effetto sul Marvell resta da misurare con servizi concorrenti. |
| [RAID1-OPT-02](https://github.com/LoreXaI/Revival-OS/blob/11f62d77d875f4bd9d5f309120771cd2bef9480f/wiki/docs/testing/raid1-opt-02.md) | Confronto ARM e riuso a 64 KiB. La replica U-02 raggiunge 76,58 MiB/s e 12,85 ms CPU/MiB su 49,40 s contro 34,77 e 28,77 della replica REF. Una finestra ammessa per profilo. LDMIA-R-U raggiunge 79,47 MiB/s, ma manca un beneficio incrementale dimostrato per i servizi. R passa a SCHED-01. |
| [PCIe e simulatore](https://github.com/LoreXaI/Revival-OS/blob/e6eb48382773b84af0e2c61d062f452ffea8f821/wiki/docs/testing/mem04c-pcie.md) | Collegamento a 2,5 GT/s ×1. Il root port rev. 00 consente 128 B e il 7042 consente 256 B. Entrambi sono configurati a 128 B. Pista di aumento del payload chiusa. Nessun registro modificato. |
| [Installazione della candidata](https://github.com/LoreXaI/Revival-OS/blob/a8ee03e11eb2261b8072eaa66cfa91dcbaca3073/wiki/docs/testing/evidence/raid1-191/v1/install.json) | Dopo il ritorno verificato alla 96, B ha aggiornato p1 con il pacchetto firmato e verificato il nuovo avvio. NOR e GPT preservate, p2 montata, membri sincronizzati, RAID inattivo, protezioni e servizi regolari. Ritorno firmato alla 96 disponibile. |

La [qualifica integrata](opportunita.md#ordine) dovrà confrontare i servizi a pari avanzamento RAID, incluse le code di latenza e gli scrittori. Le acquisizioni escluse conservano valore diagnostico distinto per dati, tempi, telemetria e ripristino. Una correzione degli osservatori di laboratorio ammette una sola rilettura passiva a continuità dimostrata. Le protezioni del firmware restano invariate.

## Candidata 1.91 · composizione 96

**Il 27 dicembre il TS-419P+ ha avviato la [candidata sperimentale 96](https://github.com/LoreXaI/Revival-OS/blob/a10ad8e6b058a84cb33755b7400c7bc6ce863b56/wiki/docs/testing/p4.md).** La stabile rimane 1.90. La sigla 1.91-rc1 è comune a più prove. Per identificare questa versione verificare il kernel e la root USB. Il [changelog della candidata](https://github.com/LoreXaI/Revival-OS/blob/a10ad8e6b058a84cb33755b7400c7bc6ce863b56/wiki/docs/changelog.md) separa le modifiche dagli aspetti ancora in qualifica.

| Ambito | Esito e limite |
| --- | --- |
| Avvio e recupero | Coppia NOR verificata con due riletture. Installazione p1 dal soccorso in RAM sulla stessa USB, p2 e GPT conservate. RAID1 sano, protezione fresca, servizi presenti, GE0 a 1 Gb/s. Ripiego originale preparato, ritorno della p1 verificato in ARM926. |
| Ethernet | H3 riabilita le IRQ solo a completamento NAPI accettato. Riconnessione e spostamento dei listener Samba e NFS verificati nel guest. GE1 scollegata al controllo finale sul NAS. |
| Storage | DTB SATA-01B e modulo ext4 con rilevamento dell’arresto forzato. Recupero dei risvegli attraverso una risposta incerta entro 75 s verificato con SMART simulato. eSATA, baie e LED restano da verificare. |
| Prestazioni | Il [turno ETH-06 95](https://github.com/LoreXaI/Revival-OS/blob/83771aa2cf2caae6d3882467ec2d6bbd01a4a7a4/wiki/docs/testing/eth06-f6.md#quali-patch-superano-il-confronto-applicativo) si chiude con sei finestre ammesse, tre diagnostiche e tre mai avviate. R1 e riciclo TX restano sperimentali. SMB 1 MiB è separata dai cambiamenti già integrati. Resta aperta la coerenza SD1 per la copia lunga. |

[Esito essenziale della 96](evidence/laboratorio/p4-96/qualifica.json) · [Linee e tag di archivio](evidence/laboratorio/p4-96/linee.csv) · [Fonti e verifica](evidence/laboratorio/p4-96/manifest.json) · [Impronte](evidence/laboratorio/p4-96/SHA256SUMS.txt)

### Dove prosegue il lavoro?

- `main` conserva la documentazione ufficiale e la distribuzione stabile. `maintenance/1.90` segue le correzioni della 1.90.
- `candidate/1.91` è la sola linea integrata. [Manifesto dei rami e dei residui](https://github.com/LoreXaI/Revival-OS/blob/a10ad8e6b058a84cb33755b7400c7bc6ce863b56/wiki/docs/testing/evidence/p4/installazione-96-v1/rami.csv). Il riferimento storico a `feature/manager-workload` riguarda i sorgenti desktop già integrati. Per le versioni distribuite consultare la [guida Manager](../flows/manager.md).
- [experimental/kirkwood-sim](https://github.com/LoreXaI/Revival-OS/tree/e6eb48382773b84af0e2c61d062f452ffea8f821/tools/kirkwood-sim) conserva simulatore, dataset, strumenti, esiti negativi e [ponte ARM926 QK-01](https://github.com/LoreXaI/Revival-OS/tree/83771aa2cf2caae6d3882467ec2d6bbd01a4a7a4/tools/kirkwood-sim/qk01). L’origine del ponte, `174b2cf`, è già nella sua storia.
- [PHY-01 e simulazioni recenti](https://github.com/LoreXaI/Revival-OS/blob/48a762b/wiki/docs/testing/phy01.md) proseguono nel laboratorio Kirkwood. [PHY-01-DIAG](https://github.com/LoreXaI/Revival-OS/blob/01728f3/wiki/docs/testing/phy01-diag.md) conserva la strumentazione separata. Il [quaderno SCHED-01](https://github.com/LoreXaI/Revival-OS/blob/2c5585b/wiki/docs/testing/sched01.md) raccoglie ipotesi e dipendenze. Il [prototipo dashboard](https://github.com/LoreXaI/Revival-OS/tree/8b29e06) è confluito nella candidata. Per le sei archiviazioni successive alla 96 consultare il [nuovo inventario](consolidamento-02.md#archivi).

Per le 19 linee archiviate usare il prefisso `archive/191-96/` seguito dal nome precedente completo. I tag fissano la storia e consentono di ricreare una linea di lavoro. Nessuno di questi tag identifica un firmware installabile. I vecchi riferimenti delle campagne rimangono nelle edizioni storiche con le rispettive impronte.

## Candidata 1.91 r5

Sul TS-419P+ il kernel H3 conserva C2 con tre crediti da 64 e aggiunge i controlli funzionali su memoria, DMA e lunghezze RX. La root USB storica `52406872` sceglie S1 quando CESA è abilitato e verificato. La versione stabile è la 1.90 e l’ultima anteprima sorgente pubblicata è la [1.91-rc1 r4](https://github.com/LoreXaI/Revival-OS/releases/tag/v1.91-rc1-r4). La r5 è documentata sul ramo di sviluppo.

| Qualifica | Risultato e limite |
|---|---|
| Ricezione H3 | Integri 64, 128 e 2 MiB. Il traffico piccolo non ha confermato la distribuzione richiesta. |
| Dati SMB sulla root `d9cbf831` | Tre letture autenticate di 49 MiB con la stessa impronta in S0 → S1 → S0. Identità e condivisione di prova rimosse. |
| Avvio sulla root `52406872` | S1 → S0 → S1 nello stesso avvio, SMB 3.1.1 con firma obbligatoria e limite di 8 MiB. Nessun nuovo trasferimento. |
| Recupero ARM926 | Installazione e ritorno fra le due root con p2 sintetica e GPT invariate. Sul NAS questa prova si riferisce alla root `52406872`. |

Il confronto di velocità resta inconcludente. La verifica durante il check RAID rimane aperta. Per procedure e dati completi consultare il [dossier della candidata](https://github.com/LoreXaI/Revival-OS/blob/d6d3286878136ba77f5cbbb78daa9b6342ef4c23/wiki/docs/testing/samba-s1.md).

[Prove essenziali r5](evidence/laboratorio/r5/results.json) · [Fonti e condizioni](evidence/laboratorio/r5/manifest.json) · [Impronte](evidence/laboratorio/r5/SHA256SUMS.txt)

### Sincronizzazione storage e prove Samba su H3

La r5 integra la [correzione delle valutazioni storage](https://github.com/LoreXaI/Revival-OS/blob/5344b79185b401789551d58f9d736167f8036b97/wiki/docs/testing/sys-01-functional.md#verifica-sul-nas). Sul NAS l’aggiornamento alla root `f84e7320` ha cambiato nove file conservando H3 e S1. Dopo l’avvio il RAID1 era integro e a riposo. La valutazione corrispondeva alla generazione pubblicata, con coda vuota e senza overflow. È un riscontro puntuale. Installazione e ritorno fra le due immagini sono stati verificati in ARM926. Sul NAS si è eseguita solo l’installazione.

| Verifica | Cosa dimostra | Limite |
|---|---|---|
| [Guardiano e trasferimenti](https://github.com/LoreXaI/Revival-OS/blob/a0201f48df9823d5c5fe2f28d58397506edd62f3/wiki/docs/testing/eth06.md#guardiano-c-su-h3-e-finestra-sotto-carico) | In ARM926 cinque GET stock consecutivi, 245 MiB integri, con guardie e recupero via SSH. | Sul NAS il primo GET RAM-01 resta escluso per chiusura incompleta della custodia. |
| [Stock-03 su H3](https://github.com/LoreXaI/Revival-OS/blob/a0201f48df9823d5c5fe2f28d58397506edd62f3/wiki/docs/testing/eth06.md#s1-stock-su-h3-e-confronto-del-worker) | Un GET in RAM da 49 MiB, sette READ, impronta corretta. Il provider Marvell ha eseguito 423 operazioni CBC e 423 ECB senza ripiego. Nessun risveglio registrato e pulizia verificata. | Prova funzionale con tracce attive. Direct richiede lo stesso controllo separato. |
| [Sei coppie APP-v2](https://github.com/LoreXaI/Revival-OS/blob/a0201f48df9823d5c5fe2f28d58397506edd62f3/wiki/docs/testing/eth06.md#sei-coppie-app-v2-e-risoluzione-della-cpu-del-worker) | Dodici GET stock completi senza richieste aggiuntive alla dashboard. Tutti con ritrasmissioni, uno con timeout TCP. | La deriva globale di −690 ms supera il margine di 300 ms. La CPU del worker varia di +20 ms fra prima e ultima finestra. Il giudizio sistemico resta sospeso. |

Le [sei coppie su H3](https://github.com/LoreXaI/Revival-OS/blob/2f7650215f57a20d818c87533844cbf59f43650d/wiki/docs/testing/eth06.md#sei-coppie-stock-e-direct-su-h3) mostrano un risparmio del 6,83% di CPU del worker con direct. Per il [riuso per messaggio](https://github.com/LoreXaI/Revival-OS/blob/2f7650215f57a20d818c87533844cbf59f43650d/wiki/docs/testing/eth06.md#esito-supplementare-delle-sei-coppie) il risparmio rispetto a direct è del 2,02% nel supplemento 3+3. Resta escluso il tentativo fermato dalla guardia storage. I due confronti non dimostrano un beneficio complessivo sul NAS.

La [p1 sperimentale](https://github.com/LoreXaI/Revival-OS/blob/ab2001cca92182ee5bfafc0fa1681532178173c1/wiki/docs/testing/sys-01-finalists.md) combina direct, riuso, telemetria C e letture termiche ottimizzate. In [F3 con Samba stock](https://github.com/LoreXaI/Revival-OS/blob/2f7650215f57a20d818c87533844cbf59f43650d/wiki/docs/testing/eth06.md#f3-convivenza-fra-samba-e-telemetria) la latenza media HTTPS scende da 586,43 a 382,82 ms su otto richieste. Aggiornamento e ritorno della p1 combinata sono verificati in QEMU. La successiva serie sul NAS è rimasta incompleta.

[Esiti H3 e guest](evidence/laboratorio/r5-h3/results.json) · [Fonti e condizioni](evidence/laboratorio/r5-h3/manifest.json) · [Impronte](evidence/laboratorio/r5-h3/SHA256SUMS.txt)

### F1111, riposo e servizi della candidata

**Il confronto [F1111 con SD1](https://github.com/LoreXaI/Revival-OS/blob/8fa80bc55edc62cf9faaf4d1cc9795b805cfeed9/wiki/docs/testing/eth06.md#f1111-con-sd1-su-h3) è archiviato incompleto.** Solo il primo dei sei blocchi è valido, con cinque GET verificati e due risposte HTTPS 200. Nel secondo la guardia ha rilevato `PENDING`. I quattro file verificati restano nella diagnostica. I blocchi da 03 a 06 non sono partiti. Manca quindi un verdetto sulla prestazione congiunta.

Nelle [misure a riposo su H3](https://github.com/LoreXaI/Revival-OS/blob/8fa80bc55edc62cf9faaf4d1cc9795b805cfeed9/wiki/docs/testing/eth06.md#riposo-sul-kirkwood-con-p0-p1-p2-e-p3) i due profili con supervisione web in C hanno registrato la minore occupazione della CPU. Per ciascuna immagine si dispone di una sola finestra di 300 s, in ordine fisso, con entrambi i dischi in standby all’inizio e alla fine. Non si può stimare la variabilità fra avvii.

| Profilo | Configurazione | CPU occupata | Task creati in 300 s |
|---|---|---:|---:|
| P0 | Quattro finaliste | 21,303% | 10.651 |
| P1 | P0 con protezione storage transazionale | 21,461% | 10.636 |
| P2 | P0 con supervisione web in C | 11,520% | 5.566 |
| P3 | P0 con entrambi gli interventi | 11,790% | 5.750 |

Su P3 la misura segue l’avvio manuale di rTorrent tramite il servizio ordinario. La causa del mancato avvio iniziale resta incerta. Al [primo avvio di P4](https://github.com/LoreXaI/Revival-OS/blob/8fa80bc55edc62cf9faaf4d1cc9795b805cfeed9/wiki/docs/testing/eth06.md#primo-avvio-di-p4-sul-nas) la root `c889f666` ha superato la verifica dei 20 file, dei servizi e delle protezioni. I dischi erano in rotazione. La ricevuta non misura la CPU in standby. Il ritorno a P3 è stato provato in QEMU.

Per i [magnet di rTorrent](https://github.com/LoreXaI/Revival-OS/blob/4a1a5f817c3cb475c91e356016b69c5ff37f8144/wiki/docs/testing/rtorrent.md), la ricevuta del NAS attesta l’installazione di `5692ce4`, che corregge i permessi della cartella dei metadati. L’avvio automatico del download introdotto con `7879199` è stato verificato in ARM926. Il download parte con destinazione libera e autorizzazione valida, resta fermo se la protezione interviene prima della risposta del peer.

[Esiti e contatori](evidence/laboratorio/r5-services/results.json) · [Fonti, calcolo e limiti](evidence/laboratorio/r5-services/manifest.json) · [Impronte](evidence/laboratorio/r5-services/SHA256SUMS.txt)

## Ethernet e allocazione RX

| Campagna e fonte | Stato e ambiente | Risultato e decisione | Condizione per proseguire |
|---|---|---|---|
| [ETH-06](https://github.com/LoreXaI/Revival-OS/blob/8fa80bc55edc62cf9faaf4d1cc9795b805cfeed9/wiki/docs/testing/eth06-coverage.md#prossime-decisioni) | 38 obiettivi · TS-419P+ e laboratorio | F0.2 resta sospeso. Direct ha dimostrato un beneficio locale. | F1111 archiviato incompleto. Tenere distinte le verifiche di ETH-T0 e SATA-01B. |
| [ETH-01](https://github.com/LoreXaI/Revival-OS/blob/389ded37b221669903200be7f369efce8482325c/docs/evidence/v1.91-rc1/kernel-mv643xx-physical.md) | Archiviata · Host e modello IRQ | Con il riconoscimento ritardato una simulazione riproduce sette rientri senza lavoro su otto invocazioni. Un’altra ipotesi produce una sola invocazione. La causa hardware resta aperta. | Tracciare maschera, causa e riarmo nello stesso ciclo prima di riusare l'ordine degli accessi. |
| [ETH-05A](https://github.com/LoreXaI/Revival-OS/blob/389ded37b221669903200be7f369efce8482325c/docs/evidence/v1.91-rc1/kernel-mv643xx-physical.md) | Archiviata con arresto · TS-419P+ | Quattro trasferimenti brevi integri. Il guardiano termina dopo 9,9 s del primo carico sostenuto. La causa esatta non è registrata. | Registrare l'esito del guardiano e gli IRQ non gestiti anche all'arresto. |
| [ETH-05B](https://github.com/LoreXaI/Revival-OS/blob/389ded37b221669903200be7f369efce8482325c/docs/evidence/v1.91-rc1/kernel-mv643xx-physical.md) | Archiviata con arresto · TS-419P+ | In quiete 2.143 IRQ in 2,03 s per 25 pacchetti. Interrotta la prova breve. Nessuna finestra sostenuta. | Richiedere avanzamento e quiete verificabili prima del carico. |
| [C1/C2](https://github.com/LoreXaI/Revival-OS/blob/337fb49b2d0e5d9e19355c0ffa2517dd85e8366c/wiki/docs/testing/rc-int-01.md) | Integrato in H3 · TS-419P+ | R0 ha isolato C2 senza sonde. H3 conserva i crediti 64/64/64. | Per valutare altri crediti occorrono controlli ripetibili per classe di traffico. |
| [MEM-01](https://github.com/LoreXaI/Revival-OS/blob/337fb49b2d0e5d9e19355c0ffa2517dd85e8366c/wiki/docs/testing/rc-int-01.md) | Archiviata · TS-419P+ | Su cinque avvii sono integri 15 trasferimenti RX e 15 download. La deriva dei controlli esclude la selezione prestazionale di ETH-H o R1. R1 e Page Pool restano fuori. | Prima di riaprire il confronto verificare la stabilità del controllo e la distribuzione dei frame. |

## Servizi e integrazione

| Campagna e fonte | Stato e ambiente | Risultato e decisione | Condizione per proseguire |
|---|---|---|---|
| [SYS-01](#f1111-riposo-e-servizi-della-candidata) | TS-419P+ e ARM926 | Riposo misurato da P0 a P3. Avvio di P4 verificato sul NAS. | Valutare separatamente riposo e risveglio di P4. La contesa del campionatore è rinviata a SCHED-01. |
| [SMB/CESA](https://github.com/LoreXaI/Revival-OS/blob/d6d3286878136ba77f5cbbb78daa9b6342ef4c23/wiki/docs/testing/samba-s1.md) | Diagnostica · TS-419P+ | Nelle prove con sonde su H3, S0 ha usato Nettle e S1 Marvell. Senza sonde il provider rimane ignoto. | Ripetere la verifica del provider se cambiano binari o formato dei messaggi. |
| [S1](https://github.com/LoreXaI/Revival-OS/blob/d6d3286878136ba77f5cbbb78daa9b6342ef4c23/wiki/docs/testing/samba-s1.md) | Funzionale · Candidata | Avvio automatico e ritorno temporaneo a S0 verificati. Il controllo S0 ha superato il margine di memoria in due coppie. | Resta la convivenza durante il check RAID. Per stimare il guadagno servono controlli ripetibili. |
| [RC-INT-01](https://github.com/LoreXaI/Revival-OS/blob/337fb49b2d0e5d9e19355c0ffa2517dd85e8366c/wiki/docs/testing/rc-int-01.md) | Decisione G4 · Rev2 | R0 → ETH-H → R1 → ETH-H → R0. La deriva di CPU, dashboard e memoria limita il confronto. Le guardie funzionali sono state verificate separatamente su H3. | Tenere separate revisioni, condizioni e finestre sospese. |

## Simulazione e politiche

| Campagna e fonte | Stato e ambiente | Risultato e decisione | Condizione per proseguire |
|---|---|---|---|
| [QK-01](https://github.com/LoreXaI/Revival-OS/blob/a2c5d4e5c591a3006f55a404384d9bc215663ac8/wiki/docs/testing/qk01.md) | Permanente · Guest ARM926 e simulazione | Replay per membro dopo la ripartizione MD e replay Ethernet separato. Il banco include NFS via scheda virtuale e un recheck rTorrent in RAM. | Verificare identità, conteggi, completamenti, barriere e residui quando cambiano gli ingressi. I tempi del NAS richiedono una calibrazione indipendente. |
| [SIM-06](https://github.com/LoreXaI/Revival-OS/blob/ee95a8b1243a0d8f0f71a6054ba265b4a4733552/tools/kirkwood-sim/k6/HANDOFF-A6.md) | Conservata · Confronto fra simulazione ed evidenze | A 8 MiB con NFS limitato l'errore di pausa sale da 0,20 a 2,50 s. Il modello non spiega il segno del delta aggregato. | Separare cadenza, dimensione effettiva, costo del produttore e domanda concorrente. |
| [SIM-07](https://github.com/LoreXaI/Revival-OS/blob/174b2cfd0d7ae93f27d7656d7f0de9072908ad67/tools/kirkwood-sim/qk01/calibration/README.md) | Pianificata · Interfacce di calibrazione | Nessun aggiornamento automatico dei coefficienti. K5 e le riserve indipendenti restano congelati. | Richiedere campioni separati, miglioramento predittivo verificato, regressioni su campagne passate e profilo ripristinabile. |
| [ML-01](https://github.com/LoreXaI/Revival-OS/blob/73a727824138d6410ce479260c6f961c47977ed6/tools/kirkwood-policy/diagnosis/README.md) | Chiusa · Simulazione | 144 astensioni su 144. Vantaggio ideale in validazione 0,00132519% rispetto a C2. Conservare il criterio e i casi negativi. | Calcolare prima il vantaggio teorico. Solo un dominio nuovo con margine sufficiente giustifica altro addestramento. |
| [ML-02](https://github.com/LoreXaI/Revival-OS/blob/73a727824138d6410ce479260c6f961c47977ed6/tools/kirkwood-policy/ml02/README.md) | Chiusa · Simulazione | 384 terne. Risparmio CPU simulato dell'albero 0,524% su cinque carichi nuovi e vincolo di durata violato in validazione. Resta 64/64/64. | Richiedere beneficio ulteriore rispetto al miglior fisso e rispetto dei limiti di latenza. |
| [ML-03](https://github.com/LoreXaI/Revival-OS/blob/73a727824138d6410ce479260c6f961c47977ed6/tools/kirkwood-policy/ml03/README.md) | Chiusa · Host e simulazione | 10.000 replay. Turni TX da 32 riducono le chiamate, ma il guadagno medio sul test è 0,288% e la sezione critica massima cresce in 376 episodi su 500. Resta 16. | Ricalibrare il costo osservato prima di aumentare la scala. Misurare anche le code. |

## Storage e DMA

La prova [SATA-02](https://github.com/LoreXaI/Revival-OS/blob/a0201f48df9823d5c5fe2f28d58397506edd62f3/wiki/docs/testing/eth06.md#risveglio-attraverso-uno-stato-ata-incerto) distingue l’ultimo stato energetico confermato dall’esito della sonda corrente. Una risposta incerta tra standby e rotazione può influire anche sull’anticipo di SMART. La variante resta separata dalla correzione di sincronizzazione della r5.

Per distinguere la verifica dei motori dal loro impiego in Linux MD consultare i [contatori fisici HW1 e i sommari ARM926](archivio-hw1.md#xor-e-raid).

| Campagna e fonte | Stato e ambiente | Risultato e decisione | Condizione per proseguire |
|---|---|---|---|
| [XOR-DMA-01](https://github.com/LoreXaI/Revival-OS/blob/69f765eca8aa67ee07dc12d0590006484b780ba4/wiki/docs/testing/xor-dma-01.md) | Prova fisica pendente · Build e guest | X0 e X1 distinguono la configurazione MD dal selettore DMA. Il ripiego software con zero canali non attesta offload. I kernel di integrazione non hanno loop. | Preparare due profili col supporto loop, RAID5 su fixture e prova di completamento XOR. Separare da RAID1 e dalle misure Ethernet. |
| [SATA-01](https://github.com/LoreXaI/Revival-OS/blob/610c292ea8ada622f184970c5bdf1729f4715460/docs/evidence/v1.91-rc1/sata-mv/phase2.md) | Variante 01B integrata dal profilo 96 | GE1 conserva MPP20–23. Sul Kirkwood sono presenti due porte native oltre alle quattro del 7042. | Verificare a parte le prese eSATA con dispositivi dedicati e le spie verdi del 7042. |

## Evidenze consultabili senza rete

Archivio iniziale, precedente alla chiusura G4 e alla r5. Lo stato attuale è nelle tabelle sopra.

[Registro iniziale in JSON](evidence/laboratorio/v1/campagne.json) · [Manifesti di S1, QK-01, XOR e integrazione](evidence/laboratorio/v1/lots.json) · [Provenienza e metodo](evidence/laboratorio/v1/manifest.json) · [Impronte SHA-256](evidence/laboratorio/v1/SHA256SUMS.txt)

Gli estratti permettono di consultare gli esiti e identificare il materiale originale. Per ricalcolare costi, errori o distribuzioni occorrono i dati e i protocolli delle singole campagne. Per controllare una fonte da un clone contenente la revisione indicata, confrontare con il manifesto il risultato di `git show COMMIT:PERCORSO | sha256sum`.
