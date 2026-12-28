# Quale lavoro elimina il confronto specializzato?

Nel guest ARM926, **tutte e tre le varianti riducono la CPU globale del check sano** in entrambi gli ordini. C4 scende da 72/74 a 28/29 tick su 63,9375 MiB logici. Il beneficio sulla continuità del lettore resta indimostrato. Il p95 dei suoi intervalli cresce in tutti e sei i confronti. Nessuna classifica fisica e nessuna promozione. Per la 96 restano decisivi il costo misurato nel check completo e il progresso dei servizi a parità di lavoro.

Metodo Revival 1.1, [previsioni congelate](FORECAST.md), [piano di A](../PLAN.md). Ramo sperimentale da `c2d0cab`. Questo banco usa un core QEMU VersatilePB ARM926, 256 MiB, TCG, LSI emulato, guest Linux 6.12.119 con patch 0008/0009, configurazione SIM-08 derivata, RAID1 modulare, suffisso `-opt01`. I moduli guest sono esclusivi del laboratorio. I percorsi temporali del Feroceon, SATA, CESA ed Ethernet rimangono fuori da questa misura.

## Quanto cambia a parità di lavoro?

Avvii nuovi in ordine REF, BITMAP, C4, LDMIA e inverso. La prima cifra è sempre del primo ordine. Il check a due membri legge 130.944 settori logici da 512 B per ciascun membro. In misto si aggiungono esattamente 16.384 settori fisici complessivi, con 64 letture dirette da 128 KiB verificate byte per byte. Contatori dei dispositivi senza operazioni in corso ai due bordi. Si contano anche le scritture di gestione, separatamente. Per il misto il denominatore CPU resta il MiB logico del check a dose concorrente fissa.

| Modulo | Tick check libero | MiB/s liberi | Tick repair sano | Tick limite 16 | MiB/s effettivi con limite | Tick misto | Durata lettore ms | p95 intervalli ms |
|---|---|---|---|---|---|---|---|---|
| REF | 72/74 | 86,97/84,92 | 70/72 | 67/66 | 19,63/19,51 | 79/80 | 210,13/221,01 | 5,00/5,65 |
| BITMAP | 37/38 | 166,51/150,72 | 68/64 | 31/41 | 18,65/18,39 | 48/49 | 208,95/225,06 | 7,14/6,10 |
| C4 | 28/29 | 184,63/198,95 | 74/68 | 29/27 | 18,99/18,99 | 36/39 | 209,71/222,68 | 5,67/6,60 |
| LDMIA | 32/29 | 174,50/206,68 | 69/62 | 30/29 | 18,77/18,92 | 38/40 | 243,11/228,16 | 7,57/6,54 |

* CPU complessiva a 100 Hz, somma dei tick utente, nice, sistema, IRQ, softirq e steal. Esclusi idle e iowait. Il tempo dei processi è già compreso. REF libero occupa il 97,30/97,37% dei tick osservati, vicino alla saturazione. Il costo libero in ms/MiB è 11,26/11,57 per REF, 5,79/5,94 per BITMAP, 4,38/4,54 per C4 e 5,00/4,54 per LDMIA.
* La velocità è misurata dalla richiesta al rilievo dello stato `idle`, rivalutato dopo `usleep(10000)`. I bordi CPU includono le letture strumentali. Il controllo sano `repair` conserva il percorso generico con una chiamata aggiuntiva nelle varianti. C4 passa da −5,71% a +5,56% di CPU risparmiata. Anche senza ottimizzazione, LDMIA mostra +13,89% al secondo giro. Due ordini non bastano per classificare i sostituti.
* Il limite di 16 MiB/s non fissa la velocità media su questa dose breve. BITMAP esce dalla tolleranza in ordine inverso (−5,75%, contro −4,98% al primo giro). C4 e LDMIA restano entro il 5% di REF e risparmiano rispettivamente 56,72/59,09% e 55,22/56,06% dei tick.
* In misto le 64 consegne sono osservate a check attivo in tutti gli otto avvii. Gli intervalli includono verifica e lettura dello stato, il primo comprende l'avvio. P95 descrittivo al rango 61 su 64. La durata complessiva scende, ma il lettore LDMIA termina il 15,70/3,23% più tardi. Con C4 la variazione è −0,20/+0,76%. Nessun guadagno regolare del lettore. Da questo controllo non si può dedurre la latenza di rete.

