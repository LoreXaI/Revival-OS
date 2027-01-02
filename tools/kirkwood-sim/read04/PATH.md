# RAID1-READ-04 · Quando può partire la concessione successiva?

**Per una lettura locale allineata da 128 KiB il vincolo è il completamento del BIO ext4 che copre la fine del prefisso da 384 KiB.** Con un BIO unico da 512 KiB, il lettore attende di fatto tutta la concessione. Se ext4 emette BIO indipendenti, fino a 128 KiB della concessione precedente possono ancora essere in volo. Il plug, MD e il Marvell 7042 non impongono un drenaggio per finestra. Su H3 manca la cronologia necessaria a stabilire la profondità effettiva.

## Come riprodurre la verifica

Da `tools/kirkwood-sim` nel checkout del simulatore, con gli oggetti Git elencati in `read04/path.py` disponibili localmente, eseguire

```sh
python3 -B -m unittest read04.test_path
python3 -B -m read04.path /percorso/path.json
```

Il secondo comando estrae con `git show` i dati della candidata `96f90f57`, li confronta col lotto `57ddd1e9` e riusa l'archivio DIAG-V3 del simulatore `43c79e93` e la fixture `6b7ffb75`. Scrive un nuovo estratto o confronta quello già presente. Risultato SHA-256 `204c921d1e663d4e75ead1320222dc2dfe119879fb09e5aad438894c8c29bacd`, con percorsi e impronte degli ingressi in `source_sha256`. Le linee di seguito si riferiscono alla base Linux H3 6.12.119 prima della patch ordinaria, salvo dove specificato. Nessuna prova fisica nuova.

## Quanto anticipo è effettivamente disponibile?

Nel modo 3 di READ-03 e nella patch ordinaria `kernel/grow512-191/grow512.patch` la geometria a regime coincide. In ordinaria la progressione appartiene alla singola `file_ra_state`, condivisibile da dup e NFSD. `grow_pages` occupa lo spazio ARM a offset 20, con `prev_pos` a 24 e dimensione totale 32 byte. L'abilitazione del diagnostico su un'apertura controllata non si trasferisce all'ordinaria. Il credito riparte da zero se serve un nuovo anticipo sincrono, cambia il consiglio applicativo o viene meno l'idoneità. Sono richiesti l'indice atteso, richieste da 1 a 32 pagine, raffronto con `prev_pos`, finestra e coda native da 32 pagine, file regolare di almeno 32 MiB su ext4 e md0 RAID1 a due membri. Restano le esclusioni per scrittura, geometria, consigli, recupero, degrado, EOF e pressione VM.

Caso calcolato con pagine da 4 KiB, file da 5 GiB, richiesta applicativa da 128 KiB, cache fredda, nessuna storia precedente o interferenza. Distanze relative al primo byte letto.

* A offset 1 GiB la prima mancanza isolata legge 32 pagine senza coda. La successiva ne apre 32 con coda 16. Il primo marcatore pienamente idoneo è a pagina 64. Dopo 128 passi da 32 pagine il primo grant scatta a pagina 4.160, cioè 16,25 MiB. A offset zero il primo indice idoneo è 32 e il primo grant cade a 16,125 MiB. Vedi `mm/readahead.c` 537–605 e patch ordinaria 79–129.
* Al marcatore i si aprono le pagine [i+32, i+160), il marcatore seguente è i+128. Restano 32 pagine già ammesse. Il nuovo credito è 512 KiB, l'orizzonte dal marcatore è 640 KiB inclusa la chiamata corrente. Non sono 640 KiB di nuove richieste. A 100 MiB/s i 128 KiB residui valgono 1,25 ms di trasferimento ideale se disponibili. Non costituiscono tempo di preavviso garantito.
* Il primo invio cresciuto inizia a 16,375 MiB. A 264 MiB utili si ottengono 496 concessioni, ultimo marcatore a 263,75 MiB, fine a 264,375 MiB. È esattamente il totale di 131 finestre da 128 più 496 da 512 KiB, 541.440 settori da 512 byte. Le due dosi fisiche confermano estremi, passo massimo 128 pagine e totale su rd0, con 627 letture completate, quattro fusioni e 627 IRQ SATA per dose. rd1 resta a zero. Solo questi aggregati sono osservati. La corrispondenza uno a uno fra finestra e richiesta resta un'ipotesi.

