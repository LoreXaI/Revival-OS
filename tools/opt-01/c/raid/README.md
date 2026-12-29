# OPT-01 · Conviene riusare le strutture del RAID1 ordinario?

**Rinviare entrambi i prototipi.** Su ARM926 i riusi riducono le chiamate agli allocatori. La CPU globale non migliora in modo ripetibile. La composizione 1.91 a8ee03e conserva LDMIA-U, 0008 e 0009. Nessuna modifica al blocco generale, ai vettori dati o alla geometria del check. Nessuna variante combinata.

## Cosa passa per gli allocatori?

Linux 6.12.119. In drivers/md/raid1.c, alloc_r1bio usa il pool di 256 elementi e r1bio_pool_alloc usa kzalloc. La 0011 riguarda il distinto r1buf_pool. In drivers/md/md.c, md_account_bio prende active_io e md_clone_bio prepara il clone amministrativo. Il completamento conserva bitmap, accounting, stato, bio_endio e rilascio del riferimento. Le richieste ai membri condividono bi_io_vec con la sorgente. In block/bio.c, bio_alloc_clone passa bi_opf al bioset, che ignora REQ_ALLOC_CACHE senza cache o se consuma la riserva. La lista IRQ rifornisce la lista locale esaurita da 16 elementi. Bio_put_percpu_cache restituisce direttamente in task, accoda in hardirq e libera in softirq. Il controllo sul totale usa > 256 prima dell’inserimento.

Le sonde misurano il tratto a regime dopo la preparazione. Ogni avvio totalizza 128 MiB utili, otto carichi da 8 MiB ripetuti in ordine inverso. La lettura diretta sequenziale a 128 KiB produce 8 richieste di r1bio, 8 cloni amministrativi e 8 di membro per MiB. A 4 KiB permutati le tre frequenze sono 256. Sulla scrittura diretta da 128 KiB si osservano 134, 134 e 268 eventi su 16 MiB inclusi i metadati. Nei due avvii di contesto le restituzioni osservate avvengono tutte in hardirq, 11.443 r1bio, 11.443 amministrativi e 15.770 BIO di membro per avvio. Il risultato dipende da SCSI emulato e dal guest uniprocessore.

| Prova separata, 128 MiB | Chiamate kzalloc r1bio | Callback slab amministrativo | Callback slab membri |
|---|---:|---:|---:|
| Nativa | 11.443 | 11.443 | 15.786 |
| OBJ | 176 | 11.443 | 15.786 |
| BIOCACHE | 11.443 | 0 | 16 |

I 16 eventi extra del bioset rispetto ai cloni visibili provengono dalle finestre di scrittura. Non si identificano con singoli cloni. Sono callback di pool, non conteggi di pagine fisiche. Nessun fallimento osservato. Le sonde per i flag sono separate dalle sonde sulle callback e dalle prove di prestazione. In p1 le parentesi del pool r1bio della lettura diretta a 128 KiB valgono circa 0,024 ms/MiB e quelle dei due cloni 0,038 ms/MiB al netto della parentesi vuota. A 4 KiB circa 0,85 e 1,29 ms/MiB. Tempi inclusivi del clock virtuale soggetti a interruzioni, talvolta negativi dopo sottrazione a bassa numerosità. Il costo eliminabile è solo una parte. Le parentesi escludono la copia della vista, le chiamate aggiuntive e gli aggiornamenti dei contatori.

## Quanto cambia a parità di dose?

| 128 MiB senza sonde, andata / ritorno | ms CPU globali/MiB | ms processo/MiB | MiB/s utili |
|---|---:|---:|---:|
| LDMIA-U | 25,63 / 28,83 | 32,23 / 32,19 | 24,77 / 24,97 |
| OBJ | 27,89 / 27,97 | 31,62 / 31,66 | 25,12 / 25,22 |
| BIOCACHE | 28,67 / 28,91 | 31,87 / 32,10 | 25,39 / 25,50 |

