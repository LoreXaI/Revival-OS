# Chi ottiene il core quando RAID1 si svuota?

**Dopo i confronti v8 e v10 resta finalista C4 con soglia 4 e una sola opportunità di cessione dopo contesa.** Nel guest ARM926 il lettore termina prima e il p95 migliora in entrambi gli ordini. La variante sposta parte del check oltre la fine della lettura. Una replica strumentata perde il 5,51% di velocità RAID rispetto a C4 libero. Il massimo peggiora in una replica senza cronologia. Conserviamo il riferimento ordinario.

Esperimento RAID1-OPT-01, Linux 6.12.119, singolo core PREEMPT_NONE a 100 Hz, RAID1 sintetico sano. [Qualificazione e prove precedenti](raid1-opt-01.md) · [Indice](index.md). Nessuna modifica alla 96, alla diagnostica di A o al banco. Il vantaggio superiore a cinque volte misurato nel microbenchmark riguarda il solo confronto delle pagine. I tempi seguenti appartengono a QEMU.

[Verifica successiva R-ML-01 sui carichi misti e sugli indici di barriera](r-ml-01.md)

## Quanto lavoro viene restituito al lettore?

Nella serie RAMP ogni fase comprende un check di 63,9375 MiB e 64 letture dirette da 128 KiB sul volume ext4, con verifica dei byte. Due ordini speculari e medesima immagine. Nella variante **R** il produttore, dopo un drenaggio per contesa, rilegge senza azzerare le basi della 0009. Se non osserva progresso ordinario o se resta domanda, concede una sola opportunità di esecuzione tramite `yield()`. Il lavoro riprende anche quando nessun altro task ha eseguito. Nessun timer aggiunto. Nelle finestre native C4 strumentate le 54 cessioni richieste su 116 drenaggi nel lettore dipendono tutte dall’assenza di progresso. Nelle altre 62 valutazioni era già avanzato il contatore. Il caso con I/O ancora pendente rimane poco rappresentato.

Senza cronologia aggiuntiva, limite nativo alto, soglia 4. In ogni cella andata e ritorno. Il primo intervallo comprende l’avvio del check. P95 è il quarto valore più alto, p99 coincide col massimo. Il tempo dei due lavori comprende il riscontro finale dello stato.

| Misura | REF | C4 | C4 + R |
|---|---:|---:|---:|
| p95 lettore, ms | 4,761 / 5,425 | 5,118 / 5,780 | **3,354 / 3,130** |
| Lettore, ms | 220,18 / 201,43 | 192,85 / 195,13 | 169,85 / 163,62 |
| Lettore, MiB/s | 36,33 / 39,72 | 41,48 / 41,00 | 47,10 / 48,89 |
| RAID, MiB/s | 84,02 / 84,66 | 155,18 / 157,10 | 157,92 / 161,18 |
| CPU globale, ms/MiB logico RAID | 10,95 / 10,79 | 5,47 / 5,63 | 5,79 / 5,63 |
| Tick occupati | 70 / 69 | 35 / 36 | 37 / 36 |
| Due lavori, ms | 761,00 / 755,19 | 412,03 / 407,00 | 404,87 / 396,68 |

Rispetto a REF si mantiene il risparmio di circa 47–48% dei tick. Rispetto a C4 da solo il p95 cala del 34,5 e 45,8%, ma il massimo al ritorno sale da 7,439 a 10,148 ms. Il miglioramento del p95 sopravvive all’esclusione retrospettiva dell’avvio. R non ha dimostrato un ulteriore risparmio di CPU. Il lettore comprende anche convalida e osservazione di `sync_action`. Non equivale a una consegna SMB.

**A tempo comune**, con cronologia, dopo 100 ms dal lettore pronto si osservano i progressi seguenti. La seconda misura fissa invece l’avanzamento applicativo. Un blocco MD vale 64 KiB logici.

| Profilo | Letture verificate a 100 ms | Blocchi MD a 100 ms | Blocchi MD alla consegna di 8 MiB |
|---|---:|---:|---:|
| REF | 27 / 31 | 104 / 104 | 216 / 208 |
| C4 | 28 / 31 | 204 / 212 | 432 / 448 |
| C4 + R | **33 / 33** | 172 / 164 | 294 / 300 |

Al termine della lettura, R ha differito il 63,9 e il 61,7% del volume aggiuntivo che C4 aveva completato rispetto a REF. La frazione è `(C4 − R) / (C4 − REF)` sui blocchi. Include l’effetto di un lettore che finisce prima. Non misura la quota di CPU ceduta. Il residuo passa da 194/185 a 232/231 ms. Il tempo totale aumenta del 3,27 e 5,83%, con velocità MD −3,17 e −5,51%. La seconda coppia manca la tolleranza del 5% rispetto al solo C4. Il confronto con REF soddisfa il criterio originario ma le velocità sono diverse.

Nel tratto finale comune di 256 completamenti successivi all’ultima lettura, nessuna nuova decisione di drenaggio per contesa. Tempi 75,836/81,859 ms con C4 e 75,829/73,309 con R. È un controllo retrospettivo sugli ultimi 16 MiB. Resta aperto il costo a sistema completamente libero. Il sensore può ancora reagire una volta a domanda passata.

## Perché il drenaggio non basta?

Nella serie RAMP nativa C4, **98 zeri su 103** cadono dopo il completamento software del BIO e prima del timestamp di ritorno di `read`. Il lettore è eseguibile in tutti i 103 casi. Tre zeri cadono durante la verifica, uno prima del submit e uno fra consegne. L’assenza di I/O pendente da sola non esclude un servizio in attesa del core.