## Quali regressioni sono state cercate?

45 avvii ammessi. Ogni avvio verifica il carico sintetico di 8 MiB su ext4, la rilettura e `e2fsck -fn`. Quando presente, l'array viene fermato e riassemblato in sola lettura. Root e kit sono immagini in sola lettura, i membri sono file temporanei nuovi. Nessuna interfaccia di rete esterna.

| Gruppo | Avvii | Verifica e limiti |
|---|---:|---|
| orders | 8 | Le quattro fasi della tabella, in ordine fisso per avvio. |
| twelve | 12 | Geometrie del registro storage-concurrency, inclusa coppia 1.0, single, RAID0/1/10/5/6. REF per RAID1. Stessa matrice di personalità, dose e strumentazione proprie di questa prova. |
| multi | 4 | C4 e LDMIA con 3 e 4 membri, 1.2. In tutti gli otto RAID1 di twelve e multi, `modprobe` respinto senza modulo e risolto tramite `modules.dep` temporaneo. Altrove `insmod`. In ogni RAID1 rifiuto SHA con impronta scambiata a parità di ABI, rifiuto nativo del vermagic alterato e confronto della nota build-id caricata. |
| functions | 4 | Quattro byte alterati in quattro gruppi da 64 KiB, posizioni 0, 65.539, 131.103 e 262.143. Check conserva i due contenuti e segnala 512 settori. Repair conta 512 e ristabilisce la sorgente. Verifica diretta dei primi 512 KiB sui membri a volume fermo. Annullamento, riavvio del check, membro marcato guasto e rimosso, digest degradato, ricostruzione su terzo membro e lettura indipendente del ricostruito. |
| writes | 4 | Primo fsync durante check, annullamento col processo scrittore ancora vivo, attesa del secondo fsync, rimontaggio, confronto dei due file e check pulito. La coincidenza con una particolare barriera resta ignota. |
| left, last | 8 | `blkdebug` su una sola lettura, membri sintetici inizialmente azzerati, metadata 1.0, offset 0. Timeout SCSI 2 s e zero tentativi ulteriori sul solo membro bersaglio. Errore visibile al livello blocchi e `mismatch_cnt` 768 su sdb al settore assoluto 34.816, 128 su sdc a 132.864 nell'ultima finestra da 64 KiB (`sync_min=130816`). Tutte le varianti concordano con REF. Check integrale successivo a zero. La granularità del comando guasto è diversa. L'errore deriva dal recupero LSI emulato e non certifica SATA reale o errori persistenti. |
| svc2 | 4 | Due check sani separati. SMB 3.1.1 cifrato con Samba 4.22.11 e NFSv3 TCP RO, ciascuno 8 MiB verificati su loopback. Check attivo ai bordi e poi completato. Per NFS, 2/4 finestre senza avanzamento visibile fra i bordi. Compatibilità funzionale a cache già letta, nessuna conclusione di prestazione. |
| observation | 1 | DIAG-REF separato. RC01 completo, zero cambi rilevati. Parentesi vuota 220 blocchi, 3.520 pagine, 0,020 ms/MiB. Confronto 231 blocchi, 3.696 pagine, 5,816 ms/MiB trascorsi. Finestre distinte, senza sottrazione dai tick. |

Il messaggio `check done` può precedere l'errore nell'ultimo lotto. In `drivers/md/md.c` il messaggio precede `blk_finish_plug` e l'attesa di `recovery_active`. Il verdetto richiede il rientro a idle e il controllo del contatore.

**Esclusioni conservate**. Pilota escluso per stringa di spegnimento, primo SMB negato per permessi del contenuto sintetico, due prove senza errore esposto al blocco dopo recupero SCSI, due tentativi di preparazione falliti su sysfs. Sul secondo membro al settore 34.816 si è arrestato QEMU durante il reset LSI. Quella geometria resta aperta. L'ultima finestra è un controllo separato. Nei primi due avvii validi dei servizi mancavano directory temporanee di log e lock. Le consegne e il rientro sono verificati, con directory predisposte nei due avvii successivi. Le aggiunte progressive dei modi al runner e allo script guest producono impronte distinte, anche nella serie orders. Le ricevute conservano le impronte per avvio. Kernel, moduli per profilo, misura compilata, carico, dose e ordine delle quattro fasi sono controllati. Questa serie ha due repliche per profilo e nessuna pretesa di precisione fisica.

