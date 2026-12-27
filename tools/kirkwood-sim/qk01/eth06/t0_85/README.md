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

## Verifica delle ricevute fisiche

Sui soli archivi del custode, da QK-01, con `B` radice delle prove B di ETH-06 e `ARCHIVE` archivio storico indicato sopra, si possono ripetere questi controlli senza accesso ai dispositivi.

```sh
python3 -B -m eth06.t0_85.physical "$B" "$ARCHIVE"
python3 -B -m eth06.t0_85.evidence "$B/network-repeats"
python3 -B -m unittest eth06.t0_85.test_evidence eth06.t0_85.test_turn
```

`physical` verifica le impronte delle ricevute di custodia e del passaggio a QTS, legge le coppie NOR archiviate e confronta l’intera andata contro la coppia prevista. Per la USB si basa sulla ricevuta della doppia acquisizione con rilettura esterna. Il confronto con RC11 non misura gli effetti di un singolo recupero vendor. Nel rapporto RAID la dicitura ereditata `storage diskless` accompagna i conteggi delle porte anche dopo il reinserimento. Usare le righe specifiche di presenza e salute MD e il risultato del programma abbinato.

`evidence` rilegge i gruppi B e C dei quattro blocchi storici F1 nei due versi. Controlla prima i digest delle coppie, poi clock, dose, sovrapposizione, MSS e contatori CPU e IRQ contro le riduzioni archiviate. Per RX controlla anche la compatibilità degli estremi softnet condivisi. Il replay verifica la lettura dei dati. Non consuma una sessione F5.

Dopo la consegna verificare il sigillo dell’intero lotto, la distinta del custode, l’avvio e il profilo. Solo allora chiamare `window.window(root, manifest, item, boot, ifindex, profile, externally_attested=True)` per ogni finestra completa. Passare il dizionario delle impronte relative e la riga del risultato. La funzione restituisce riga per `controls.contrast`, contatori per `gro.proxy` se RX e durate dei controlli. Tenere separati i tempi degli endpoint sul NAS, quelli dei due comandi sul PC e i bordi CPU. Le operazioni di controllo su GE0 possono contribuire agli IRQ e ai poll. L’esportazione delle banche segue il bordo finale. La banca classica conta l’intera porta, F2.5 filtra la tupla prevista. Mantenere mancante il rapporto IPv4 se non è disponibile una finestra dedicata ammissibile.

Conservare ciascun arresto o caso mai iniziato. Un eventuale confronto incompleto OFF → ON → OFF resta escluso dalla quantificazione della perturbazione. Registrare separatamente il verdetto di ogni finestra primaria T0 secondo il [protocollo F5](../f5_84/README.md). Il riduttore non apre le previsioni, non applica correzioni di costo e non interviene sul driver.

## Riprodurre il bilancio del turno 85

Usare Python 3 dalla radice di QK-01 e una destinazione privata nuova. B ha sigillato un’unica sessione di validazione, con sei directory di esecuzione. Il primo tentativo si è fermato prima del traffico. I successivi hanno conservato i risultati precedenti. Il file consolidato fissa le 17 posizioni, le esclusioni e le impronte di tutti i manifesti. Nessun programma qui descritto esegue il codice del custode.

```sh
python3 -B -m eth06.t0_85.reduce85 "$B/vendor85" "$OUT"
```

Confrontare la ricevuta privata con la copia sigillata. La proiezione conserva solo i quattro casi primari per il confronto F5 e registra gli altri separatamente. La guardia attesta la copertura con due serie di campioni e le loro scadenze. I gruppi estratti prima del rilascio, le ricevute di rientro e le impronte vanno verificati insieme. Una finestra non ammissibile per cadenza rimane fuori dal punteggio. Il ritardo già accumulato al completamento di ciascun MiB è un limite inferiore al massimo ritardo di inizio del blocco successivo. Escludere l’ultimo MiB dal calcolo perché non c’è un blocco successivo.

Il confronto è già stato eseguito una volta con il comando `review` di [F5](../f5_84/README.md), il commit congelato indicato in `reduce85.BASE`, il digest `reduce85.FORECAST` e il registro privato precedente. Per verificare l’estratto usare il risultato originale conservato `review-private.json` in `OUT`. Non registrare di nuovo il lotto né usare il registro aggiornato per ritentare la validazione.

```sh
python3 -B -m eth06.t0_85.report85 "$B/vendor85" "$OUT"
```

Il rapporto esporta i risultati senza inventario degli avvii. Per il solo RX misto legge tutti gli eventi della banca e calcola percentili al rango superiore, istogrammi e conteggi dei poll con dati della tupla. Separare i conteggi della porta, i segmenti TCP e i passaggi in softnet. Non usare il rapporto tra segmenti e poll come misura GRO. I dati pubblici permettono di ricontrollare le differenze e gli errori. La riproduzione dalle ricevute di origine richiede gli archivi privati.

### Quale ACK segue la fine di ciascun blocco da 64 KiB?

Dopo il confronto congelato, il comando seguente legge la sola finestra fisica 7 già acquisita. Non serve un nuovo trasferimento.

```sh
python3 -B -m eth06.t0_85.ack85 "$B/vendor85" "$OUT/ack.json"
```

Per ciascuna delle 512 scritture si usa il primo segmento RX che termina esattamente sul confine e il primo ACK cumulativo TX che lo copre. In questa traccia sono verificabili tutti i confini. Conservare il primo arrivo anche in presenza di un duplicato. Il riduttore rifiuta buchi, sovrapposizioni parziali, ACK che saltano il confine e regressioni di tempo. Rango intero superiore per i percentili. L'intervallo comprende il percorso locale da prima di GRO all'ingresso del driver in TX. Non identifica istanti sul cavo o timer del peer. L'analisi è esplorativa, senza riutilizzo della validazione.
