# SIM-08 v2 · Quando conviene riprendere il check?

Esperimento su copie usa e getta del guest R4. Nessuna opzione della
candidata. [Decisione e risultati](../../../../wiki/docs/testing/sim08.md),
[controlli v1](../README.md), [piano iniziale](PLAN.md),
[scadenze](DEADLINE.md), [settori](SECTORS.md). Rianalisi dei ritorni
in [RETURNS](RETURNS.md), fonti in [UPSTREAM](UPSTREAM.md), simulazione
delle collisioni in [BARRIER](BARRIER.md).

## Riprodurre gli estratti

Da tools/kirkwood-sim, senza rete né build.

```sh
python3 -B -m sim08
python3 -B -m sim08.release
python3 -B -m unittest discover -s sim08/release -t .
```

Con il deposito privato di SIM-08 passare anche `--archive "$D"` al
secondo comando. `--generate "$DEST"` con archivio crea in una nuova
directory gli estratti senza manifesto. Verificare hash e provenienza
separatamente. La verifica pubblica ricalcola i modelli, gli indicatori
dai ritorni e i confronti dalle sessioni. Per ripetere l'analisi di ogni
decisione, l'abbinamento delle barriere o i controlli sui file servono i
grezzi. Le immagini, i sorgenti di build e le catture complete restano
privati.

## Prove virtuali nuove

Seguire la preparazione R4 in [SIM-08](../README.md) fino alla zImage
originale compresa. Usare nuove directory assolute, toolchain fissata
e clock di build di R4. Al posto di kernel.sh eseguire da tools/kirkwood-sim
con SIM uguale a questa directory e LAB alla radice del laboratorio.

```sh
mkdir "$IMAGES" "$MATRICES"
MATRIX_ROOT="$MATRICES" bash sim08/release/build.sh "$LAB" "$WORK" "$IMAGES"
bash sim08/release/helpers.sh "$LAB" "$WORK" > "$WORK/sites.txt"
diff -u sim08/release/helpers.txt "$WORK/sites.txt"
```

Il secondo script ricompila solo md.o per ciascun profilo e termina sul
profilo sectors. Eseguirlo a prove ferme. Il confronto riguarda i punti
di chiamata statici di md_do_sync, non cicli o chiamate eseguite.
MATRIX_ROOT è opzionale. Le quattro matrici con questa opzione usano il
runner storico senza NIC e moduli abbinati. Nel deposito della sessione
la cartella matrix di gate è direttamente sotto addendum, le altre
sotto addendum/deadline, addendum/sectors e addendum/carry. I log delle matrici sono
vincolati nei riepiloghi. Le prove funzionali non simulano guasti reali.

Dalla radice LAB con l'ambiente client già verificato per B05, PY è
l'interprete di smb-191-server. Per ciascun tentativo usare una destinazione
inesistente.

```sh
PYTHONPATH="$SIM" "$PY" -B -m sim08.release.runner "$OUT" "$PHASE" "$IMAGES/$PROFILE.img" "$MODE"
```

- MODE ram oppure mixed. PHASE early o late, anticipo nominale 5250 o
  5750 ms. Nome sotto addendum formato MODE-PHASE-PROFILE.
- Due sequenze iniziali in parallelo. RAM smooth, gate, gate, smooth.
  Mixed gate, smooth, smooth, gate. Prime due early, seconde due late.
  Escluso il primo ram-late-gate per check già terminato allo snapshot
  successivo al GET. Conservato privatamente sotto exclusions, poi coppia
  late eseguita da sola. Il carico dell'host può cambiare.
- Due mixed deadline successive, early poi late, condividono i controlli.
  Sotto sector-pairs quattro mixed in sequenza sectors, gate, gate,
  sectors. Attività concorrente sull'host non isolata, inclusa compilazione
  di oggetti per ispezione. Tempi di nuove acquisizioni variabili.
- Ogni avvio verifica il GET da 49 MiB, ritorno a idle e limite di sistema,
  due nuove partenze con arresto e hash della root. Nelle mixed il corpo
  del file di prova è confrontato con la sequenza attesa dopo la misura.
  Non associare l'assenza di errori nella dose a una prova di resilienza.
  Rientro mediante distruzione delle sole copie private del guest.

## Dati e unità