## Quale completamento sblocca il lettore?

1. `mm/readahead.c` 146–183 e 227–290 distingue proposta, allocazione e invio. Una pagina residente, un fallimento di allocazione o una finestra accorciata possono togliere il marcatore previsto. Il plug raccoglie lavoro, può svuotarsi durante la schedulazione o per limiti interni, non attende i completamenti. Vedi `block/blk-core.c` 1113–1165 e 1210.
2. `fs/ext4/inode.c` 3210–3218 e `fs/ext4/readpage.c` 339–389 formano BIO per continuità, limiti, buchi e capacità di aggiunta dei folio. I 128 folio entrano nel massimo di 256 vettori. Le pagine del BIO diventano disponibili nel percorso di completamento del padre, righe 69–74 e 162–171.
3. `mm/filemap.c` 2334–2359 e 2524–2585 ferma il lotto al primo folio non pronto o marcato. Sul marcatore richiama l'anticipo **prima** dell'eventuale attesa di quel folio. Con chiamate allineate da 128 KiB devono quindi essere stati consumati i tre blocchi precedenti. Con 512 o 256+256 KiB a monte di MD, servono 512 KiB completati. Con 384+128 oppure 4×128 ne bastano 384 se la coda è indipendente. Il risultato è condizionato all'ordine del lettore. Non è un limite universale per più aperture o richieste NFS fuori ordine.
4. `drivers/md/raid1.c` 560–577, 1342, 1392–1428 e 1694–1713 limita i figli al confine di 131.072 settori, cioè 64 MiB. Il blocco per freeze è distinto. Un taglio con `bio_chain` preserva la dipendenza del padre da tutti i figli, anche se finiscono su dischi diversi. Il clone aggiunge `data_offset` dopo la scelta del membro. Il livello blocchi può riaggregare richieste contigue (`block/blk-mq.c` 2965, 3047). Il gestore Marvell può consumare più completamenti nello stesso IRQ (`drivers/ata/sata_mv.c` 2298, 2765–2798).

## Layout e scelta della copia

`path.replay_layout` isola la fase con completamento fra concessioni e nessun completamento interno prima delle decisioni. Per un file lineare con fase LBA zero si ottengono 627 BIO ext4 e 631 figli MD, compatibili con quattro fusioni. Traslare la mappa di soli 128 KiB lascia 627 figli. Il conteggio privato alla creazione del file fisico era sei extent su 5 GiB (ricevuta `fixture.json` SHA-256 `62a3ee7f82d1dfd431dce1f55d09119d045dc1d7e0acdf3ce77ea05f72375223`). Manca la mappa dei settori del tratto. L'offset nel file da solo non dà la fase MD. A fase zero il confine da 4 MiB cade 128 KiB dopo l'inizio di un grant a regime. RR sceglie sul settore iniziale del BIO visto da MD.

Il controllo lineare resta su rd0. Inserendo un salto LBA di 4 MiB a 16,75 MiB relativi, subito prima della prima coda da 128 KiB, si passa una sola volta a rd1. Quel membro riceve 253.568 KiB e una sola concessione vede entrambi pendenti. Lo stesso salto fra concessioni con entrambi liberi lascia tutto a rd0. È una controprova di selezione, priva di tempi meccanici.

