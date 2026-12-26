# ETH-06 F3.4 · Oggetto allocato e destinazione Linux

La prova locale controlla le due estremità del caso da 4 GiB + 1 MiB. Il
contenuto riproduce il GET già eseguito con file sparso in ARM926. I tre
intervalli marcati rendono distinguibili i confini. Due porzioni interamente
a zero scambiate fra loro lascerebbero invariato il digest. Per attestare
l’ordine delle richieste servono anche offset e lunghezze del client.

## Replica locale

Da `tools/kirkwood-sim/qk01`, con compilatore ARM Linux e percorsi assoluti.
Scegliere una destinazione nuova su ext4 locale con almeno 13 GiB liberi,
fuori dal repository tracciato. Il replay usa un solo file grande per volta
e lo rimuove al termine di ciascuna fase. Nessuna risorsa di rete.

```sh
"$CC" -std=c11 -O2 -Wall -Wextra -Werror -static -march=armv5te -marm \
  -mfloat-abi=soft -s eth06/sustained/long_source.c -o "$LAB/long-source-arm"
python3 -B -m eth06.sustained.replay_long "$LAB/full-01" "$QEMU_ARM" \
  "$LAB/long-source-arm" > "$LAB/full-01.json"
python3 -B -m unittest discover -s eth06/sustained -t .
```

Confrontare dimensione, prima lacuna, digest e sequenza dei progressi.
L’allocazione fisica oltre la dimensione, le durate, il numero di letture
e l’impronta delle marche temporali dipendono dalla sessione.

- Il generatore ARM accetta solo un descrittore regolare vuoto a offset zero,
  singolo collegamento, senza append. Scrive in sequenza, sincronizza il file,
  controlla identità, dimensione e blocchi e chiude. La verifica locale
  indipendente rilegge l’intero contenuto e verifica SEEK_HOLE.
- Un produttore Python indipendente invia alla pipe gli stessi byte. Il
  consumatore crea in esclusiva `payload` in una directory privata nuova.
  `receive(directory, source_fd, finish, emit, receipt)` lascia la proprietà
  del descrittore di ingresso al chiamante. Il supervisore esterno garantisce
  scadenza, interruzione, attesa del processo e conservazione dell’esito anche
  incompleto. `finish()` aspetta il produttore e ne restituisce il codice.
  `emit(event, cumulative_bytes, monotonic_ns)` segnala con eccezione ogni
  mancata consegna.
- APP_BEGIN precede il consumo. PROGRESS segue la scrittura locale di ogni
  MiB intero. Il tempo associato è quello del ritorno di write. Il calcolo
  del digest e l’invio degli eventi possono ritardare la lettura seguente.
  TRANSFER_DONE richiede EOF, esito positivo del produttore, digest del flusso,
  fsync, chiusura e verifica finale del file. La rilettura indipendente del
  file completa il verdetto di integrità fuori dal trasferimento. Nessun
  avanzamento durante la sincronizzazione o il rientro.
- Il registro privato conserva per ogni lettura inizio, fine, fine scrittura
  e byte cumulativi. Il riduttore misura separatamente le due serie di
  consegne. Il tempo successivo all’ultima scrittura è escluso da entrambe.
  Una lettura della pipe non identifica una READ SMB o un pacchetto.

## Passaggio al banco

La fixture non è un esecutore per il NAS. Prima del trasferimento fisico
servono autorizzazione esplicita sul volume, area sintetica isolata,
spazio e stato verificati, oggetto nuovo aperto in esclusiva e rimozione
limitata all’identità creata. Tener separati produzione, verifica iniziale,
carico e rientro. Qualificare durata e contatori del guardiano, controllo
dei dischi attivi, visibilità dei soli dati sintetici e rientro autonomo.
Conservare il digest finale indipendente, con un suo tempo. Una traccia
F2.5 che termina a capienza esaurita non copre il GET intero.
