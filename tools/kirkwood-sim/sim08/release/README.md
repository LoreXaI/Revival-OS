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
MATRIX_ROOT è opzionale. Le tre matrici con questa opzione usano il
runner storico senza NIC e moduli abbinati. Nel deposito della sessione
la cartella matrix di gate è direttamente sotto addendum, le altre
sotto addendum/deadline e addendum/sectors. I log delle matrici sono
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
  Infine sotto sector-pairs quattro mixed in sequenza sectors, gate, gate,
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