## Come cambia il pacing?

`simulation.py` verifica le 30 proiezioni di MEM-04C sul codice `295f13f` e riusa SIM-08 per 72 combinazioni su 8.191 unità da 64 KiB, profondità 4. La capacità imposta è il minimo fra limite CPU ipotetico e servizio storage di 28 o 96 MiB/s, arrotondato per difetto al KiB/s. Nessun fit su QEMU. Il risparmio netto è un ingresso indipendente.

Con il 10% in meno di CPU per MiB, a 32 MiB/s si libererebbero 8,89 punti di core. A 28 MiB/s di capacità esterna le sei ipotesi danno tutte la stessa durata a parità di regolatore e limite. Con capacità esterna 96 e limite 16, il picco di completamenti logici su 100 ms passa da 3.712 a 4.096 KiB nel nativo e da 2.304 a 2.176 KiB nel frazionario. Le attese del frazionario passano da 255 a 256, quelle native da 35 a 38. A limite 32 il picco cresce a 4.096 KiB per entrambi. Conviene riesaminare costo dei risvegli e continuità dopo una misura sul silicio prima di cambiare il pacing. Il modello non esegue Samba e non stima la quota fisica del confronto.

## Riproduzione

Dalla directory di questo documento. Python 3.11+ con pexpect, strumentazione e ingressi privati di QK-01 e SIM-08, tarball Linux 6.12.119, toolchain Bootlin e simulatori ai digest verificati. `LAB` indica la radice `out`. Per una nuova esecuzione preparare una radice separata con gli stessi ingressi, lasciando intatte le ricevute. Non eseguire gli script interni del guest sull'host.

```sh
set -eu
Z="$LAB/lab-results/raid1-opt-01/c"
SIM="$LAB/worktrees/kirkwood-sim/tools/kirkwood-sim"
export TMPDIR="$Z"
RAID1_OPT_C="$Z" python3 -B -m unittest -v test_guest
python3 -B reduce.py "$Z" | cmp - "$Z/report.json"
python3 -B simulation.py "$SIM" | cmp - "$Z/sim.json"
```

Le ricevute pubblicabili sono i derivati con i pin. Gli originali per avvio comprendono `start.json`, `console` ed `end.json`, quest'ultimo solo per i successi. Il riduttore è confrontato con `../orders.py` per 32 intervalli. Le prove negative coprono fra l'altro identità, ordine, transito residuo, settori, clock, lettore e troncamento dell'ABI.

```sh
# Solo nuova radice di laboratorio privata, con gli ingressi già attestati.
set -eu
umask 077
Z="$LAB/lab-results/raid1-opt-01/c"
mkdir -p "$LAB/lab-results/raid1-opt-01"
mkdir "$Z"
export TMPDIR="$Z"
cp FORECAST.md "$Z"
nice -n 15 bash build.sh "$LAB" "$Z/build"
nice -n 15 bash modules.sh "$LAB" "$Z/build" "$Z/modules"
nice -n 15 bash diag-build.sh "$LAB" "$Z/build" "$Z/modules"
guest_run() { nice -n 15 python3 -B run.py "$LAB" "$@"; }
guest_run functions functional REF BITMAP C4 LDMIA
guest_run orders perf REF BITMAP C4 LDMIA LDMIA C4 BITMAP REF
guest_run twelve compat
guest_run multi compat C4 LDMIA
guest_run observation diag DIAG
guest_run writes writer REF BITMAP C4 LDMIA
guest_run svc2 services REF BITMAP C4 LDMIA
guest_run left fault0 REF BITMAP C4 LDMIA
guest_run last fault1 REF BITMAP C4 LDMIA
python3 -B reduce.py "$Z" >"$Z/report.json"
python3 -B simulation.py "$LAB/worktrees/kirkwood-sim/tools/kirkwood-sim" >"$Z/sim.json"
```

`STOP` sotto `$Z` impedisce l'avvio successivo. In caso di uscita anomala abbandonare il confronto interessato e conservare la console. L'arresto del guest rilascia i dispositivi temporanei. Non sono previsti caricamento sul NAS, modifiche del firmware o regolazioni permanenti.