- `pacing` include simulazioni a capacità logica costante, controllo
  alla fine di una finestra di 128 KiB, disponibilità al tick successivo
  alla scadenza nominale sulla ruota e ritardo aggiunto. I tempi sono
  in µs salvo unità esplicite. Il modello non riproduce la contesa del
  guest. Le righe di sensibilità iniziano dalla politica e proseguono
  da MiB_s come in grid. `deadline.specs` contiene recupero in tick,
  anticipo per lotto, massimo numero di finestre e limite futuro in tick
  per la sola versione per finestra. Zero anticipo indica il calcolo
  stile bcache su clock di modello. Burst include la dose iniziale.
  `sectors` confronta tutte le emissioni, i sonni e il drenaggio, oltre
  a fornire il quoziente in finestre e il resto in centesimi di settore
  sul ritmo ideale a 32 MiB/s.
- `sessions` estende guest v1. Campi stats in ordine numero, somma,
  mediana, p95 per rango superiore e massimo. `returns` contiene istante
  di entrata rispetto al via MD e durata in ns, blocchi emessi dopo la
  ripresa, pendenti prima e dopo, completati durante, tick richiesti e
  tick trascorsi. Un blocco logico vale 64 KiB. In `scores` picco su
  100 ms mobili di completamenti e CPU globale nei tick occupati del
  perimetro da pre a ripristino, esclusi idle e iowait. La dose precede
  i due annullamenti. `write_cycle_cs` include shell, dd e fsync in
  centesimi di secondo. `zero_matches` confronta gli ingressi del bucket
  zero negli intervalli estesi e ristretti di un tick secondo la
  troncatura di uptime. Associazione temporale senza identità del file.
- Estensione **locale** S5 ABI 1, record da 64 B. Dopo il minor, 5.12
  riporta tick, limite KiB/s, credito in centesimi di KiB (gate),
  centesimi di settore (sectors) o debito con segno in complemento
  a due a 32 bit in centesimi di KiB (deadline), attesa e settori
  emessi. Motivo 6 per 5.7/8. 5.13 e 5.14 dopo incremento e prima
  del decremento della barriera, bucket, settore basso e contatore,
  pendenti ordinari aggiunti in 5.13. 5.15 contiene bucket, livello
  letto prima di entrare, esito e durata di attraversamento in ns
  basso e alto. Orologio monotono guest. Settori bassi sufficienti
  solo per questi volumi. La barriera alzata al campione iniziale non
  prova il sonno. Il costo della sonda è incluso. Nessun aggiornamento
  implicito dell'ABI del firmware.

## Come funziona il riporto?

Il [piano frazionario](FRACTION.md) aggiunge sotto third due sequenze
mixed simultanee. Early original, smooth, carry. Late carry, smooth,
original. Original attiva le stesse sonde di barriera senza alterare
il regolatore. Carry applica [carry.h](carry.h) in md_do_sync. Come
per gate, l'intervento segue l'ammissione della prima finestra e
precede la successiva sync_request. Il lavoro terminale, al massimo
una finestra con il suo eventuale superamento, è compreso nel drenaggio
senza un'ultima sospensione. Resta attiva la contesa MD ordinaria.

Se il limite L è in KiB/s, il quoziente intero di L/50 dà i settori
per tick e il resto è in cinquantesimi di settore. Al singolo tick
bastano somme, confronto e riporto. A 32 MiB/s si alternano 655 e
656 settori, 16.384 in 25 tick senza saturazione. Si aggiorna al
controllo successivo senza thread periodico dedicato. All'attivazione
obiettivo max(512, floor(8L/50)) settori. Tetto max(512, floor(12L/50)).
Un cambio di limite scarta il credito precedente e riparte da 383
settori prima dell'addebito. Nessuna divisione variabile nel calcolo
dell'attesa. Si cerca il primo tick che ripristina il lotto obiettivo,
entro dieci tick per rivalutare anche un eventuale cambio di limite.
Con limiti bassi la rivalutazione può precedere il credito necessario.

Il contatore addebita la differenza di io_sectors, esclusi i salti.
Finestra da 256 settori e singole operazioni fino a 128 danno un
massimo di 255 + 128 = 383 al controllo. Una richiesta più grande
invalida la garanzia. Oltre 383 di addebito il prototipo ripiega sul
controllo nativo. A partire da 32 tick il credito raggiunge comunque
il tetto nel dominio 1.000–1.000.000 KiB/s. La differenza senza segno
gestisce un passaggio dello zero, assumendo intervalli minori di un
giro completo. Il prodotto massimo ordinario è 31 × 20.000 settori,
prima della saturazione. Non si generalizza a HZ arbitrario.