Una sola sequenza speculare su sei boot. Il profilo mescola dosi uguali di lettura e scrittura, senza equivalenza di costo. Il tempo del processo può superare i tick occupati, soprattutto a 4 KiB. La contabilità periodica a 100 Hz rende fragile la stima globale. In lettura diretta a 128 KiB il peggiore p95 per avvio vale 0,63/0,62 ms su REF, 0,59/0,74 su OBJ e 0,54/0,62 su BIOCACHE. Su OBJ il massimo al ritorno raggiunge 1,24 ms contro 1,00. Mancano evidenze di un risparmio globale stabile oltre la variabilità. Le scritture buffered includono fsync nel tempo totale, fuori dalle pause per chiamata. Accessi sparsi con permutazione coprima, senza imporre frammentazione fisica degli extent.

## Correttezza e limiti

- OBJ conserva al massimo un oggetto eccedente per array con cmpxchg e xchg. Azzera tutta la struttura e i due gruppi di slot prima del riuso. I percorsi di arresto e cambio della geometria scartano lo spare. Il ripiego usa il mempool nativo. La verifica di saturazione va riesaminata in relazione alla barriera smp_rmb di mempool_free prima di ogni trasferimento SMP. Nessuna prova di reshape o esaurimento della riserva.
- BIOCACHE abilita i due bioset e prepara una vista temporanea solo per lettura e scrittura RAID1. Il secondo clone eredita il flag. I due bioset sono comuni ad altri livelli e alloc_percpu può fallire alla creazione, senza ripiego equivalente. Incompatibile con una promozione circoscritta senza ulteriori modifiche. Nessuna conclusione per integrità a blocchi, inline encryption o percorsi di write-behind. Una riscrittura di bi_opf può far perdere il flag.
- Per ciascuna variante, cinque boot separati. EIO normale da blkdebug sul primo membro e rilettura dall’altro, metadata 1.2 con bitmap interna e 128 KiB a cavallo dei 64 MiB, 160 MiB occupati in tmpfs con circa 55 MiB disponibili e lettore/scrittore, mismatch 512 settori e coda 8, check e repair, annullo, degrado, ricostruzione e riassemblaggio. Attraversamento del confine verificato sui dati, senza contare i singoli split. Scritture durante annullo e trasferimenti cifrati SMB3.11 e NFSv3 da 8 MiB durante check con verifica byte. I servizi usano il guest di RAID1-OPT-02 in loopback. Il client SMB riporta 2594,9 e 2609,7 KiloBytes/sec contro 2579,3 nel precedente controllo LDMIA-U. Singoli riscontri di funzionalità, file già letto e possibile cache calda. Nessuna dimostrazione di vantaggio storage sul NAS. e2fsck e arresto verificati.
- Nessun test con guasto permanente, OOM, tutte le personalità o kernel di produzione. Riaprire se il profilo dei servizi reali dimostra un costo dominante a piccoli blocchi, con prova della riserva e avvio in carenza di memoria. Le sonde sono esclusivamente per il guest a core MD integrato, senza unload.

## Riproduzione

Usare python3 -B replay.py e python3 -B test_negative.py. data.json conserva impronte delle console e dosi, report.json le riduzioni. DOSE contiene sequenza, scrittura, direct, permutazione, operazioni, tick occupati, CPU processo, durata, coda finale, p95 e massimo in ns. OPT contiene indice 0–5 per acquisto/restituzione di oggetto, amministrativo e membro, totale, task, hardirq, altro, flag cache, ns lordi e vuoti, poi taglie 0, fino a 4/8/16/32/64/128 KiB e superiori. SLABS riporta tre allocatori e i relativi insuccessi. I delta escludono la preparazione dei file. Il filtro dei put copre il tratto sano, senza estensione alle eccezioni.

Per una nuova prova usare una copia pulita del kit in una cartella vuota con R radice del laboratorio sulla candidata indicata e G directory tools/raid1-opt-02/guest della revisione 11f62d7. Richiesti gli ingressi privati fissati da RAID1-OPT-01/02. Eseguire solo tramite nice -n 19 bash prepare.sh con R e G esportate. I programmi edge.c e io.c sono riservati esclusivamente al guest sintetico sacrificabile. Non eseguirli su host o NAS. La fixture usa dischi temporanei QEMU, root in sola lettura e rete disattivata. Il replay ordinario non compila e non accede ad alcun dispositivo.
