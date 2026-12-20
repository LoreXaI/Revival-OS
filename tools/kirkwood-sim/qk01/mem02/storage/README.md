# MEM-02 · Dove si potrebbe evitare lavoro nello storage?

**Studio offline, H3/r5 e QK-01.** Il primo intervento utile è distinguere un trasferimento di dati da una copia CPU. Sul RAID1 la clonazione ordinaria di un bio condivide il vettore delle pagine. Scambiare ciascun I/O ai membri per una nuova `memcpy` gonfierebbe il beneficio di allineamento e XOR. Nessun aggiornamento del firmware o dei coefficienti.

## Riprodurre il confronto

Dalla directory `tools/kirkwood-sim/qk01`, con Python 3.10+ e la sola libreria standard, su un checkout che includa gli estratti pubblicati a `680fb676b25daff8766bd64403d9c464fbca7258`.

```sh
python3 -B -m unittest -v mem02.storage.test_extract
python3 -B -m mem02.storage.extract
```

[Lo script](extract.py) controlla cinque SHA-256 prima della riduzione. Per [BUS-01](../../../../../wiki/docs/testing/qk01.md) richiama i riduttori [della matrice](../../ram/matrix.py) e [delle misure di memoria](../../ram/evidence.py). Per [core-v1](../../../../../wiki/docs/testing/evidence/qk01/core-v1/manifest.json) verifica sequenza e bilanci per membro contro [net-v1](../../../../../wiki/docs/testing/evidence/qk01/net-v1/results.json). L'output JSON `mem02-storage-v1` separa `physical` ed `emulated`. Le proiezioni geometriche hanno prefisso `hypothetical_`. Le sessioni già osservate rimangono escluse dalla taratura e dalla riserva indipendente.

## Cosa misura davvero la sonda sul NAS?

[Profilo fisico](../../../../../wiki/docs/testing/evidence/qk01/bus-v1/manifest.json) TS-419P+, Linux 6.12.119 H3/r5 S1, RAID1 7042 senza check. Nella [matrice](../../../../../wiki/docs/testing/evidence/qk01/bus-v1/matrix.json) il lettore chiede 8 MiB/s per dieci secondi su un file sintetico da 768 MiB. Il runner BUS-01 `bus_matrix.py`, righe 26–27, fissa il lettore ARM a SHA-256 `8a31fa8b38ea91a1205782abacdeb0d791f02825abe237ef368fd2b4572fd671`. Sorgente di laboratorio `idle_probe.c`, SHA-256 `8b92fc1d776886beabac53202cbcfc9074044b815f9ce1650eb83623da885a73`. Gli artefatti originali servono per rifare l'audit del lettore, la riduzione è interamente pubblica.

- Righe 64–86 e 137–157. File regolare in sola lettura, `O_DIRECT`, `pread` da 1 MiB a offset multiplo di 1 MiB. Il buffer è allocato una volta con `posix_memalign(4096)`. Il suo indirizzo virtuale ha residuo zero modulo 32, 64 e 4096. L'indirizzo DMA e la contiguità fisica rimangono ignoti.
- Il `memset` iniziale del buffer e la `calloc` del riferimento da 1 MiB precedono il cronometro. La materializzazione delle pagine del riferimento può avvenire al primo uso. La verifica `memcmp` di ogni MiB, le guardie e la regolazione della cadenza ricadono nell'intervallo. Il residuo del riferimento modulo 64 resta ignoto. La scansione di verifica è lavoro della sonda. Rimuoverla comprometterebbe il controllo d'integrità.
- Su 12 finestre il numero di settori MD coincide sempre con i byte letti divisi per 512 e con il solo membro 0. Membro 1 sempre a zero. La CPU del processo va da 4,342 a 4,640 ms/MiB. Il vettore globale 35 avanza di 77 su 77 MiB in `sata-r1` e di due unità/MiB nelle altre undici finestre, incluse entrambe le repliche isolate successive. Verificare in futuro suddivisione delle richieste, geometria SG e completamenti per IRQ prima di attribuire la differenza a contesa o coalescenza. Nessuna deduzione sulla velocità massima del controller.
- Nelle [prove libc](../../ram/cache.c) la mediana CPU in ns/B con 0/0, 0/1 e 1/1 vale rispettivamente 2,002 / 2,575 / 2,608 a 4 KiB e 1,944 / 2,673 / 2,714 a 1 MiB. Tre repliche, offset relativi a basi da 64 B, coppia 1/0 assente. La rotazione del piano conserva spesso l'ordine interno delle tre copie. Il [piano MEM-02](../plan.py) affronta questo limite. Il chase di una parola per nodo da 32 B sconta dipendenze, traduzione e costo del ciclo. Queste misure non identificano livelli di cache, banda DDR o costo di `memcmp`.

## Quanto si trasferisce al guest?

Il guest ARM926 della cattura `recheck` usa il percorso software di r4 e dischi virtuali. Le richieste NBD sono già a valle di MD. Nell'intero avvio si contano 3.404 richieste, incluse 132 flush, e 110 scritture con FUA. Le letture coprono 272.661.504 B e le scritture 36.760.576 B. Conservare separatamente dati, ordinamento e flush senza raddoppiare le scritture.

