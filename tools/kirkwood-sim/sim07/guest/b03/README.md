# B03 · GET SMB e check RAID1 nello stesso guest

Il servizio SMB della P4 ha consegnato cinque GET da 49 MiB con una sola richiesta in volo. A check attivo il limite di 1 MiB ha dato un GET più lungo e un massimo intervallo di consegna più breve rispetto a 8 MiB. Il lavoro MD è avanzato in entrambi i casi. Una sola sessione, senza taratura, non basta per scegliere un limite globale.

## Ricalcolo pubblico

Da questa directory con Python 3.11 o successivo, indicare in `JSON` il percorso del pacchetto pubblicato e verificarne l'impronta nel dossier. Questi comandi non avviano QEMU.

```sh
python3 -B reduce.py "$JSON"
python3 -B verify.py "$JSON"
```

La riduzione controlla il profilo di ogni GET, stati, configurazione, dimensioni, ordine, completamento e copertura MD. Ricostruisce le richieste dalle righe della traccia, misura la profondità fra il ritorno di submit incluso e quello di recv escluso e confronta le cinque finestre con quelle depositate. I controlli negativi coprono anche un check fermo, un membro degradato, il mancato ritorno e il digest errato.

Il JSON conserva tutte le colonne della traccia con i tempi monotoni del PC in ns relativi all'inizio di ciascun GET. Le righe di `windows` sono ordinate per offset. Il primo intervallo va da inizio GET a completamento del primo sink. Seguono le differenze fra completamenti di sink consecutivi. La soglia è inclusiva a 500 ms. La durata include la coda da ultimo sink a fine GET, riportata a parte. Il sink del client è la scrittura del file locale. Sono distinti il tempo di risposta di una READ e il tempo fra due consegne.

`before.md`, `after.md` e `restore.md` delimitano le letture di quattro attributi sysfs con lo stesso orologio. I campi di `status` sono sync_action, sync_completed in settori da 512 B, degraded e mismatch_cnt. Il delta di sync_completed comprende i margini prima e dopo il GET. Non indica il progresso entro una singola pausa. La riga `edges` registra CPU globale del guest in tick e MemAvailable in KiB ai bordi esterni. Include anche gli osservatori. Sul PC si conservano i digest originali dei CSV, le ricevute e il controllo della partizione. Il Tree ID, i dati di accesso sintetici e i percorsi locali sono esclusi dalla pubblicazione. La verifica del Tree ID unico e delle impronte dei CSV richiede il deposito privato.

## Composizione e limiti

- P4 di partenza `a9cf1df4`, copia effimera con la fixture di ammissione RAID del banco. Linux 6.12.119-arm926-md-lab, VersatilePB, ARM926, 256 MiB e 8139cp virtuale. Usernet ristretto e soli inoltri loopback. Il server è `/usr/sbin/smbd` del guest. Nessuna attestazione di percorso S1, CESA, temporizzazioni Marvell o ritrasmissioni TCP.
- File di zeri su ext4 e RAID1 Linux, metadata 1.0, due membri virtuali sparsi da 512 MiB. Immagini e destinazione client in directory di lavoro locale. Nessuna cattura pcap. Il supporto host differisce dalla tmpfs del lotto 86. Nessun azzeramento delle cache tra GET.
- Un solo avvio. Ordine 8 MiB idle, 1 MiB idle, 1 MiB check, 8 MiB check, 8 MiB idle. Ogni volta si riavvia il servizio, si verifica il digest del modello di configurazione e si usa una nuova connessione cifrata. Client Linux qualificato 4.23.6 Ubuntu 2.4, buffer esplicito 1.048.576 B in tutti i casi. A 8 MiB si osservano sei risposte piene e una da 1 MiB. A 1 MiB si osservano 49 risposte piene.
- Ogni check viene avviato da idle con sync_speed_max a 32768 KiB/s. Si attende un secondo prima dei bordi. Si esige il progresso con check ancora in corso, poi si attende idle e si restituisce a system il tetto di velocità. Zero degrado e mismatch ai bordi e dopo il ritorno. Il valore configurato è un limite del meccanismo MD e non una velocità garantita su finestre brevi.

## Nuova esecuzione nel laboratorio privato

Richiede le basi QK-01 e gli archivi qualificati ETH-06 83 e 86 nel layout della macchina di laboratorio, comprese le librerie abbinate del client. Il sorgente riprende il driver composto `g1.py` di 86, l'ordine delle letture MD di 83 e il costruttore GPT del banco release. La copia non alloca le pagine di soli zeri. Il sistema di prova controlla l'identità della partizione prima e dopo il guest. I file temporanei vengono ritirati in uscita. I limiti di occupazione si verificano su campioni del numero di blocchi allocati. Il picco istantaneo non è misurato.

Dalla radice candidata usata dal laboratorio, dopo la verifica locale del client e a PC libero, fornire in `SRC` la directory di questi script e in `OUT` una directory nuova sotto `out/lab-results/sim-07`. Il responsabile riceve il solo digest del confronto predefinito. Il primo passo prepara il piano. Il secondo esegue un nuovo lotto solo dopo il coordinamento del banco. Usare Python senza ottimizzazioni per mantenere le asserzioni storiche.

```sh
umask 077
mkdir "$OUT"
export TMPDIR="$OUT"
PY="$PWD/out/smb-191-server/env/bin/python"
PIN=$("$PY" -B "$SRC/runner.py" plan --out "$OUT" --freeze-sha256 "$FREEZE")
nice -n 10 timeout -k 10 220 "$PY" -B "$SRC/runner.py" run --out "$OUT" \
  --freeze-sha256 "$FREEZE" --plan-sha256 "$PIN" > "$OUT/run.log" 2>&1
rc=$?
printf '%s\n' "$rc" > "$OUT/run.rc"
test "$rc" = 0 && python3 -B "$SRC/reduce.py" "$OUT" > "$JSON"
```

Nel lotto originale il primo controllo locale ha rifiutato il confronto fra tuple e liste JSON prima di creare il guest. La correzione normalizza l'ordine in liste. Il piano iniziale `d0966418` e quello operativo `bc0b640e` differiscono solo nell'impronta dell'adattatore. Driver composto `81e8522a` invariato, un solo boot e nessun GET ripetuto. Conservare un eventuale arresto separatamente e non riusare i dati per una nuova validazione indipendente.
