# SIM-07B · B05 · GET SMB da RAM con controllo RAID1

B05 varia il tetto di avanzamento del controllo MD a READ costante. Misura il carico del guest durante l'avvio del controllo e durante il GET. Il confronto con i due periodi idle comprende l'effetto del tempo e dell'ordine. Una sessione virtuale con una sola osservazione per tetto può smentire una previsione e quantificare l'errore nel guest. La soglia ottimale sul Kirkwood resta da verificare.

Il riferimento [B04](../../sim07/guest/b04/README.md) ha già distinto tmpfs ed ext4 e confermato in RAM una maggiore regolarità delle consegne a 1 MiB. Qui si riutilizzano il relativo driver e i controlli [B03](../../sim07/guest/b03/README.md), con un piano separato e cinque GET cifrati da 49 MiB. Linux ARM926 6.12.119 su VersatilePB con 256 MiB, usernet ristretto su loopback, RAID1 metadata 1.0 su due membri virtuali sparsi da 512 MiB. Stesso servizio SMB della P4 su root effimera di laboratorio, sorgente tmpfs noswap, buffer del client 1 MiB e 49 READ da 1 MiB, profondità verificata uno. Nessun NAS, cattura o misura di CESA. Il modello 8139cp e le temporizzazioni dell'host limitano la trasferibilità.

## Riproduzione pubblica senza avviare il guest

Da questa directory, con Python 3.11 o successivo, fornire in `JSON` l'estratto pubblico B05 e verificarne l'impronta nel dossier.

```sh
python3 -B reduce.py "$JSON"
python3 -B verify.py "$JSON"
```

Il piano conserva il digest del congelamento. L'ordine è riposo, controlli con tetto 8192, 32768 e 16384 KiB/s, riposo. Si riavvia Samba e si attesta la configurazione prima di ogni caso. Tra i controlli si attende il ritorno idle, con limite di attesa di 80 passi da un secondo, e si ripristina il tetto system. Si verificano la partizione originale, il rilascio del mount e del modello di configurazione. Il file pubblico esclude i dati di accesso sintetici, i percorsi host e gli identificativi degli alberi SMB. La verifica del Tree ID e dei digest dei CSV richiede il deposito privato.

Per ogni `source.runs[i]` le letture avvengono al bordo iniziale idle (`pre.md`), al termine di cinque secondi di attesa più controlli (`before.md`) e dopo il ritorno del GET (`after.md`). In presenza di controllo si aggiunge `restore.md` dopo il ritorno. Nessuna osservazione supplementare durante il GET.

- `start_ns` ed `end_ns` delimitano sul PC la lettura seriale, relativamente all'inizio del GET, come nella traccia SMB. `uptime_s` è il tempo guest letto nella stessa operazione. I contatori sono sequenziali e includono l'effetto degli osservatori, le altre attività e i margini ai bordi.
- `status` contiene sync_action, sync_completed, degraded e mismatch_cnt. `speed_max` riporta il tetto effettivamente letto e il suo ambito locale o di sistema. Il tetto MD può essere superato per intervalli brevi.
- `sdb_stat` e `sdc_stat` conservano i 17 campi sysfs di ciascun disco. Il terzo campo conta i settori letti da 512 byte per membro, incluse altre eventuali letture. Sommarli misura il lavoro dei due membri, distinto dal progresso logico di MD. Si verifica l'avanzamento delle letture su entrambi durante il GET con check attivo. Il progresso logico è pubblicato a scatti. Se resta fermo si indica `member_only` e si lascia aperto il progresso logico. Se diminuisce si rifiuta il caso.
- `cpu_ticks` conserva i primi otto campi della riga cpu globale di /proc/stat in tick guest. `busy_ticks` esclude idle e iowait. In `windows` i delta da pre a before (`lead`) e da before ad after (`surrounding_get`) non si sovrappongono. La fase iniziale include l'eventuale avvio di MD. Il tempo di controllo non si somma alla durata del GET. I contatori globali non identificano il consumo di un singolo servizio.

## Procedura privata

Richiede i medesimi ingressi di B04. Dalla radice principale, dopo verifica del client e delle librerie secondo local/BUILD.md e a PC libero, usare `SRC` per questa directory, `FREEZE` per il digest del piano congelato, `OUT` per una destinazione nuova sotto out/lab-results/sim-07b/guest. La sessione originaria sim07b-arm926-b05 è monouso. Le etichette interne b03 sono mantenute solo per riusare i lettori originali.

```sh
umask 077
mkdir "$OUT"
export TMPDIR="$OUT"
PY="$PWD/out/smb-191-server/env/bin/python"
PIN=$("$PY" -B "$SRC/runner.py" plan --out "$OUT" --freeze-sha256 "$FREEZE")
nice -n 10 timeout -k 10 300 "$PY" -B "$SRC/runner.py" run --out "$OUT" \
  --freeze-sha256 "$FREEZE" --plan-sha256 "$PIN" > "$OUT/run.log" 2>&1
rc=$?
printf '%s\n' "$rc" > "$OUT/run.rc"
test "$rc" = 0 && python3 -B "$SRC/reduce.py" "$OUT" > "$JSON"
```