| Domanda | Riscontro |
|---|---|
| Le taglie di copia BUS-01 coprono i comandi? | Solo 199 comandi da 4.096 B coincidono per lunghezza, 815.104 B su 309.422.080 B (0,263%). I 961 comandi da 64 KiB e i 1.853 da 128 KiB coprono il 98,85% dei byte. Anche una corrispondenza esatta non dimostra l'esistenza di una copia. |
| Serve padding? | In 420 casi l'offset disco cade fuori da un confine di 4 KiB, in 207 la lunghezza non è multipla di 4 KiB. I due insiemi possono sovrapporsi. Espandere separatamente ogni richiesta ai blocchi da 4 KiB che la racchiudono aggiungerebbe 1.972.224 B. È un controfattuale senza fusione. Nessun padding o azzeramento effettivo è osservabile da NBD. |
| Il GET genera tutto il traffico concorrente? | Per invii negli intervalli host semiaperti dei GET, `pre` vede zero comandi, `post` 31 letture per 3.932.160 B. Nessun comando già pendente all'inizio dei due GET. Questi sottoinsiemi dei lavori sono temporali. Il recheck usa un file in RAM e le letture concorrenti possono includere il lavoro MD. Evitare attribuzioni a SMB o somme fra sottoinsiemi e avvio. |

## Cosa cambia nel kernel?

Riferimenti al sorgente Linux 6.12.119, stessa versione del ramo candidato `8caabe228351774008f58f93c66f67821f08e9f4`. Le patch Revival `0008-md-fix-zero-tick-accounting.patch` e `0009-md-check-depth-4.patch` in `buildroot/board/ts419/patches/linux` riguardano contabilità e throttling. [Evidenze del percorso MD](../../../../../docs/evidence/v1.91-rc1/storage-r4.md).

1. `block/bio.c:848–876` e `drivers/md/raid1.c:1309,1414,1612–1648`. `bio_alloc_clone` crea metadati e condivide `bi_io_vec`. L'azzeramento dei puntatori di `r1_bio->bios` tutela il riuso. In write-behind, quando abilitato e ammesso, `alloc_behind_master_bio` può allocare pagine e copiare il payload (1220–1254). Prima di proporre il riuso delle pagine serve dimostrarne la vita utile fino al completamento tardivo.
2. `drivers/md/raid1.c:2305–2338`. Per confrontare i membri, MD esegue `memcmp` su pagine distinte. Se coincidono, evita la copia. Sono presenti percorsi diversi di errore/riparazione con `bio_copy_data`. Preservare confronto, gestione delle discrepanze e rilascio dei riferimenti.
3. `drivers/ata/sata_mv.c:1750–1787,2100–2155`. Il percorso Gen-IIE usa `mv_fill_sg` quando la mappatura DMA è presente. Divide ogni segmento mappato alle frontiere di 64 KiB, azzera il campo riservato del descrittore e pubblica il fine elenco con barriera. Nessun byte del payload viene aggiunto da questo split. Conservare la barriera e i campi riservati.
4. `drivers/md/raid5.c:1370–1422,1592–1596,1713`. RAID5 ha percorsi `async_memcpy` e `async_xor_offs` dipendenti da geometria e disponibilità del canale. Nel [banco XOR-DMA-01](https://github.com/LoreXaI/Revival-OS/blob/69f765eca8aa67ee07dc12d0590006484b780ba4/wiki/docs/testing/xor-dma-01.md) la parità e la copia sono lavori distinti. Le IRQ globali 25 e 26 hanno delta zero nelle dodici finestre SATA BUS-01. Nessuna prova di offload XOR del RAID1.

## Prossimo esperimento ripetibile

L'estrattore varia il residuo dell'indirizzo DMA modulo 64 KiB mantenendo invariato il multinsieme delle lunghezze e ipotizzando un solo segmento contiguo per comando dati. Per ciascun segmento calcola `ceil((residuo + lunghezza) / 65536)`. Con residui 0, 4.096 e 61.440 il totale dei descrittori ePRD ipotetici passa da 5.140 a 7.956 e 8.012. Il test indipendente ripete lo split iterativo del driver e verifica che cambiare il settore iniziale non cambi il risultato. Sono scenari geometrici, senza previsioni temporali.

Per distinguere le ipotesi, in un futuro replay strumentato raccogliere soltanto istogrammi di lunghezza e residuo modulo 64 KiB dei segmenti **dopo** la mappatura, numero di ePRD per comando e completamenti per IRQ. Separare le copie realmente invocate per taglia, residui dei due puntatori e chiamante. Mantenere gli stessi byte verificati e confrontare il piano bilanciato anche a 64 e 128 KiB solo se esistono copie a quelle taglie. Escludere indirizzi grezzi. Un minor numero di descrittori da solo non giustifica una copia di riallineamento. Nessuna nuova prova sul volume è necessaria per riprodurre questo estratto.
