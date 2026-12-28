# Quanto costa aspettare il secondo disco?

**MEM-04C · 96 · Linux 6.12.119 · Kirkwood 88F6282 e 88SX7042.** Conservare il comportamento SATA della candidata. Il caso più favorevole al raggruppamento dei due membri dimezza gli ingressi nel modello, ma con 10 µs recuperabili per ingresso risparmierebbe solo **0,303 punti di CPU** alla frequenza fisica. Il p99 può peggiorare persino quando il software inizia a raccogliere le risposte prima. Conviene verificare per prima la geometria dei comandi che il sistema forma già da solo.

[Dossier MEM-04C](mem04c.md) · [Confronti HC0](evidence/mem04c/v1/sata.json) · [PHY-01](phy01.md) · [Check isolato](evidence/phy01/resume-v1/solo.json) · [Nove fotografie](evidence/mem04c/v1/counters.json) · [Bilanci](evidence/mem04c/v1/profile.json) · [SATA-MV storico](sata-mv.md) · [SIM-08](sim08.md)

## Quante operazioni spariscono già a monte?

**Misura.** Nel check isolato della 96, 3.528.000 KiB fisici sui due membri in 47,87 s per 29.006 letture, in media 121,630 KiB. Gli IRQ del gruppo storage sono 28.998, cioè 605,77/s e 8,417 per MiB fisico. Lo storico r4 B4 aveva 7.072 operazioni e 7.067 IRQ in 31,25 s. La frequenza cresce di circa 2,68 volte cambiando anche firmware e carico. Il gruppo comprende SATA, AHCI e ATA. Gli otto eventi di scarto non identificano né la linea né le singole coppie. I 27,79 ms/MiB **logico** della 96 sono CPU globale. Il tempo dei comandi include attività autonoma dei dischi e le latenze dei due membri si sovrappongono.

**Controverifica degli otto intervalli.** Alle 29.006 letture si aggiungono 13.059 e 13.053 fusioni sui due membri. In unità di 64 KiB il volume equivale a 55.125, contro 55.118 fra completamenti e fusioni. Se ogni BIO originale valesse 64 KiB e ogni fusione eliminasse una richiesta, la differenza sarebbe compatibile con sette fusioni già accreditate prima dell'inizio. È un esempio di contabilità possibile. I contatori da soli non provano la forma dei BIO.

| Membro | Letture + fusioni − settori/128 per intervallo | Minimo stock compatibile di fusioni in attesa ai nove estremi |
|---|---|---|
| 0 | −7, 0, 9, −9, 9, −3, −6, 0 | 7, 0, 0, 9, 0, 9, 6, 0, 0 |
| 1 | 0, 0, 0, 0, 9, −9, 0, 0 | 0, 0, 0, 0, 0, 9, 0, 0, 0 |

