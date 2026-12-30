# MAP2 · È possibile spostare soltanto l'anello hardware?

**Prototipo offline per Linux 6.12.119 H3/96, candidata 1.91.** L'oggetto ARMv5TE compila e il modello conserva il lavoro nelle tracce previste. La disponibilità e la correttezza di HW2 sul silicio restano aperte. Nessun caricamento, modifica alla serie di produzione, EJP o variazione intenzionale del rate. La patch va tenuta fuori dalla candidata.

## Quali numeri cambiano?

Per la macchina QNAP TS419 di prova il ramo sperimentale richiede il figlio DT Kirkwood `ethernet0-port`, porta 0, una coda TX e layout NEW già rilevato dal driver. Anche GE1 ha porta 0 ma nome diverso. L'identificazione del 6282 e del DTB esatto rimane una precondizione esterna. Il criterio è fissato al probe e, se incompleto, vale il percorso originale. L'attivazione si riconosce dalla riga `experimental MAP2: TX SW0 to HW2`. Verificare che il probe abbia effettivamente visto NEW. Nel driver condiviso la registrazione dei figli precede `infer_hw_params`, mentre la registrazione iniziale del driver di porta segue quella del driver condiviso.

| Spazio | REF | MAP2 |
|---|---:|---:|
| Indice Linux, lock, SRAM, SKB, TSO, stop e wake, lavoro NAPI | 0 | 0 |
| Puntatore TX, offset dal blocco di porta | 0x2c0 | 0x2c8 |
| Comando avvio / arresto | 1 / 0x100 | 4 / 0x400 |
| Token e configurazione | 0x300 / 0x304 | 0x320 / 0x324 |
| Bit di priorità fissa NEW da impostare | 0 | 2 |
| Maschera principale con una RX | 0x80006 | 0x200006 |
| Maschera estesa, incluso link | 0x1100ff | 0x110004 |

Le cause vengono filtrate e riconosciute in numerazione hardware. Si esclude END quando il comando è attivo **prima** di convertire in SW0. Un DONE2 grezzo selezionerebbe l'anello 2 con `fls`. La maschera estesa di REF include tutte le TX, quella MAP2 solo HW2. L'equivalenza presuppone che le code inattive non generino lavoro legittimo. Controllare cause spurie e progressione IRQ sul silicio. Nessuna riscrittura della priorità di altre code o impostazione WRR.

## Come riprodurre

Da questa directory, Python 3.10+, GNU patch e coreutils. Senza argomenti bastano le prove pubbliche. Il controllo aggiuntivo richiede il driver della build H3/96 dopo le patch di produzione, identificato in `arm.txt`. Il file vanilla e la variante diagnostica HW-TX-01 sono ingressi diversi.

```sh
sh check.sh
sh check.sh "$DRIVER"
```

Per ricompilare serve la build Kbuild H3/96 fidata con compilatore e header predisposti, la directory sorgente Linux compatibile e una destinazione nuova esterna al repository. Configurazione SHA-256 `e6f1dd0846f208efe38330dc95c6bc0ce3b46c450e68a847b108ae424d547d06`. Si riusa la riga .cmd di HW-TX-01 senza scrittura delle dipendenze nell'albero originale. L'oggetto REF è quello archiviato. Verificare prima il codice di uscita, poi le impronte.

```sh
python3 -B build.py "$DRIVER" "$SRC" "$OBJ" "$NEW" > "$REPORT" && cmp "$REPORT" arm.txt
```

Il diff ha percorso relativo alla radice Linux. La verifica offline applica e inverte in una directory temporanea, esige identità byte per byte e confronta i blocchi di invio, reclaim, NAPI e reset. Nel disassemblato MAP2 `txq_reset_hw_ptr` a 0x10c–0x120 seleziona 2 o l'indice software prima dello shift di due bit. `collect_events` a 0x3b4–0x3cc filtra il comando prima dello shift. A 0x3c8c–0x3c98 la maschera TX estesa vale 4 o 255 prima di includere il link. Sezione text +336 byte, data e bss invariate. Il ramo aggiuntivo nell'invio può costare CPU anche a mappatura inattiva. Il disassemblato non misura tale costo.

## Che cosa resta da dimostrare?

Il replay estende la prima azione di HW-TX-01 in un modello finito indipendente dal binario. Verifica 16.384 vettori IRQ e 400 coppie di sequenze con anello da 512, wrap, 6 SKB, segmenti TSO, pagina, stop e wake. Confronta ordine, crediti TX e refill da 64 a turni di 16, budget RX, parziale DMA con successivo DONE, errore di completamento, reclaim forzato al link down, ripartenza e primo fallimento refill. L'ordine simulato presuppone completamenti disponibili come descritto. Il passaggio netpoll a budget nullo è annotato, la conservazione del ramo reale è verificata nel sorgente. Nessuna simulazione dei tempi DMA, dello stato elettrico o di corse IRQ.

**Esclusioni.** H3 ha già un TODO in `txq_submit_tso` alla riga 897. Un errore a metà della mappatura può lasciare descrittori avanzati senza pubblicazione e rollback completo. Non confonderlo con ERROR_SUMMARY al completamento. Il reset per timeout riprogramma il puntatore corrente e non dimostra lo smaltimento di pacchetti già affidati al DMA in assenza di successivi DONE. Restano aperti iniezione dei guasti, ritorno da link down, smontaggio con DMA pendente e arresto hardware. Mantenere il controllo REF e la possibilità di ripristinare il kernel originario, senza cambio dinamico di coda.

Per una futura discriminazione confrontare REF e MAP2 a profilo identico in ordini inversi, inclusi RX misto, TSO, pressione, interruzione e ripresa. Scartare l'equivalenza con ritardi di avanzamento, timeout, perdita di dati, residui o differenze oltre la deriva dei controlli. Tenere separati gli effetti di mappatura, maschera e costo del codice. Nessun verdetto EJP da questo replay.
