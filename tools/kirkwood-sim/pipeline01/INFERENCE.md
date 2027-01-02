# PIPELINE-01 · Quanta cache mancava davvero all'apertura?

**La seconda lettura BDI non identifica 14.711 buchi iniziali.** Sono stati trasferiti 14.711 equivalenti di pagina. In un modello chiuso sul solo file almeno 8.691 dipenderebbero da ricambio durante quella lettura. Il limite richiede ipotesi forti e non è una misura del ricambio fisico del singolo file.

## Che cosa attestano i bordi?

Sul [dataset NFS-READ-01B](https://github.com/LoreXaI/Revival-OS/blob/48dbb568ffedd322ef8634f4c25f8de92a6c4c49/wiki/docs/testing/evidence/grow512-191/nfs-read-01b-v1/data.json), H3 6.12.119 GROW512, RC2, file di 264 MiB da zero a EOF. Ogni dose interessa 67.584 pagine logiche da 4 KiB. Il PC applica DONTNEED sul proprio descrittore NFS e verifica la residenza locale prima di ogni lettura. Nello script privato `privileged.py`, funzione `paired_bdi`, nessuna espulsione server richiesta fra le dosi. Il comando di espulsione sul NAS in `http_long.py` riguarda i GET a freddo successivi. La verifica dello script non dimostra l'assenza di attività autonoma.

| Dose | Pagine equivalenti rd0 + rd1 | Letture MD → membri e fusioni | Refault file | Pagine recuperate di file | Recupero diretto | Pausa oltre 350 ms |
|---|---:|---|---:|---:|---:|---|
| BDI 1, 128 | 6.651 + 0 | 212 → 212 + 0 | 6.651 | 6.020 | 48 | 421,83 al primo MiB |
| BDI 2, 256 | 7.454 + 7.257 | 533 → 533 + 0 | 14.711 | 14.446 | 0 | 404,8 al MiB 28 |
| BDI 3 e 4 | 0 + 0 | 0 → 0 + 0 | 0 | 0 | 0 | Nessuna |
| HTTP a freddo | 67.584 + 0 | 631 → 627 + 4 | 0 | 0 | 0 | 436,43 al primo MiB |

I settori di ogni membro sono divisibili per otto e sommano ai settori MD. Nessun residuo aritmetico richiede metadati. I soli totali non escludono metadati, altre letture, riletture o richieste individuali non allineate. Le fusioni sono quelle conteggiate a valle. L'uguaglianza dei conteggi non identifica il percorso o il raggruppamento di ogni BIO.

Su questa configurazione LRU_GEN disabilitato. [filemap_add_folio](https://github.com/gregkh/linux/blob/v6.12.119/mm/filemap.c#L949-L980) può conteggiare il reinserimento con traccia di espulsione anche per anticipo, prima dell'uso applicativo. [workingset_refault](https://github.com/gregkh/linux/blob/v6.12.119/mm/workingset.c#L538-L575) somma le pagine del folio prima della decisione di attivazione. [vmscan](https://github.com/gregkh/linux/blob/v6.12.119/mm/vmscan.c#L1970-L2002) conta pagine recuperate. I contatori di sistema non portano l'identità di inode. Un refault non è necessariamente una seconda lettura richiesta dal client.

## Limite condizionale e controprova

Al termine della dose 1 e all'inizio della 2, rispettivamente a 22.712,68 e 22.712,99 s di uptime, si leggono gli stessi 5.167.251 `pgsteal_file`, 10.647 `workingset_refault_file`, 5.169.591 `pgscan_file` e 434.901 `pgsteal_direct`. Anche i settori letti restano fermi. La differenza fra due finestre non si può imputare automaticamente a un'espulsione esplicita nella pausa.

Supponiamo che ogni pagina del file sia passata in cache durante la dose 1, che tutte le perdite siano comprese nei `pgsteal_file` rilevati senza ritardi contabili e che i 14.711 refault della dose 2 riguardino esclusivamente quel file. Ogni perdita abilita al massimo un nuovo refault della pagina prima della perdita successiva.

- Alla seconda apertura possono mancare al massimo 6.020 pagine recuperate nella prima finestra. Almeno 14.711 − 6.020 = **8.691 reinserimenti** richiedono una perdita dentro la seconda finestra, pari a 33,949 MiB e al 59,08% dei suoi refault.
- I 14.446 recuperi della seconda finestra non bastano da soli a spiegare 14.711 refault. Devono mancare all'inizio almeno 265 pagine. L'intervallo condizionale è quindi 265–6.020, circa 1,04–23,52 MiB.
- Un conteggio di intervalli mancanti che riproduca una singola dose è una compatibilità aritmetica. Non certifica la mappa iniziale né la sua coerenza con il passaggio precedente. Le riletture non devono rappresentare pagine tutte distinte. L'intervallo non vale se cambiano le ipotesi di attribuzione, visibilità o invalidazione.

La sola rd0 totalizza 29,117 MiB nella dose 2. La pausa termina già al MiB 28 e non identifica il passaggio di testina o di membro. Il GET HTTP dimostra che per una pausa iniziale di durata simile possono bastare condizioni senza letture su rd1, senza refault e senza recupero diretto osservato. Nessun evento preciso di parcheggio, risveglio o stallo viene attribuito da questi indicatori.

## Riproduzione

Dalla directory `tools/kirkwood-sim`, con il commit 48dbb568 disponibile nella storia, eseguire

```sh
python3 -B -m pipeline01.boundaries > "$OUT/boundaries.json"
sha256sum "$OUT/boundaries.json"
python3 -B -m pipeline01.boundaries "$LAB/nfs-read-01/b-addendum" | cmp - "$OUT/boundaries.json"
```

Digest 1c99d6be719b96d57748a29c4a0611430bee64ae5d519e8ad011397febd6834b. Il primo comando confronta le differenze degli estremi trascritti con i delta pubblici e calcola i limiti. Solo l'ultimo richiede il deposito privato originale in LAB. Verifica le impronte di otto frame, il valore cumulativo di ogni estremo e le impronte dei due script. Gli script privati non vengono eseguiti. La coincidenza degli estremi fra le dosi richiede questa seconda verifica, non segue dai soli delta pubblici.