La terza colonna cumula la seconda aggiungendo il minimo offset che mantiene la somma non negativa. Ha segno opposto al residuo di volume del riduttore. Linux registra le [fusioni](https://github.com/gregkh/linux/blob/v6.12.119/block/blk-merge.c#L830-L840) anche fra [BIO e richiesta](https://github.com/gregkh/linux/blob/v6.12.119/block/blk-merge.c#L1040-L1048), i [settori anche a completamenti parziali](https://github.com/gregkh/linux/blob/v6.12.119/block/blk-mq.c#L859-L867) e le [operazioni a fine richiesta](https://github.com/gregkh/linux/blob/v6.12.119/block/blk-mq.c#L1070-L1114). Restano possibili richieste di altre dimensioni e sfasamenti del campionamento. I delta letture meno IRQ sono 3, 0, 0, 4, −6, 4, −1 e 4. Il segno variabile impedisce di interpretare il saldo finale come numero di ingressi evitati.

### Perché le nove fotografie a zero non escludono lavoro pendente?

Il raccoglitore di PHY-01 riprende `md-sample.sh` (SHA-256 `cac2ae1b5f60c4c5b167c6da0736ad173fb25388a6004542f3025ac780397df6`, righe 79–88 e 174–179). Da `md/rdN/block/../uevent` ricava il disco genitore della partizione e legge `/sys/block/sdX/stat`. Il nono campo è zero a tutti gli estremi per entrambi i dischi. Ciò è compatibile con richieste già contabilizzate sulle partizioni.

* Il [remap](https://github.com/gregkh/linux/blob/v6.12.119/block/blk-core.c#L569-L584) corregge il settore mantenendo il dispositivo del BIO. [blk_mq_bio_to_request](https://github.com/gregkh/linux/blob/v6.12.119/block/blk-mq.c#L2660-L2679) chiama `blk_account_io_start` già [prima del plug](https://github.com/gregkh/linux/blob/v6.12.119/block/blk-mq.c#L3130-L3152). Il contatore in volo è locale al dispositivo della richiesta.
* Le [macro di accounting](https://github.com/gregkh/linux/blob/v6.12.119/include/linux/part_stat.h#L57-L80) propagano settori, operazioni e fusioni dalla partizione al disco mediante `part_stat_add`. Per `in_flight`, `part_stat_local_inc` e `part_stat_local_dec` aggiornano solo il dispositivo interessato.
* In Linux 6.12.119 [stat](https://github.com/gregkh/linux/blob/v6.12.119/block/genhd.c#L979-L1008) usa [part_in_flight](https://github.com/gregkh/linux/blob/v6.12.119/block/genhd.c#L121-L134). L'attributo separato [inflight](https://github.com/gregkh/linux/blob/v6.12.119/block/genhd.c#L1023-L1036), su code mq, ispeziona invece i [tag in stato di esecuzione](https://github.com/gregkh/linux/blob/v6.12.119/block/blk-mq.c#L88-L125). Nessuna delle due letture dà da sola il numero di comandi rimasti nel controller.
* Anche [io_ticks](https://github.com/gregkh/linux/blob/v6.12.119/block/blk-core.c#L1008-L1022) dipende da aggiornamenti per evento e dispositivo. Interpretare 14,39% e 15,15% come tempo contabilizzato, senza dedurne l'autonomia dei dischi o una riserva di banda dell'85%. Alla prossima finestra già autorizzata, i contatori della partizione accanto a quelli del disco agli estremi aiuterebbero a distinguere questi casi. Non introducono l'identità delle singole richieste.

**Una distribuzione impossibile.** Il quinto intervallo contiene 2.740 unità per lato in 1.174 e 1.180 operazioni. Con completamenti interi, neppure tutte da 128 KiB bastano. Il limite operativo di 1.280 KiB permette al massimo 18 unità aggiuntive rispetto a 128 KiB. Servono almeno 22 operazioni superiori a 128 KiB per membro, arrotondando in alto 392/18 e 380/18. La miscela 64/128 compatibile con la media generale fallisce localmente. È una discriminante per S5.

## Cosa può aggregare HC0?

Il [driver](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/sata_mv.c#L1060-L1119) disattiva la coalescenza se almeno una soglia è zero. Conteggio massimo 255, timer a 24 bit con conversione nominale a 150 cicli/µs. I [parametri](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/sata_mv.c#L76-L84) sono comuni e letti in [inizializzazione](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/sata_mv.c#L3956-L3957). Le quattro porte del 7042 usano HC0. Con coalescenza il [mascheramento](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/sata_mv.c#L996-L1007) sostituisce le notifiche DONE individuali con quella di gruppo, mantenendo le cause di errore. Il [gestore](https://github.com/gregkh/linux/blob/v6.12.119/drivers/ata/sata_mv.c#L2850-L2910) distingue le porte. Il banco assume un contatore comune, timer dal primo completamento, prima soglia vincente e cause leggibili allo snapshot. Queste regole consentono aggregazione fra membri. La cronologia elettrica e la riasserzione reale restano da verificare. INTx storico, PCI_MSI disabilitato nella configurazione di riferimento. **0/0 sulla 96 resta una previsione** finché mancano i valori di avvio.

**Replay.** I 68 controlli C di programmazione sono riprodotti su Linux 6.12.119 e 6.18.68, 17 casi per versione e per configurazione a due o quattro porte. Riprodotti anche i due prospetti prestazionali e le quattro tabelle del banco SATA-MV, inclusi avanzamento, errori e sensibilità alla conferma delle cause. Su 192 confronti con A, 104 riducono le azioni IRQ e tutti questi 104 peggiorano il p99 dalla domanda al completamento. Rimangono le 32 sequenze pendenti nell'ipotesi alternativa sulla conferma, motivo ulteriore per evitare una promozione.

**Nuovo esperimento con arrivi imposti.** Riuso di `devices.edma.Controller`, porte 0 e 1, anelli da 32 elementi, tag locali 0–30 e INTx con 3 µs sintetici di propagazione. A–E indicano rispettivamente conteggio/µs 0/0, 2/50, 2/100, 4/100, 4/250. P5, P16 e P32 fissano conteggio 2 e timer 5, 16 o 32 µs. A ogni istante scade l'eventuale timer, si pubblicano le risposte e si serve l'ingresso dovuto. Il p99 è il rango superiore dal deposito CRPB allo snapshot del gestore, senza addebito CPU. Lo scarto fra ultimo deposito e ultimo drenaggio resta nel dataset.

| Ipotesi di arrivo | Risposte | Azioni A → B | p99 A → B in µs |
|---|---:|---:|---:|
| Equidistanti | 29.006 | 29.006 → 29.006 | 3 → 53 |
| Coppie su due porte a 10 µs | 29.006 | 29.006 → 14.503 | 3 → 13 |
| Uniformi indipendenti, seme 7042 | 2.048 | 2.044 → 1.991 | 3 → 53 |
| Otto risposte a 8 µs | 2.048 | 2.048 → 1.024 | 3 → 11 |
| Coppie e IRQ rinviati nei primi 400 µs ogni 4 ms | 2.048 | 1.942 → 1.024 | 373 → 374 |

Le due previsioni congelate sono rispettate. La frequenza usata è 29.006 risposte in 47,87 s, con finestra ridotta proporzionalmente a 2.048 per le sensibilità. P5 manca le coppie a 10 µs, P16 le raccoglie. Sulle raffiche di otto, E scende a 512 azioni con p99 di 27 µs. Anche A può raccogliere più risposte in un ingresso. Per tornare alla misura, risparmiare metà dei **28.998 IRQ osservati** a 10 µs netti darebbe 0,303 punti CPU. Per un punto occorrerebbero 33,016 µs per ingresso evitato e per cinque punti 165,08 µs. Soglia ottimista se parte delle linee fosse estranea. I costi per risposta di EDMA, libata e SCSI restano dovuti.

## Cosa succede se anche il gestore consuma il core?

**Esperimento sintetico con credito restituito dopo il confronto dei dati.** La matrice ha 90 righe. Ogni esecuzione mantiene 128 MiB logici e 256 MiB fisici. Le offerte di [SIM-08](sim08.md) sono i primi 2.048 blocchi da 64 KiB, capacità di riferimento 96 MiB/s. Si attende l'ultimo blocco di ogni gruppo prima di emettere un comando per membro. Completa il gruppo quando entrambe le risposte sono state servite e il confronto FIFO è finito. Il produttore può quindi riusare il credito. La chiusura richiede anelli vuoti, un solo completamento per comando e tutto il lavoro CPU esaurito.

Il servizio seriale per membro vale 40 µs più il trasferimento a 96 MiB/s arrotondato in alto al µs. Il secondo membro deposita la risposta 10 µs più tardi. Ogni azione impegna il core per F µs fissi più 20 µs per risposta. Il confronto richiede 24.000 µs per MiB logico ed è interrompibile dall'IRQ. Si assume nullo il costo CPU di emissione. Questi parametri illustrano una sensibilità e **non sono stimati dalla 96**. I comandi sono già formati. Non si aggiungono fusioni alla geometria dichiarata.

| KiB × profondità logica | Credito KiB | Azioni A → B | CPU µs/MiB A → B | MiB/s A → B | Massimo intervallo completamenti A in µs |
|---|---:|---:|---:|---:|---:|
| 64 × 4 | 256 | 4.096 → 2.048 | 24.960 → 24.800 | 40,055 → 40,314 | 2.375 |
| 128 × 2 | 256 | 2.048 → 1.024 | 24.480 → 24.400 | 40,832 → 40,966 | 4.466 |
| 256 × 1 | 256 | 1.024 → 512 | 24.240 → 24.200 | 28,709 → 28,709 | 8.708 |
| 128 × 4 | 512 | 2.048 → 1.024 | 24.480 → 24.400 | 40,832 → 40,966 | 4.526 |
| 256 × 2 | 512 | 1.024 → 512 | 24.240 → 24.200 | 41,219 → 41,287 | 8.768 |

Con F = 10 e offerta nativa, 256 × 1 risparmia CPU ma perde la sovrapposizione fra dischi e confronto. Aumentare il credito ripristina il rendimento al prezzo di intervalli lunghi. Passando da 64 × 4 A a 128 × 2 B, il risparmio è 560 µs/MiB, inferiore alla somma di 480 e 160 dei due interventi isolati. Dopo aver evitato metà dei comandi resta metà delle occasioni per aggregare notifiche. La base da 64 KiB senza fusioni è particolarmente favorevole all'intervento rispetto alla 96 reale.

**Il punto di misura può invertire il verdetto.** Con 128 × 2 e F = 10 il p99 fino allo snapshot passa da 23 a 13 µs. Fino alla fine del relativo IRQ passa da 53 a 63 µs. Per coppie isolate a 10 µs con i due gestori serializzati, il massimo dei due tempi finali è 3 + 2(F + 20) − 10 per A e 10 + 3 + F + 40 per B. Pareggio a F = 20 µs. Con F = 40 il p99 finale migliora da 113 a 93 µs. Questa soglia dipende dalla distanza fra le risposte ed è distinta dai 33,016 µs per un punto del core. A F nullo non si risparmia CPU. Azzerando anche confronto e costo per comando, 128 × 2 impiega 1.375.245 µs sia con A sia con B.

Con il secondo disco a 72 MiB/s e uno stallo di 12 ms dopo 8 MiB, B non evita ingressi a 128 × 2. Il p99 fino allo snapshot sale da 3 a 53 µs. Il controllo `busy` aggiunge ogni 2 MiB emessi 100 µs indivisibili e 300 µs interrompibili da SATA, per 25.600 µs complessivi fuori dalla colonna CPU storage. Il tempo A sale da 3.134.786 a 3.160.386 µs. È una perturbazione di tipo IRQ Ethernet e lavoro prioritario come il thread CESA FIFO 50. Non ricostruisce i rispettivi driver. Nel check isolato il gruppo CESA riportava zero IRQ.

## Il pacing può sostituire i comandi grandi?

A 128 × 2 con A e offerta SIM-08 limitata a 32 MiB/s, il massimo intervallo fra completamenti logici, inclusa la prima consegna, è 566,700 ms con regolatore originale, 34,980 con riporto frazionario e 7,000 con il profilo dinamico ispirato a DRBD. Le velocità risultano 33,581, 31,892 e 31,965 MiB/s. Il primo supera il nominale in un prefisso breve. I riferimenti nativo e frazionario conservano i checkpoint del modello breve da 511,9375 MiB. Il sedicesimo del volume fisico vale circa 119.137 MiB, quindi la stessa frequenza di checkpoint non è trasferibile. Il lavoro CPU resta 24.480 µs/MiB in tutti e tre. La sequenza di offerta è congelata a monte. I nuovi completamenti agiscono sul credito locale e non ricalcolano la storia del regolatore. Il confronto isola distribuzione e sovrapposizione, senza predire il servizio SMB.

Linux dimensiona il [blocco di sincronizzazione](https://github.com/gregkh/linux/blob/v6.12.119/drivers/md/raid1-10.c#L3-L4) a 64 KiB. La finestra di verifica velocità è 128 KiB. La soglia Revival di quattro blocchi regola il controllo della contesa. La [barriera RAID1](https://github.com/gregkh/linux/blob/v6.12.119/drivers/md/raid1.c#L970-L1015) incrementa il contatore e richiede un valore inferiore a 32 sul bucket. Le [regioni da 64 MiB](https://github.com/gregkh/linux/blob/v6.12.119/drivers/md/raid1.h#L6-L27) sono indicizzate per hash. A 35,98 MiB/s un attraversamento richiede in media 1,78 s, a 32 MiB/s due secondi. Una pausa ogni secondo non segue automaticamente questi confini. Posizione iniziale, collisioni, I/O ordinario e allineamento temporale restano da misurare.

Nessuna delle cinque profondità simulate è una ricostruzione dell'occupazione fisica. Comandi aggregati possono emergere da fusioni a valle. Aumentare invece l'unità **logica** MD richiederebbe una qualifica dedicata di allocazioni, credito, barriere, confronto, annullamento e percorsi di recupero. Proteggere il lavoro necessario al rilascio delle barriere prima di ammetterne altro.

## Che cosa serve davvero ad A e B?

Confronto fra [SATA-00](https://github.com/LoreXaI/Revival-OS/blob/48a762b/kernel/experiments/sata-mv/SATA-00-diagnostics.patch), [S5](https://github.com/LoreXaI/Revival-OS/blob/08b8e18cf59f2822c738546e4022a084b701e5d1/kernel/phy01/s5.md) e [S7](https://github.com/LoreXaI/Revival-OS/blob/08b8e18cf59f2822c738546e4022a084b701e5d1/kernel/phy01/s67.json). La disponibilità degli schemi nel ramo diagnostico non implica attivazione sul NAS.

| Domanda | SATA-00 | PHY-01 e lacuna decisiva |
|---|---|---|
| Quanti byte e tag per membro? | Istogramma di profondità all'emissione | 5.20 porta, tag, byte e SG prima/dopo DMA. Associare porta e membro con inventario. Tag riutilizzabili, scartare cicli ambigui e perdite. |
| Quante risposte per notifica? | Lotti e intervalli per porta, misure host condivise da contare una volta | 5.21 raccolta CRPB, 5.22–23 maschera per porta. Manca l'identificatore di ingresso IRQ per riunire le porte. |
| Quale costo è evitabile? | Gestore dopo il lock, inclusi i drenaggi | 5.22–23 include completamenti libata. Servirebbero estremi del gestore con numero di risposte su tutte le porte, variando il lotto. IRQ disabilitati altrove e arrivo fisico restano ignoti. |
| Chi è in attesa? | Profondità e durata di arresto | 5.1–11 lavoro MD, velocità e attese, S7 risveglio e ripresa. Manca il legame univoco dopo split e merge. |
| Errori e recupero? | Arresti e contatori | 5.21 stato e 5.24–25 arresto. Servono log di errore e recupero, distinguere retry e PIO. |

**Priorità 1, nello stesso turno già previsto.** Sulla 96 acquisire ai bordi parametri effettivi, linea IRQ, contatori membri e avanzamento. In DIAG, breve OFF/ON/OFF con S5 senza perdite. Verificare la previsione delle richieste oltre 128 KiB soltanto se si ripete la media superiore a 128 KiB con letture intere e traffico identificato. Se il bilancio non torna, riesaminare copertura e unità prima di cambiare geometria.

**Priorità 2, condizionata.** Solo se resta margine, distinguere ingressi IRQ fra porte con due marcatori host e costo di raccolta misurato. Il tempo fra due letture software di CRPB non basta a predire quante coppie fisiche cadano entro 50 µs. Scartare l'obiettivo di un punto CPU se persino il limite superiore ripetibile del costo fisso per la quota di notifiche evitabile è insufficiente.

**Avvio alternativo rinviato.** Un profilo diverso riguarderebbe tutto il controller, anche fuori dal check. Un eventuale confronto su più avvii A/B/A dovrebbe pareggiare dose, misurare p99 concorrente, CPU globale e drenaggio, escludere regressioni anche senza manutenzione. Arresto per errori, reset, mancato progresso, veto storage o perdita d'integrità. Rientro a cura di B con configurazione originale, verifica link, NCQ, parametri, MD e standby. Nessuna modifica o accesso al banco in MEM-04C.

## Come riprodurre le verifiche?

Dalla radice del ramo, con gli alberi Linux locali indicati dalle due variabili. Per i controlli C servono compilatore, sanitizzatori e gli ingressi del banco [SATA-MV](sata-mv.md). Il replay MEM-04C usa Python e i dati versionati.

```sh
S=docs/evidence/v1.91-rc1/sata-mv
python3 -B "$S/performance/verify_c.py" "$TREE_R4/drivers/ata/sata_mv.c" "$TREE_618/drivers/ata/sata_mv.c"
python3 -B "$S/performance/study.py" | cmp "$S/performance/observed.tsv" -
python3 -B "$S/performance/study.py" --model | cmp "$S/performance/model.tsv" -
python3 -B "$S/sim/verify.py" --tree "$TREE_R4"
cd tools/kirkwood-sim
python3 -B -m unittest mem04c.test_sata
python3 -B -m mem04c.sata
```

Le colonne `open_columns` e `closed_columns` accompagnano le righe. I digest identificano i due ingressi. I tempi sono in µs, `done10_KiB` è il massimo completato in 10 ms mobili. Il codice non esegue accessi ai dispositivi.