La [funzione md_done_sync](https://github.com/gregkh/linux/blob/v6.12.119/drivers/md/md.c) chiama `wake_up` dopo ogni decremento. Lo zero soddisfa la condizione di uscita dall’attesa. In 99 dei 103 episodi il produttore era già stato risvegliato prima dello zero. La sonda distingue il richiamo del meccanismo di risveglio, la transizione a eseguibile e il successivo ingresso sul core. Il controllo precedente delle barriere aveva trovato zero passaggi lenti su 384 letture, pur osservando la barriera 217 volte.

Mediane in µs rispetto allo zero, due ordini aggregati. Sono distribuzioni di eventi dipendenti, con numero di opportunità diverso. La prima lettura completata dopo lo zero può essere già stata presentata prima. Le mediane non formano una singola cronologia.

| Evento | C4 | C4 + R |
|---|---:|---:|
| Ultima transizione del produttore a eseguibile | −258 | −262 |
| Rientro del produttore | 16 | 15 |
| Ritorno dall’attesa | 29 | 29,5 |
| Nuova chiamata a sync_request | 35 | 1.453 |
| Prossimo ingresso del lettore | 487 | 54 |
| Ritorno della prossima lettura | 1.135 | 160,5 |
| Prossima consegna verificata | 1.880 | 1.007,5 |

Prima della nuova chiamata MD si passa da 12 consegne su 103 occasioni a 67 su 116. Le chiamate MD prima della consegna successiva scendono in mediana da 8 a 0 e nel massimo da 38 a 12. Il p95 dal completamento software al ritorno di read passa da 3,344/3,168 a 1,943/2,391 ms. Il p95 da submit a completamento passa da 0,477/0,506 a 0,344/0,326 ms. Anche il percorso I/O cambia. Non si può attribuire l’intero divario al solo scheduler.

La rilettura dei contatori costa in mediana 3 µs nel guest. Gli intervalli complessivi misurati sono 205 e 170 µs, inclusi clock ed eventuali IRQ. Le uscite dal core del produttore sull’intero check passano da 289/257 a 371/376. Il costo dei cambi, degli effetti sulla memoria e dell’interferenza resta nel bilancio globale.

## Soglia, finestra e ripartenza

La qualificazione ARM926 storica 6.18.68 aveva trovato una relazione non monotona. A soglie 32, 4 e 1 si leggevano 1,10, 2,77 e 1,48 MiB/s, con p95 80,01, 60,01 e 60,56 ms. Lettore da 64 KiB con pausa di 2 ms e tempo della sola pread. Nel backport 6.12.119 confrontato con la sola contabilità corretta, MD04 migliorava banda del lettore del 173,7% e p95 del 29,7% con check più lungo del 5,9%. I profili fisici NFS avevano esito meno netto. Le [qualifiche precedenti](https://github.com/LoreXaI/Revival-OS/blob/c2d0cab/docs/evidence/v1.91-rc1/storage-concurrency-qualification.md) e il [confronto r4](https://github.com/LoreXaI/Revival-OS/blob/c2d0cab/docs/evidence/v1.91-rc1/storage-r4.md) motivano il controllo. Non sono repliche di queste misure.

Conferma nell’oggetto ARM `drivers/md/md.o` di RESUME. In `md_do_sync` a 0x105b8 l’incremento è 256 settori, 128 KiB. In `md_sync_may_continue` a 0x3c il ramo RAID1 usa 128 settori per unità, a 0x144 il ripiego è quattro, a 0x2a4–0x2b0 si moltiplica e si confronta con il pendente. Il valore effettivo è verificato a ogni DEC. La soglia D4 di 256 KiB abilita il rilevatore. Non limita la coda SATA.

Dati RESUME senza cessione. In tutti i 2.866 drenaggi delle tre nuove serie il primo richiamo del rilevatore avviene dopo due unità. Nella tabella, per gli zeri durante la lettura, la colonna centrale conta i controlli saltati fino alla prima valutazione effettiva, anche se la finestra supera l’ultima consegna. L’ultima riporta la distribuzione dei blocchi già ammessi a quella valutazione.

| Variante | Zeri | Salti | A 2 / 4 / 6 / 8 blocchi |
|---|---:|---:|---:|
| REF D4 | 81 | 83 | 0 / 79 / 2 / 0 |
| REF D2 | 61 | 0 | 61 / 0 / 0 / 0 |
| C4 D4 | 110 | 111 | 0 / 109 / 1 / 0 |
| C4 D2 | 105 | 0 | 105 / 0 / 0 / 0 |
| REF D4 frazionario | 84 | 87 | 0 / 81 / 3 / 0 |
| REF D2 frazionario | 43 | 0 | 43 / 0 / 0 / 0 |
| C4 D4 frazionario | 32 | 36 | 0 / 29 / 2 / 1 |
| C4 D2 frazionario | 30 | 0 | 30 / 0 / 0 / 0 |

In C4 nativo, fino a quella prima valutazione il lettore non consegna nulla in 95/110 casi D4 e 102/105 D2. La finestra D2 è più corta. A riporto frazionario i casi sono 27/31 e 30/30, escludendo una finestra D4 censurata. La cadenza si anticipa davvero. Il beneficio di servizio non segue automaticamente.

Anche la ripartenza progressiva a D2 per il solo primo controllo dopo la contesa anticipa la verifica. In RAMP senza cronologia, su C4 D4 nativo il p95 peggiora da 5,118/5,780 a 8,263/6,590 ms e il lettore passa da 193/195 a 237/213 ms. Con riporto SIM-08 a 78 MiB/s e rivalutazione immediata il p95 migliora nei due ordini ma al ritorno il lettore dura il 13,4% in più rispetto allo stesso profilo C4 senza intervento. Nessuna combinazione generale selezionata.

## Si può scegliere il destinatario con yield_to?

Sì, con una preferenza condizionata. In [Linux 6.12.119](https://github.com/gregkh/linux/blob/v6.12.119/kernel/sched/syscalls.c#L1441-L1532) il chiamante mantiene valido il task. Servono classe compatibile, destinatario eseguibile, fuori CPU e in coda. Sul singolo core il flag di preemption remota non evita la chiamata locale a schedule. [La classe fair](https://github.com/gregkh/linux/blob/v6.12.119/kernel/sched/fair.c#L9143-L9156) imposta il destinatario preferito e cede il turno. [La scelta](https://github.com/gregkh/linux/blob/v6.12.119/kernel/sched/fair.c#L5671-L5691) dipende ancora dall’eleggibilità. PICK_BUDDY attivo e NEXT_BUDDY spento riguardano fasi diverse.

TARGET usa soltanto C4 D4 libero, un unico submitter sincrono riconoscibile e un riferimento fino al termine della finestra. [Il BIO generico](https://github.com/gregkh/linux/blob/v6.12.119/include/linux/blk_types.h#L214-L270) non conserva un proprietario applicativo universale. Un riferimento valido può ormai riguardare un’altra attività. Non associare automaticamente un worker, un readahead condiviso o una pagina in cache a un utente. Il prototipo non gestisce più lettori, SMP o arbitraggi fra servizi.

Due ordini sommati a cronologia attiva. Le azioni 5–9 rileggono lo stato dopo l’eventuale cessione, senza modificare le basi. Il primo task è contato soltanto dentro l’azione. Gli ingressi complessivi del lettore includono quelli fra zero e ritorno di MD e fra fine azione e successiva chiamata.

| Azione | Zeri nel lettore | Cambi durante l’azione, occasioni | Lettore primo | Ingresso prima del riempimento | Consegna prima del riempimento |
|---|---:|---:|---:|---:|---:|
| 0 prosecuzione | 107 | 0 | — | 15 | 13 |
| 5 sola rilettura | 105 | 0 | 0 | 13 | 13 |
| 6 cond_resched | 105 | 0 | 0 | 11 | 9 |
| 7 schedule | 108 | 0 | 0 | 14 | 14 |
| 8 yield se non soli | 93 | 52 | 51 | 61 | 55 |
| 9 yield_to | 97 | 60 | 53 | 70 | 66 |

La chiamata mirata restituisce successo 96 volte. Nei 97 episodi il lettore entra per primo 53 volte, 7 volte entra un altro task e 37 volte non avviene alcun cambio. Al ritorno dall’attesa 95 volte il lettore risulta pronto, due volte è bloccato con una nuova lettura pendente. In assenza di cronologia il p95 passa da 6,03/6,42 a 3,02/3,80 ms, ma nell’ordine inverso la durata complessiva cresce del 6,2%. Il confronto con yield condizionato non dimostra un vantaggio sufficiente a giustificare la gestione dell’identità.

Il [conteggio dei task](https://github.com/gregkh/linux/blob/v6.12.119/kernel/sched/core.c#L5398-L5402) vede sempre compagnia nelle azioni 5–9, anche contando le occasioni residue. È un segnale saturo. Nel solo punto subito dopo il drenaggio non è emersa una richiesta di rischedulazione nelle finestre del lettore C4 nativo TARGET. Il controllo esistente in altri punti invece funziona. Nelle 68 fasi con cronologia dei nuovi kernel, le due chiamate preesistenti di cond_resched hanno registrato un’uscita dal core rispettivamente in 1.340/34.816 e 1.083/34.826 occasioni. Il ritorno della funzione e il vero cambio di task sono contatori distinti.

**Limite progettuale.** Il kernel sconsiglia espressamente yield. Un normale schedule può riselezionare chi lo chiama. La cessione fair può rinunciare al servizio virtuale residuo. In laboratorio la cessione è singola e facoltativa. Nessuna correttezza o garanzia di progresso dipende dal suo successo. Non viene rallentato raid1d, che gestisce anche lavoro già impegnato e altri percorsi.

## Quali controlli erano stati fissati nella v6?

1. Mantenere C4 libero come controllo competitivo. Confrontare R con un’azione locale sul solo lavoro futuro. Richiedere p95 e tempo del lettore entro +5%, velocità di verifica almeno al 95% di C4 e mantenimento del risparmio CPU rispetto a REF. Verificare anche il massimo, l’assenza di fame e l’eventuale debito accumulato a dose e orizzonte comuni. Prima di scegliere, alternare letture continue e intermittenti, più lettori, cache, storage e check completamente isolato. Distinguere il costo per decisione dai cambi di contesto indotti.
2. Se il ritardo segue endio, verificare nel solo laboratorio se una granularità più breve del lettore fair tramite sched_setattr già disponibile produce lo stesso effetto. Se il ritardo precede endio, studiare un limite transitorio alle nuove ammissioni per singola sync_request con recupero sui completamenti. La 0009 non è quel limite. [BFQ](https://github.com/gregkh/linux/blob/v6.12.119/block/bfq-iosched.c#L6597-L6675) e [mClock](https://www.usenix.org/legacy/event/osdi10/tech/full_papers/osdi10_proceedings.pdf) suggeriscono di distinguere lavoro aggiuntivo, quota minima e capacità libera. Nessuna nuova politica SCHED-01.
3. Per A e B la previsione aggiuntiva è direzionale. In caso di regressione sotto letture dirette, cercare prima il lettore pronto con I/O già concluso quando MD torna sul core. Se prevale invece attesa prima del completamento, cade la spiegazione principale del guest. I soli bordi della 96 non risolvono questo ordine. S5/S7 richiedono identità e copertura dei due percorsi e l’estremo del BIO ordinario. La prova SMB da RAM non vede la stessa domanda della 0009. Nessuna nuova acquisizione richiesta ora.

## Dopo endio chi deve ancora lavorare?

**v8 · Linux 6.12.119-opt01, C4, ARM926 UP, PREEMPT_NONE a 100 Hz, RAID1 sintetico.** Il punto di confronto è C4 con R. La soglia ordinaria della 0009 rimane quattro blocchi da 64 KiB. La finestra dei nuovi tentativi inizia solo al ritorno dal drenaggio per contesa. Nessuna modifica di mq-deadline, della candidata o del firmware diagnostico.

### La domanda può sparire dai contatori prima di essere soddisfatta?

Nelle due fasi RAMP native C4 D4 con cronologia, 98 dei 103 passaggi a zero durante la lettura seguono il completamento software osservato e precedono il ritorno di read. Sono 68 letture distinte. Due passaggi riguardano la lettura finale, per cui non ci sarà una richiesta successiva. Le 67 letture con successore consentono di ricostruire il tempo fino alla nuova presentazione.

| Componente | Somma su 67 intervalli | Quota |
|---|---:|---:|
| Fine BIO → ritorno read | 143,575 ms | 57,06% |
| Ritorno read → verifica dei dati completata | 58,768 ms | 23,35% |
| Verifica → successivo submit | 49,295 ms | 19,59% |

Il totale è 251,638 ms. La mediana è 3,542 ms e il p95 7,728 ms. Il campionamento ai drenaggi favorisce gli intervalli più lunghi. Sui 126 intervalli disponibili fra operazioni consecutive, anche senza attraversamento di zero, il primo tratto pesa il 50,90%. Include tempi di risveglio, coda e lavoro ancora necessario, non è una misura pura della contesa CPU. La verifica del contenuto dipende dal programma di laboratorio.

[Iyer e Druschel, SOSP 2001](https://cgi.cse.unsw.edu.au/~cs3231/09s1/lectures/p117-iyer.pdf) descrivono l'assenza apparente di domanda fra due operazioni sincrone. La corrispondenza è nel rischio di decidere troppo presto. Il loro scheduler poteva lasciare brevemente inattivo il disco per evitare un riposizionamento. Qui è MD a poter rinviare la prossima ammissione. Il guest non dimostra un costo di seek del Kirkwood. Stimare il tempo di riflessione su tutta la pausa comporta un rischio di retroazione. Più MD tiene fuori il lettore, più il lettore sembra lento. Se si autorizza allora più manutenzione, si può amplificare il ritardo.

Distinguere anche un difetto di contabilizzazione. Nella [discussione MD di aprile 2025](https://lkml.iu.edu/2504.1/02617.html) e nella [revisione successiva](https://lists.openwall.net/linux-kernel/2025/04/18/37) il lavoro di sincronizzazione emesso e quello completato possono nascondere I/O ordinario ancora presente. La [correzione del rilevatore](https://github.com/torvalds/linux/commit/e5797ae7033f) e la [soglia di profondità](https://github.com/torvalds/linux/commit/03720d82d730) non garantiscono che il consumatore abbia già ottenuto il core.

### È possibile distinguere risveglio e ripresa senza conoscere il PID?

Il produttore MD ordinario non dispone di una risposta specifica per una lettura. Il contatore di task eseguibili non indica quale abbia ottenuto il core. I cambi volontari e involontari sono conteggiati sul task uscente. Neppure l'esito di una cessione dimostra che la lettura sia progredita.

Nel percorso sincrono ext4 O_DIRECT si può ottenere un riscontro più forte con due punti locali. [iomap_dio_done](https://github.com/gregkh/linux/blob/v6.12.119/fs/iomap/direct-io.c#L169-L183) dispone già del waiter. La variante 17 alimenta un contatore quando il completamento di una lettura sincrona di md0 è eseguito in un altro contesto, prima che il riferimento sia cancellato e prima di [blk_wake_io_task](https://github.com/gregkh/linux/blob/v6.12.119/include/linux/blkdev.h#L1581-L1595). Il lettore sottrae l'unità quando supera [la propria attesa](https://github.com/gregkh/linux/blob/v6.12.119/fs/iomap/direct-io.c#L730-L761). Non si conserva un task né si richiedono schedstats. La scelta di cedere dipende solo dal saldo positivo. Non attende il suo azzeramento.

L'uscita dall'attesa prova che il codice del consumatore è proseguito. Il saldo positivo non dimostra da solo che il lettore non sia mai stato selezionato. Il completamento può precedere il sonno effettivo, il lettore può essere tornato sul core in precedenza, la lettura può concludersi nel chiamante. Il controllo indipendente allinea submit, fine software dell'ultimo BIO osservato, risveglio, selezione del lettore, uscita dall'attesa, ritorno read e nuova domanda. L'osservatore riconosce il singolo lettore di laboratorio per nome. La politica non usa questa informazione. Il punto di selezione dello scheduler precede l'effettivo trasferimento del controllo.

Su 768 letture con cronologia della seconda immagine ci sono 756 coppie di ingresso e uscita bilanciate, in tutte risveglio e selezione del lettore nell'ordine previsto. Per 12 manca la coppia e non si assume che il lettore dormisse. Nella variante 17 il saldo risulta positivo in 79/98 decisioni durante la lettura. In 16 di quelle 79 il lettore, dopo il risveglio, era già stato selezionato ed era di nuovo uscito dal core prima della decisione. Nessuna parità temporale con gli estremi in quei confronti. Si può evitare la stima per riconoscere quel tratto dell'attesa. Prevedere la domanda successiva resta un problema diverso.

Il segnale richiede strumentazione aggiuntiva in iomap, un flag per richiesta e due aggiornamenti atomici nei casi coperti. Si applica al solo md0 sintetico UP. Non va generalizzato a SMP, cache, readahead condiviso, I/O asincrono o ai worker di rete. A più lettori il saldo aggregato non identifica un beneficiario. Il percorso a costo minore resta verificare un progresso già contabilizzato se il risultato applicativo è equivalente.

### Quanto conviene recuperare da BFQ?

| Meccanismo in Linux 6.12.119 | Principio sottoposto a prova |
|---|---|
| [Tempo di riflessione](https://github.com/gregkh/linux/blob/v6.12.119/block/bfq-iosched.c#L5904-L5992) | BFQ limita l'intervallo a due volte slice_idle e attenua storia e peso dei campioni con fattore 7/8. Distingue code sincrone e riferimenti attivi. Una media MD di settori aggregati non ha la stessa identità |
| [Ripristino del limite e intensità](https://github.com/gregkh/linux/blob/v6.12.119/block/bfq-iosched.c#L1994-L2079) | Il credito iniziale di BFQ può essere zero o uno in base al comportamento e alla dipendenza dal risvegliante. In MD si ammette sempre almeno un blocco, anche senza una prossima lettura |
| [Iniezione](https://github.com/gregkh/linux/blob/v6.12.119/block/bfq-iosched.c#L4664-L4751) e [correzione](https://github.com/gregkh/linux/blob/v6.12.119/block/bfq-iosched.c#L6597-L6652) | BFQ confronta il tempo di servizio con quello senza iniezione e corregge il limite. Qui si prova una variazione di un blocco entro 1–4, soglia 1,5 volte il minimo storico osservato. Manca il riferimento indipendente a interferenza zero |

La variante adattiva campiona i drenaggi, dividendo il tempo trascorso per le unità complete da 128 KiB di progresso ordinario. La saturazione a circa 16,78 ms e il peso 1/8 sono ipotesi di laboratorio. Un intervallo senza progresso non aggiorna la media. Nelle finestre miste si sommano letture e scritture. Il limite cambia il primo controllo della nuova ammissione. Se il lavoro pendente lo raggiunge, si scarica il plug e si attende la discesa del proprio carico, con uscita per interruzione. Nessuna attesa di una nuova domanda. La cessione di R resta singola e condizionata. [Le avvertenze del kernel](https://github.com/gregkh/linux/blob/v6.12.119/kernel/sched/syscalls.c#L1441-L1468) escludono qualsiasi dipendenza di correttezza da yield.

Sul codice ARM del guest la nuova stima comporta una lettura del clock, letture dei contatori e una divisione senza segno a 32 bit quando il denominatore è positivo. Nel ramo di aggiornamento di md_do_sync compaiono ktime_get e __aeabi_uidiv. La media e il confronto usano scorrimenti e operazioni intere. Nessuna nuova divisione a 64 bit. Il costo in cicli sul Feroceon non è misurato.

### Confronto applicativo e decisione

**Chiudiamo la ricerca sulle varianti di ammissione con C4 + R finalista per le letture continue.** Nelle due serie senza cronologia R riduce il p95 rispetto a C4 libero in tutti e quattro i confronti. Nessun'altra variante migliora il p95 di R di almeno il 5% nei due ordini della propria serie. Il criterio originario rispetto a C4 richiede anche durata del lettore entro +5%, velocità di check almeno al 95% e veto se i tick aumentano oltre il 5% in entrambi gli ordini. La stessa griglia applicata a R è una selezione successiva. Le due serie usano kernel diversi e condividono controlli al loro interno.

| Serie e trattamento | p95 ms | Massimo ms | Lettore MiB/s | RAID MiB/s | Totale ms | Tick occupati |
|---|---:|---:|---:|---:|---:|---:|
| Credito · C4 | 6,25 / 5,68 | 9,68 / 9,47 | 41,04 / 35,11 | 171,26 / 157,67 | 373 / 406 | 36 / 39 |
| Credito · R | **3,48 / 2,96** | 6,72 / 8,62 | 48,72 / 50,30 | 162,71 / 160,56 | 393 / 398 | 36 / 37 |
| Credito · 2 blocchi | 4,59 / 4,73 | 7,66 / 9,25 | 39,34 / 39,56 | 166,50 / 154,05 | 384 / 415 | 35 / 37 |
| Adattiva · C4 | 4,09 / 4,87 | 15,21 / 9,76 | 41,57 / 41,37 | 163,98 / 164,33 | 390 / 389 | 34 / 37 |
| Adattiva · R | **3,17 / 3,77** | 10,96 / 10,90 | 48,14 / 46,01 | 158,70 / 163,25 | 403 / 392 | 38 / 35 |
| Adattiva · 1 poi 2 | 6,01 / 5,69 | 9,68 / 8,31 | 37,01 / 37,14 | 156,23 / 156,78 | 409 / 408 | 36 / 39 |
| Adattiva · media mobile | 4,59 / 5,59 | 8,77 / 12,19 | 41,00 / 37,24 | 162,26 / 163,06 | 394 / 392 | 36 / 36 |
| Adattiva · R e media mobile | 3,24 / 3,37 | 10,80 / 11,03 | 47,24 / 48,28 | 159,06 / 158,96 | 402 / 402 | 37 / 34 |
| Adattiva · segnale DIO | 5,16 / 4,92 | 8,70 / 10,09 | 43,83 / 45,99 | 154,15 / 163,30 | 415 / 392 | 35 / 36 |

La sola quota di due blocchi supera la selezione rispetto a C4 nella prima serie, ma il lettore perde banda rispetto a R. Con cronologia la quota adattiva raggiunge quattro blocchi in 101/108 decisioni da sola e 109/115 con R. Il poco tempo passato a credito ridotto limita la capacità di correggere la contesa. R più media risparmia un tick rispetto a R nei due ordini senza cronologia. La differenza è di una sola unità contabile e non si accompagna a un vantaggio stabile del p95. Con R il costo globale a dose uguale nella seconda serie è 5,94 / 5,47 ms per MiB logico RAID, rispetto a 5,32 / 5,79 di C4. Non è isolabile il costo proprio del regolatore.

**Con cronologia nella serie adattiva**, il p95 fine BIO → ritorno read passa da 3,142 / 3,487 ms con C4 a 1,850 / 1,893 con R. Le consegne osservate tra zero e la successiva richiesta MD salgono da 13/110 a 58/116. Con il segnale DIO sono 46/98. I denominatori cambiano con l'esperimento. Separare le cronologie dalle prestazioni senza registrazione.

### Dove si perde il vantaggio?

Il carico MIX usa il vero percorso ext4 su dispositivi sintetici, con mq-deadline verificato su sdb. Ciascun flusso ha osservato il check attivo a tutte le 64 consegne. I dati sono confrontati integralmente. P95 del lettore principale in ms nei due ordini.

| Domanda | C4 | R | Media mobile | R e media | Segnale DIO |
|---|---:|---:|---:|---:|---:|
| Intermittente | 9,59 / 10,28 | 11,34 / 12,35 | 11,50 / 8,40 | 11,46 / 11,77 | 11,08 / 11,81 |
| Secondo lettore inverso | 6,82 / 6,64 | 5,81 / 5,47 | 6,53 / 7,24 | 5,58 / 5,58 | 5,54 / 5,49 |
| Scrittore con fsync | 7,12 / 5,15 | 6,54 / 6,54 | 5,41 / 6,35 | 7,02 / 6,01 | 4,97 / 5,87 |
| Lettore con slice breve | 5,76 / 4,62 | 3,11 / 3,27 | 3,81 / 5,89 | 4,42 / 3,92 | 3,98 / 4,35 |

* Intermittente, con R il lettore sale da 29,32 / 31,15 a 33,80 / 33,79 MiB/s. Il p95 completo peggiora. In tutte e quattro le finestre C4 e R i quattro intervalli più lunghi includono la pausa richiesta dal programma. Togliendo a posteriori i sette intervalli con pausa, il p95 scende da 6,65 / 4,92 a 4,39 / 4,69 ms. È una sensibilità, non una sostituzione del risultato.
* Due lettori, R più media riduce il tempo totale rispetto a R da 495 / 503 a 464 / 471 ms e il p95 del secondo lettore da 5,91 / 5,55 a 5,55 / 5,46 ms. Sul primo il p95 cambia segno fra gli ordini. Risultato circoscritto.
* Con scrittore, la media da sola supera R sui p95 di entrambi i flussi e sul tempo totale. I tick passano da 48 / 41 a 44 / 45. La variante DIO migliora il primo lettore rispetto a R, ma il p95 dello scrittore peggiora da 10,67 / 10,23 a 10,85 / 12,22 ms.
* Senza lettori né scrittori applicativi il check dura 285 / 325 ms con C4 e 325 / 326 con R. Sono presenti scritture di servizio del filesystem. Senza cronologia manca il conteggio delle attivazioni. Non è dimostrato un costo nullo a riposo.

La [discussione EEVDF di agosto 2024](https://lkml.iu.edu/2408.2/02019.html) documenta anche l'aumento dei cambi di contesto del carico con slice lunga. In MIX il controllo richiede una slice locale al lettore e ne verifica la lettura da 700 a 250 µs. Non forza preemption in ogni punto di PREEMPT_NONE. Non si può attribuire l'effetto alla sola slice confrontando due programmi di misura diversi.

### Quale limite resta prima del ferro?

[Netlink](https://github.com/gregkh/linux/blob/v6.12.119/net/netlink/af_netlink.c#L1549-L1553) offre una cessione condizionata dopo consegna quando può bloccare. [JFS](https://github.com/gregkh/linux/blob/v6.12.119/fs/jfs/jfs_txnmgr.c#L2650-L2663) e [UBI](https://github.com/gregkh/linux/blob/v6.12.119/drivers/mtd/ubi/wl.c#L1389-L1400) riprovano in percorsi differenti. Il precedente non garantisce il destinatario. [yield_task_fair](https://github.com/gregkh/linux/blob/v6.12.119/kernel/sched/fair.c#L9103-L9140) può rinunciare al tempo virtuale residuo per un'entità eleggibile. Non esiste un trasferimento nominativo della quota. Nel guest R è confinata ad ACTION_CHECK RAID1 sano, due membri senza bitmap, fuori dalla sezione RCU, una sola volta per drenaggio. Il ritorno non verifica chi abbia eseguito. La configurazione H3 e6f1dd08 usa md-mod.ko e raid1.ko distinti. Prima della prova sul ferro occorre qualificare anche il componente comune MD, controllare la politica effettiva del produttore e verificare i casi limite. La v10 qui sotto copre nel guest la cessione inefficace e il concorrente estraneo sempre pronto.

La selezione delle alternative termina qui. Conservare C4 libero per isolare il beneficio computazionale e come possibile scelta finale. Le precedenti [prove di SMB e NFS](raid1-opt-01.md) verificano integrità con i moduli di confronto, senza dimostrare un beneficio di R. Sul Feroceon separare 96 originale, C4, C4 + R sullo stesso volume e a domanda verificata. Usare prima una lettura effettiva da storage e un secondo servizio, poi la sorgente RAM come controllo. Una richiesta servita dalla cache può non attivare il rilevatore. Misurare classe del produttore, decisioni e destinatari, tempo sul core e alle consegne, settori a pari tempo e durata a pari dose. Una perdita sistematica sul secondo servizio, stallo o regressione dei massimi impone riesame anche se migliora il p95. Nessuna promozione o accesso al banco.

### Riprodurre il supplemento v8

Sei avvii nuovi, due per serie. Le 28 fasi di credito e le 24 adattive alternano cronologia accesa e spenta. Le 60 miste lavorano senza cronologia. Le serie usano ordini inversi e check a dose uguale di 130.944 settori logici. Il controllo separato di scrittura con annullamento è ripetuto a fine MIX. Nessun nuovo profilo fisico.

[Codice e protocollo](https://github.com/LoreXaI/Revival-OS/tree/1b2a05cc25447a76fc68fc9927ff4498ce59c9c6/tools/raid1-opt-01/guest/pacing/resume/idle) · [Campioni](evidence/raid1-opt-01/v8/samples.json) · [Confronti](evidence/raid1-opt-01/v8/summary.json) · [Manifesto](evidence/raid1-opt-01/v8/manifest.json) · [Impronte](evidence/raid1-opt-01/v8/SHA256SUMS.txt)

```sh
E=wiki/docs/testing/evidence/raid1-opt-01/v8
(cd "$E" && sha256sum -c SHA256SUMS.txt)
python3 -B tools/raid1-opt-01/guest/pacing/resume/idle/report.py replay "$E/samples.json" | cmp - "$E/summary.json"
```

## Se il primo task è estraneo al lettore?

**Qualifica v10, solo guest.** R resta finalista per il lettore continuo. Conservare C4 libero. La nuova discriminante con scrittore non giustifica l'adozione del filtro di lettura. Non si dimostra un aumento generale di capacità né l'assenza di regressioni sotto carico misto.

Nel guest UP esteso un terzo processo ordinario esegue un ciclo di calcolo durante tutte le fasi. È un antagonista, senza volume utile attribuibile. Si verifica l'ordine degli ingressi sul core, non la capacità applicativa con questi soli dati. Su due ordini con cronologia, 30 decisioni di cessione in 83 drenaggi durante il lettore.

| Primo esito dopo la decisione | Occasioni | Almeno una consegna verificata prima della successiva chiamata MD |
|---|---:|---:|
| Lettore | 13 | 13 |
| Terzo task | 13 | 9 |
| Nessun cambio | 4 | 0 |

Il terzo può ricevere la CPU per primo e il lettore ottenere comunque servizio. Fra le 28 coppie successive di decisioni di cessione non si osserva una coppia senza avanzamento del lettore. Non è una garanzia contro starvation. Dalla decisione alla nuova ammissione passano in mediana 3,385 / 3,955 ms, massimo 10,779 / 12,105 ms. Comprendono lavoro altrui. Il controllo 18 esegue la rivalutazione e sopprime tutte le cessioni. Il check termina integro senza cambi nell'azione in 13 + 13 occasioni. Nelle sue due fasi strumentate le tracce coprono 63 e 62 submit su 64. Si esclude la ricostruzione per BIO in quelle due finestre. Nessuna interpolazione.

Confronto senza cronologia. CPU in ms per MiB logico di RAID, inclusi lettore e terzo task. Le ultime due colonne includono il residuo del check.

| Confronto | Lettore MiB/s | p95 ms | Massimo ms | CPU ms/MiB | RAID MiB/s | Totale ms |
|---|---:|---:|---:|---:|---:|---:|
| C4 | 31,59 / 30,22 | 11,88 / 11,69 | 17,49 / 19,79 | 8,92 / 9,07 | 112,62 / 111,70 | 568 / 572 |
| R senza cessione | 29,12 / 27,11 | 13,06 / 12,71 | 21,77 / 22,81 | 8,60 / 8,76 | 117,55 / 115,25 | 544 / 555 |
| R | 33,68 / 34,20 | 11,23 / 12,31 | 23,13 / 21,86 | 9,07 / 8,92 | 111,17 / 113,44 | 575 / 564 |

La banda del lettore aumenta rispetto a C4 nei due versi. Il p95 cambia segno e i massimi peggiorano entrambi. Due precedenti avvii sono conservati come serie esclusa third. [La scrittura del nome](https://github.com/gregkh/linux/blob/v6.12.119/fs/proc/base.c#L1706-L1731) aveva conservato il fine riga di echo, impedendo di distinguere l'antagonista dagli altri task. I due avvii validi peer usano printf e verificano l'identità in traccia.

## Perché il rendimento può invertirsi con uno scrittore?

**L'inversione esiste nella prima coppia. Non è universale.** Sui campioni MIX v8 il lavoro utile di due lettori da 8 MiB, diviso per la durata fino all'ultimo dei due, passa da 52,68 / 57,80 a 60,94 / 59,63 MiB/s. Con lettore e scrittore passa da 67,89 / 71,79 a 65,09 / 69,41. Se si include il check fino all'ultimo riscontro, i due lettori passano da 31,89 / 33,77 a 32,34 / 31,79 e la coppia mista da 31,22 / 31,73 a 29,49 / 31,68 MiB/s. Il numeratore resta sempre 16 MiB applicativi, con 63,9375 MiB di manutenzione obbligatoria. Il secondo caso comprende letture e scritture, non ha lo stesso costo del primo.

Tre controlli sui dati originali ridimensionano l'ipotesi di una produzione aggiuntiva di scritture.

* Lo scrittore usa O_DIRECT su file già allocato, offset inversi e fsync ogni otto operazioni. I dati utente possono evitare la page cache. Restano possibili [ripieghi di ext4](https://github.com/gregkh/linux/blob/v6.12.119/fs/ext4/file.c#L520-L635), metadati e [attese del journal](https://github.com/gregkh/linux/blob/v6.12.119/fs/ext4/fsync.c#L105-L200). Sui due membri insieme le scritture completate passano da 214 a 212 e da 212 a 212, i flush da 54 a 52 e da 52 a 52. Il volume scritto non cresce.
* All'andata finisce per ultimo lo scrittore. R riduce la somma degli otto intervalli inclusivi di fsync da 94,293 a 77,202 ms ma gli altri 56 salgono da 138,239 a 162,846 ms. Al ritorno avviene l'inverso e con R finisce per ultimo il lettore. Le due serie non localizzano il malus nella sola sincronizzazione. Gli intervalli includono preparazione, pwrite, attesa del core e controllo del passo precedente.
* A 278.272 settori letti, le letture completate sui membri aumentano di 30 e 60. Le fusioni diminuiscono esattamente di 30 e 60. La somma rimane 2.110. È un indizio di diversa aggregazione, senza attribuzione a singoli BIO. La ripartizione tra membri cambia soltanto all'andata.

### Prova del filtro locale

La 0009 somma [settori READ, WRITE e DISCARD](https://github.com/gregkh/linux/blob/v6.12.119/include/linux/part_stat.h#L46-L54) e controlla i due versi pendenti. Il selettore 19 aggiunge una sola condizione a monte di R. Serve una lettura ancora pendente oppure un avanzamento dei settori di lettura dall'ultimo drenaggio, al primo controllo dall'avvio. Conta il volume, inclusi metadati e altri servizi. I riferimenti della 0009 restano separati. Si usa il profilo UP a due membri del guest. Nessuna attesa, timer o identificazione utente aggiuntiva.

Due ordini speculari e tre selettori. Fsync ogni otto operazioni o solo dopo la sessantaquattresima. Due job verificati, con riscontro del check attivo a tutte le consegne. Le prime tre colonne misurano il rendimento fino all'ultimo job, le altre includono il residuo della manutenzione. Tutti i valori in MiB/s.

| Carico | C4 | R | Filtro 19 | C4 incl. check | R incl. check | 19 incl. check |
|---|---:|---:|---:|---:|---:|---:|
| Due lettori | 56,40 / 54,61 | 54,41 / 59,31 | 52,57 / 57,58 | 33,02 / 31,05 | 31,31 / 31,66 | 30,78 / 31,77 |
| Diretto, ogni 8 | 67,82 / 65,12 | 51,22 / 66,38 | 58,55 / 72,02 | 30,95 / 31,78 | 27,23 / 31,17 | 28,86 / 32,35 |
| Buffered, ogni 8 | 38,27 / 43,43 | 42,19 / 43,14 | 38,23 / 40,64 | 24,50 / 27,56 | 26,89 / 26,36 | 25,89 / 26,85 |
| Diretto, finale | 66,21 / 63,33 | 63,76 / 69,28 | 63,83 / 71,56 | 31,19 / 30,44 | 31,26 / 31,38 | 31,89 / 32,13 |
| Buffered, finale | 38,54 / 35,71 | 44,66 / 36,78 | 39,68 / 46,96 | 29,94 / 29,14 | 29,53 / 28,14 | 29,37 / 30,01 |

Con scrittore diretto e fsync ogni otto, il filtro migliora il rendimento applicativo rispetto a R del 14,3% e dell'8,5%. Il tempo totale passa da 587,51 / 513,38 a 554,48 / 494,60 ms. I tick occupati restano 43 all'andata e scendono da 46 a 44 al ritorno. Le cessioni passano da 13 / 3 a 4 / 3. Al ritorno il guadagno avviene a conteggio invariato. Il p95 dello scrittore passa da 12,35 / 8,57 a 13,76 / 8,60 ms. Con due lettori la perdita di banda rispetto a R è entro il 5% in entrambi gli ordini ma il p95 del secondo lettore peggiora da 6,96 / 5,67 a 7,15 / 6,28 ms. Con scrittore buffered ogni otto si perde il 9,38% e il 5,80% rispetto a R. Con sincronizzazione solo finale la scrittura diretta guadagna lo 0,11% e il 3,28% mentre la buffered oscilla fra −11,15% e +27,68%.

Nella finestra peggiore di R la dodicesima lettura da 44,524 ms è interamente compresa nell'ottava operazione dello scrittore da 54,742 ms, inclusiva della prima fsync. Il ritardo è condiviso. Non sommare le due attese. R qui completa **meno** letture sui membri rispetto a C4, 582 contro 646 con 64 fusioni in più. La minore aggregazione del primo lotto non è necessaria alla regressione. Il residuo oltre i due job scende da 281,04 a 275,16 ms. Il ritardo precede la coda finale. Al ritorno il residuo cresce da 257,70 a 272,33 ms, invertendo il piccolo vantaggio dei due job. Nessuna misura separa esattamente tempi del journal, attese dei dispositivi, ritardi del guest e attese delle barriere.

### Un limite del guest e una proposta più piccola

Il volume da 130.944 settori è interamente entro una [regione di 131.072 settori](https://github.com/gregkh/linux/blob/v6.12.119/drivers/md/raid1.h#L9-L26). [Scritture e sincronizzazione](https://github.com/gregkh/linux/blob/v6.12.119/drivers/md/raid1.c#L970-L1147) si incontrano quindi sempre sullo stesso indice di barriera. Le letture possono normalmente proseguire durante il check, salvo congelamento. È una dipendenza diversa dal flush del dispositivo o dall'attesa di commit. Il rilievo non quantifica il tempo perso. Sul Feroceon la coincidenza dipenderà dalla posizione degli extent, dall'avanzamento del check e dall'[hash dell'indice](https://github.com/gregkh/linux/blob/v6.12.119/drivers/md/raid1.h#L212-L216). Le precedenti [correzioni MD](https://lkml.iu.edu/2504.1/08311.html) non spiegano da sole l'esito.

La controproposta indipendente è cedere **solo quando la domanda è apparentemente sparita**. Nella codifica attuale significa `bits == 0` dopo contesa e drenaggio. Senza progresso misurato, senza I/O ordinario pendente e senza progresso di altre partizioni, si offre una sola occasione. In presenza di lavoro pendente la prossima barriera potrebbe già far attendere MD. La presenza di I/O pendente sul volume non implica però una barriera contesa nella stessa regione. Il replay dei valori E31 di RAMP v6 dà 27 zeri e 31 valori uno in ciascun ordine. Si conservano le 54 scelte su 116, solo a traccia fissata. Nel misto non sono disponibili le maschere per ogni decisione. Nella finestra peggiore di R, su 30 drenaggi solo 4 rilevano WRITE in corso e 13 richiedono la cessione. Inibire la cessione per WRITE in corso eliminerebbe al massimo quattro occasioni su quella traccia. Non abbiamo misurato il rendimento di `bits == 0`.

**Decisione.** Non cambiare R. Il controesempio sconsiglia una politica generale basata sulla direzione del traffico. L'eventuale discriminante successiva è ripetere su volume più grande, stessa dose, con scritture in una regione di barriera uguale o distinta verificata dagli extent. Servono tempi del gate, delle attese RAID1 e della sincronizzazione applicativa. La [finestra fisica con GET da RAM sulla 96](raid1-opt-01.md) resta descrittiva, senza prova del comportamento di R. Prima di ogni eventuale uso fisico servono perimetro del check sano, annullamenti e controlli degli altri percorsi del modulo comune. Il guest usa MD integrato, H3 usa moduli distinti. Nessun aggiornamento fisico è incluso.

### Riprodurre la verifica v10

Quattro avvii per il terzo processo, due dei quali esclusi per il nome, e due avvii per lo scrittore. Conservate 24 e 30 fasi rispettivamente. Le controverifiche separano ispezione documentale, riduzione dei due ordini dalle console e ipotesi alternativa. Le misure sono esplorative, a ordini speculari ma con storia di cache e journal e perturbazioni diverse. I dati già pubblicati v6 e v8 non sono repliche indipendenti.

[Codice e dizionario](https://github.com/LoreXaI/Revival-OS/tree/8b26d129ca1df3380c9e3ac49813f2a33c34e1a5/tools/raid1-opt-01/guest/pacing/resume/idle/validate) · [Terzo task](evidence/raid1-opt-01/v10/samples.json) · [Cessioni](evidence/raid1-opt-01/v10/summary.json) · [Scrittore](evidence/raid1-opt-01/v10/writers.json) · [Bilanci](evidence/raid1-opt-01/v10/writer-results.json) · [Manifesto](evidence/raid1-opt-01/v10/manifest.json) · [Impronte](evidence/raid1-opt-01/v10/SHA256SUMS.txt)

```sh
E=wiki/docs/testing/evidence/raid1-opt-01/v10
I=tools/raid1-opt-01/guest/pacing/resume/idle/validate
(cd "$E" && sha256sum -c SHA256SUMS.txt)
python3 -B "$I/review.py" replay "$E/samples.json" | cmp - "$E/summary.json"
python3 -B "$I/write/analyze.py" replay "$E/writers.json" | cmp - "$E/writer-results.json"
```

## Riproduzione della v6

Dieci nuovi avvii, 108 fasi e 6.912 intervalli verificati. Si riutilizzano a parte quattro avvii e 48 fasi GRID. I dati pubblici includono le osservazioni ridotte e l’ordine degli eventi. I confronti fra sonde attive e spente descrivono anche perturbazioni del metodo. Per ricalcolare la corrispondenza dei timestamp occorrono le console private. La ricostruzione copre callback e ingressi software, senza osservazione dei tempi fisici SATA.

[Protocollo, sorgenti e dizionario](https://github.com/LoreXaI/Revival-OS/tree/a9fc5b8511c605bb64f7ede8a200fd4e938fe2ea/tools/raid1-opt-01/guest/pacing/resume) · [Misure](evidence/raid1-opt-01/v6/samples.json) · [Confronti](evidence/raid1-opt-01/v6/summary.json) · [Manifesto](evidence/raid1-opt-01/v6/manifest.json) · [Impronte](evidence/raid1-opt-01/v6/SHA256SUMS.txt)

```sh
E=wiki/docs/testing/evidence/raid1-opt-01/v6
(cd "$E" && sha256sum -c SHA256SUMS.txt)
python3 -B tools/raid1-opt-01/guest/pacing/resume/publish.py replay "$E/samples.json" | cmp - "$E/summary.json"
```
