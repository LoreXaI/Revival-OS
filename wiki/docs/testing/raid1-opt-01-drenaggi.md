# Chi ottiene il core quando RAID1 si svuota?

**La soluzione da replicare nel laboratorio è C4 con soglia 4 e una sola opportunità di cessione dopo contesa.** Nel guest ARM926 il lettore termina prima e il p95 migliora in entrambi gli ordini. La variante sposta parte del check oltre la fine della lettura. Una replica strumentata perde il 5,51% di velocità RAID rispetto a C4 libero. Il massimo peggiora in una replica senza cronologia. Conserviamo il riferimento ordinario.

Esperimento RAID1-OPT-01, Linux 6.12.119, singolo core PREEMPT_NONE a 100 Hz, RAID1 sintetico sano. [Qualificazione e prove precedenti](raid1-opt-01.md) · [Indice](index.md). Nessuna modifica alla 96, alla diagnostica di A o al banco. Il vantaggio superiore a cinque volte misurato nel microbenchmark riguarda il solo confronto delle pagine. I tempi seguenti appartengono a QEMU.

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

## Come discriminare una soluzione più semplice?

1. Mantenere C4 libero come controllo competitivo. Confrontare R con un’azione locale sul solo lavoro futuro. Richiedere p95 e tempo del lettore entro +5%, velocità di verifica almeno al 95% di C4 e mantenimento del risparmio CPU rispetto a REF. Verificare anche il massimo, l’assenza di fame e l’eventuale debito accumulato a dose e orizzonte comuni. Prima di scegliere, alternare letture continue e intermittenti, più lettori, cache, storage e check completamente isolato. Distinguere il costo per decisione dai cambi di contesto indotti.
2. Se il ritardo segue endio, verificare nel solo laboratorio se una granularità più breve del lettore fair tramite sched_setattr già disponibile produce lo stesso effetto. Se il ritardo precede endio, studiare un limite transitorio alle nuove ammissioni per singola sync_request con recupero sui completamenti. La 0009 non è quel limite. [BFQ](https://github.com/gregkh/linux/blob/v6.12.119/block/bfq-iosched.c#L6597-L6675) e [mClock](https://www.usenix.org/legacy/event/osdi10/tech/full_papers/osdi10_proceedings.pdf) suggeriscono di distinguere lavoro aggiuntivo, quota minima e capacità libera. Nessuna nuova politica SCHED-01.
3. Per A e B la previsione aggiuntiva è direzionale. In caso di regressione sotto letture dirette, cercare prima il lettore pronto con I/O già concluso quando MD torna sul core. Se prevale invece attesa prima del completamento, cade la spiegazione principale del guest. I soli bordi della 96 non risolvono questo ordine. S5/S7 richiedono identità e copertura dei due percorsi e l’estremo del BIO ordinario. La prova SMB da RAM non vede la stessa domanda della 0009. Nessuna nuova acquisizione richiesta ora.

## Riproduzione

Dieci nuovi avvii, 108 fasi e 6.912 intervalli verificati. Si riutilizzano a parte quattro avvii e 48 fasi GRID. I dati pubblici includono le osservazioni ridotte e l’ordine degli eventi. I confronti fra sonde attive e spente descrivono anche perturbazioni del metodo. Per ricalcolare la corrispondenza dei timestamp occorrono le console private. La ricostruzione copre callback e ingressi software, senza osservazione dei tempi fisici SATA.

[Protocollo, sorgenti e dizionario](https://github.com/LoreXaI/Revival-OS/tree/a9fc5b8511c605bb64f7ede8a200fd4e938fe2ea/tools/raid1-opt-01/guest/pacing/resume) · [Misure](evidence/raid1-opt-01/v6/samples.json) · [Confronti](evidence/raid1-opt-01/v6/summary.json) · [Manifesto](evidence/raid1-opt-01/v6/manifest.json) · [Impronte](evidence/raid1-opt-01/v6/SHA256SUMS.txt)

```sh
E=wiki/docs/testing/evidence/raid1-opt-01/v6
(cd "$E" && sha256sum -c SHA256SUMS.txt)
python3 -B tools/raid1-opt-01/guest/pacing/resume/publish.py replay "$E/samples.json" | cmp - "$E/summary.json"
```