Nel ramo sano HDD di `drivers/md/raid1.c` 714–842 la continuità con `next_seq_sect` o `head_position` precede la preferenza per una copia inattiva. Il primo avanza alla scelta insieme a `nr_pending` (584–587), il secondo al completamento (373). Nessuno dei due misura la posizione fisica della testina. A parità di inattività vince il primo indice. Se entrambi lavorano e manca continuità vince la distanza minima.

## Cosa mostrano le tracce ARM926?

Replay FIEMAP, scelta e completamenti con `diagv3.fronts.review`, 11 letture da 32 MiB, nessuna discordanza del ramo sano. Le colonne triple riportano andata, ritorno e file frammentato con rispettivamente 5, 5 e 14 extent. Gli intervalli SCSI contano comandi pendenti su entrambi i membri con dati utili. Non misurano il trasferimento simultaneo sui piatti.

| Controllo | Cambi membro | Profondità SCSI massima | Picco pendente | Intersezione utile SCSI |
|---|---|---|---|---|
| MD128, due ordini | 0 / 0 | 1 | 128 KiB | 0 / 0 µs |
| MD512 globale | 3 / 3 / 11 | 2 | 512 KiB | 371 / 357 / 1.185 µs |
| MD1024 globale | 3 / 3 / 12 | 3 | 1 MiB | 184 / 197 / 962 µs |
| GROW1024 storico | 1 / 1 / 5 | 2 | 1 MiB | 287 / 300 / 1.451 µs |

Alla prima deviazione MD512 diretta a 6 MiB logici, il settore 40.962 segue un salto di 8.192 settori rispetto a `next_seq_sect` 32.770. La testa registrata è 32.514 e i pendenti sono [1,0]. Vince rd1 libero. Nel GROW1024 storico le 16 concessioni per ordine danno **zero sovrapposizioni su 45 coppie adiacenti**, distanza minima tra ultimo completamento e primo invio successivo 5,631 ms in MD e 5,703 ms in SCSI. Le intersezioni sono interne alle concessioni. La distanza massima dall'estremo emesso al prefisso completato in ordine è contabilizzata separatamente dalla somma pendente. Nessuna delle due misura il consumo applicativo.

Nel guest della patch ordinaria GROW512 a 264 MiB l'aggregato locale è 389+241 letture, su NFS loopback 1.512+120. Non c'è la cronologia per ricavare le intersezioni. Le tracce storiche GROW1024 danno una controprova del meccanismo, non una misura del 7042 con GROW512.

## Quali garanzie impediscono una sostituzione diretta?

La base H3 ha `drivers/md/raid1.c` SHA-256 `ecbacf2f132297f75130fde5dcd03d97db181f8ab1557c77afc153804efa3615`. `read_balance` azzera `R1BIO_FailFast` e conserva priorità a recupero, copie sane, BBL parziale e write-mostly (863–891). Il secondo candidato leggibile visitato imposta il bit anche quando vince rd0. Il ritorno sequenziale immediato su rd0 lo lascia spento. Il flag del membro `FailFast` e quello del BIO insieme determinano `MD_FAILFAST` e il trattamento dell'errore (377–409 e 1422–1424). La prova unitaria mostra la differenza a identica destinazione. Ogni ipotesi futura deve preservare anche esclusioni, attesa delle scritture arretrate, retry e intervalli leggibili. La patch LDMIA-U sul check resta intatta.

Le sei ricevute virtio-scsi coprono errori realmente consegnati. g05 e g06 attestano rispettivamente la scelta RR di 0 e 1, EIO e retry fuori dal ramo forzato. g08 e g09 non hanno sonde di scelta. g10 e g11 includono errore in scrittura su sdd durante il ricambio. La regressione residua ritrova [32.768, 34.688) settori su sdd attraverso riassemblaggio e riavvio anche con [UU] e degrado zero. Il solo check senza mismatch non certifica la ridondanza. Queste prove non qualificano una diversa politica. Con ammissibilità, alimentazione o configurazione incerta resta il comportamento nativo. Nessun risveglio del secondo disco a fini speculativi.
