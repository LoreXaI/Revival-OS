# Turno ETH-T0 85 · Controlli fuori banco

Sul ramo sperimentale, il riferimento è il TS-419P+ H3 e P4 derivata. La [scheda di qualifica](../../../../../wiki/docs/testing/eth06.md#quale-rischio-comporta-il-passaggio-a-qts) distingue le verifiche di archivio, il replay ARM926 e ciò che richiede il silicio. Nessuno strumento in questa directory apre connessioni o scrive su dispositivi. Le sole prove sintetiche richiedono Python 3.10+ dalla radice di QK-01.

```sh
python3 -B -m unittest -v eth06.t0_85.test_turn
```

## Ripetere i controlli con gli archivi

Servono i file regolari di recupero originali in `ARCHIVE`, le ricevute private e le coppie del custode in `KIT`, il sorgente derivato `T0_C` e una cartella di lavoro nuova e privata `OUT`. Percorsi assoluti. Usare il cross compiler del laboratorio e QEMU user per ARM. I due file binari del replay contengono esclusivamente eventi sintetici.

```sh
python3 -B -m eth06.t0_85.history "$ARCHIVE" > "$OUT/history.json"
python3 -B -m eth06.t0_85.boot "$ARCHIVE" "$KIT" > "$OUT/boot.json"
python3 -B -m eth06.t0_85.kit "$KIT" > "$OUT/kit.json"
D="$PWD/eth06/f25/arm"
sha256sum "$T0_C"
python3 -B "$D/harness.py" "$T0_C" > "$OUT/test.c"
"${CROSS_COMPILE}gcc" -I"$OUT" -I"$D" -std=gnu11 -Wall -Werror \
  -Wno-unused-variable -Wno-unused-function -Wno-unused-const-variable \
  -march=armv5te -marm -mfloat-abi=soft -static -O2 eth06/t0_85/cycle.c -o "$OUT/test-arm"
(cd "$OUT" && qemu-arm -cpu arm926 ./test-arm)
python3 -B -m eth06.t0_85.capture "$OUT" > "$OUT/cycle.json"
```

Confrontare prima della compilazione l’impronta del sorgente con il manifesto. `history` confronta tutte le posizioni di mtd5, compresi i 256 KiB esterni al filesystem. Distingue i confronti adiacenti fra acquisizioni QTS da quelli che includono il passaggio da RC11. L’ordine è quello delle date dei file. Il contatore di mount è un controllo di coerenza. Tre cartelle senza coppia finale restano senza esito. Qualunque altro byte variato invalida questa interpretazione. Nessuna normalizzazione delle immagini per il writer.

`boot` usa le routine di layout e CRC del laboratorio NOR e verifica le immagini esatte. Il simulatore storico di QTS si aspetta ext2 dove Revival usa un initramfs newc compresso. Per questo motivo il controllo Revival verifica il formato e la riga di comando incorporata separatamente. Le stringhe nel kernel consentono solo una verifica statica. `kit` controlla la distinta offline e ne estrae le prove locali. Mantenere separati i futuri rapporti di avvio e le immagini in custodia.

## Misurare il costo delle sonde

`controls.contrast(case, rows)` richiede un caso del [profilo F5](../f5_84/README.md) e le fasi in ordine sul medesimo avvio diagnostico. Usare `off_before`, `t0`, `mixed` solo per RX singolo, `off_after` e `released`. L’ultimo OFF misura il rilascio della memoria. Il confronto H3 è esterno. Le differenze firmate fra fasi includono deriva e rumore. Nessun verdetto causale automatico.

Ogni riga contiene il formato di `repeats.window`, `phase`, `boot`, `ifindex`, `profile_id`, `allocated_B`, `t0_on`, `f25_on` e `h3_ns` con un intervallo monotono utile per flusso sul clock H3. Per la coppia si divide l’intersezione per la durata del flusso più lungo. Banda sulla durata dall’inizio più precoce alla fine più tarda. CPU e IRQ sul bordo comune, conteggi TCP per socket. Lo stato esterno deve attestare `profile_ok`, `digest_ok`, `guard_ok`, `return_ok`, `clocks_ok`. Conservarne le ricevute e le impronte insieme ai dati grezzi. Un caso incompleto resta escluso dal confronto e registrato nel lotto.

- Per T0 attivo, `poll` contiene i byte della pagina iniziale v4 e del flusso binario poll0 fino a EOF. Confermare GE0, passo 97 e banca lineare 256. Con gli eventi riservati in memoria usare la stessa allocazione di 8 MiB e ripreparare fra generazioni dopo congelamento, esportazione e chiusura dei lettori. EBUSY a banca vergine da solo non attesta OFF.
- Solo in modalità mista, `events` contiene i byte del controllo F2.5 v2 e del flusso binario events0. Un solo socket GE0, già stabilito. La cattura manuale comprende dose e ACK finale, prima di CLOSE. Verificare anche la tupla, i due endpoint e i digest esterni. `rx_coverage` riusa l’unione degli intervalli TCP e rifiuta buchi, ACK non coperti e ancoraggio iniziale ambiguo. Byte ripetuti e ritrasmissioni lato mittente sono osservabili distinti. Se gli estremi sono incompleti conservare la diagnostica e rinunciare al confronto integrale.
- La proiezione `classic` lascia la fonte senza attestazione. Il confronto F5 riguarda solo T0 senza cattura F2.5, con le verifiche esterne e la procedura originale di `f5_84`. La fixture ARM926 sintetizza poll T0 a budget zero e record F2.5 su chiamate indipendenti. Non usare questa coppia per misurare perturbazione o attribuire lavoro a un poll reale.

Per annullare il solo esperimento software tornare alla revisione precedente del simulatore. Conservare estratti e grezzi. L’avvio e il ritorno fisici restano di competenza del custode.