5.12 in carry conserva il credito in cinquantesimi di settore. Il
test host con cc compila lo stesso header, usa intervalli, richieste
e velocità variabili e confronta l'oracolo a scala intera per
50.000 transizioni. Le prove del guest restano a limite fisso e
geometria ordinaria. In carry.json l'ordine è capacità, limite,
ritardo in µs, fermo, poi le colonne di sectors.grid da MiB_s.
Le richieste già impegnate possono ancora completarsi durante il
sonno. Il modello di stop rappresenta l'annullamento esplicito, non
tutti i percorsi d'errore MD. I [controlli DRBD](DRBD.md) sono
separati dalle immagini.

## Misura della domanda CPU

[Audit](CPU.md) e [piano](pressure/PLAN.md). Su una copia di lavoro
dopo build.sh e helpers.sh salvare il file stock dello scheduler.
Eseguire da tools/kirkwood-sim e conservare i moduli abbinati come sopra.

```sh
cp "$WORK/linux/kernel/sched/core.c" "$WORK/core.stock"
python3 -B -m sim08.release.pressure.guest build "$WORK"
make -C "$WORK/linux" O="$WORK/build" LOCALVERSION=-arm926-md-lab -j6 zImage modules
cp "$WORK/build/arch/arm/boot/zImage" "$IMAGES/pressure.img"
(cd "$IMAGES" && grep "  pressure.img$" "$SIM/sim08/release/pressure/images.sha256" | sha256sum -c -)
cd "$LAB"
PYTHONPATH="$SIM" "$PY" -B -m sim08.release.pressure.guest "$OUT" "$PHASE" "$IMAGES/pressure.img" "$PROBE"
```

PROBE off o on, albero addendum/pressure/PHASE-PROBE. Usare anche
matrix.py con profilo pressure. Entrambi i bracci hanno S5, il ramo
OFF mantiene i controlli di attivazione. Solo il secondo registra il
gruppo 7 locale. Il riduttore separa questi record dopo la verifica
di sequenza, maschera e lunghezza. Riesegue i controlli S5 sul
sottoinsieme conservando il contatore di perdite. Nel pubblico
`scheduler` contiene tempo relativo al via MD in ns e sito 1
(cond_resched fra controlli), 2 (prima del calcolo della velocità)
o 0 (tick). Per 1 e 2 seguono nr_running, solo, need_resched,
softirq pendente, ritorno della cessione, cambi del thread, durata
trascorsa in ns e nr_running dopo. Per 0 seguono nr_running, classe
del task corrente secondo tick_columns da idle in poi, need_resched e
softirq pendente. Il clock di entrata precede le letture, il record è
scritto al ritorno. Il tick campiona il task interrotto, inclusi
eventuali tempi IRQ attribuiti a quel contesto. Il sito 2 include le
rivalutazioni dopo sospensione. Nel campo prefix compaiono durata del
divario in ns, controlli osservabili nei primi 50 ms e quanti di questi
segnalavano altra domanda. Una finestra senza campioni resta mancante.

Dopo questi controlli una seconda immagine classificata usa `classify`
al posto di `build`, stessa copia con core.stock conservato. Salvare
come classes.img e verificare entrambe le immagini con images.sha256
della directory pressure. Due ulteriori prove on in sequenza early e
late, cartelle early-classes e late-classes. Solo nel guest di diagnosi
7.18 conta una volta ogni 61 passaggi i task accodati diversi dal
corrente per classe. La lista RCU può cambiare durante la lettura.
Le classi pubbliche conservano istante relativo, sito, numero pronto
prima e dopo, conteggi raid1d, altri md, smbd, worker, altri kernel,
altri, durata in ns. Il riduttore separa le scansioni coerenti con
entrambi i contatori. I prefissi del nome sono indizi di ruolo.
La quarta colonna di prefix è il numero di controlli possibili nella
finestra di 50 ms, includendo quelli non attribuibili con certezza.
La sesta matrice usa il profilo classes, deposito addendum/classes/matrix.
L'attività concorrente sul PC, comprese le qualifiche senza NIC, può
incidere sul confronto temporale. Entrambe le matrici diagnostiche
eseguono il controllo funzionale senza attivare i record di pressione.

L'estensione usa 7.16–18 e 5.12–15 esclusivamente nei profili locali
indicati dalle impronte, con schemi diversi da altre sonde in sviluppo.
La stessa coppia gruppo-evento non identifica il formato senza la build.
La selezione delle classi è esplorativa, successiva alle coppie ON/OFF.
