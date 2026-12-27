# QK-01 · Quiete dei servizi r5

Il replay pubblico usa solo dati anonimi e la libreria standard di Python. Dalla directory `tools/kirkwood-sim/qk01` eseguire

```sh
E=../../../wiki/docs/testing/evidence/eth06
V="$E/idle-v1"
python3 -B -m eth06.observer.idle.replay "$V/traces.json" "$E/observer-v2/ordinary.json" | cmp - "$V/replay.json"
python3 -B -m unittest test_eth06_idle
```

`replay.schedule(clock, case, on_batch, offset_ns=0)` inserisce nel calendario di SIM-05 il numero di creazioni per famiglia alla fine di ogni secondo. Il callback riceve gruppo e conteggio. Le durate del guest restano fuori dalla domanda CPU. Il calendario conserva la fase tra servizi con risoluzione di un secondo. Non usare questa aggregazione per ricostruire gli ACK o la durata di singole pause.

## Rigenerare in laboratorio

Servono la p1 archiviata indicata da `inputs.json`, la toolchain ARM, il build ARM926 di riferimento con il suo albero Linux 6.12.119 e le dipendenze sigillate di QK-01, oltre a OpenSSL ed e2fsprogs. Lavorare senza privilegi, con percorsi assoluti senza spazi su un disco di lavoro. Impostare `LAB` sulla radice degli artefatti QK, `P1` sul file immagine originale e `CC` sul gcc ARM con prefisso della toolchain. Definire `QK_IDLE_CIDR` come una rete sintetica RFC1918 /24 distinta da quella del banco. La politica web richiede una LAN privata. Il segmento virtuale ha una sola scheda RTL8139 e nessuna uscita. I file init, extras, web, auto, nfs ed end sono esclusivamente per la macchina virtuale.

```bash
set -eu
umask 077
E=../../../wiki/docs/testing/evidence/eth06
export Q="$PWD" LAB P1 CC QK_IDLE_CIDR
export K0="$LAB/lab-results/xor-physical-01/b/guest-build-02"
I=$(mktemp -d "$LAB/idle.XXXXXXXX")
export I K="$I/kernel"
D=eth06/observer/idle
bash "$D/build-meter.sh"
python3 -B "$D/compose.py" "$I/simple"
python3 -B "$D/matrix.py" "$I/simple" "$I/run" 4
python3 -B "$D/compose.py" "$I/auto" --auto
mkdir "$I/second"
for spec in full:2047:3 only-web:32:3 faster:2047:2; do
    IFS=: read -r name mask shift <<< "$spec"
    bash "$D/launch.sh" "$I/auto" "$I/second/$name" "$mask" 300 36000 "$shift"
done
python3 -B -m eth06.observer.idle.reduce "$I/run" "$I/second" >"$I/traces.json"
python3 -B -m eth06.observer.idle.replay "$I/traces.json" "$E/observer-v2/ordinary.json" >"$I/replay.json"
```

Conservare localmente le impronte e i grezzi. Ritirare chiavi temporanee e immagini di lavoro che le contengono dopo l'estrazione. Non aspettarsi hash identici tra avvii. Il certificato è effimero, l'ordine degli eventi dipende anche dalla fase di avvio e dalla configurazione di icount. Le impronte delle due versioni di acquisizione precedono la parametrizzazione della rete sintetica e i controlli aggiuntivi di ingresso degli script guest. Il binario di pilotaggio ricostruito è stato confrontato byte per byte e la versione pubblica ha superato un avvio di controllo di 35 secondi.

## Cosa misura la matrice

Ogni condizione parte da una copia nuova con due membri RAID virtuali e un terzo disco virtuale per lo stato. Il modulo UP riserva 350.000 record da 48 byte. La saturazione invalida l'estrazione. A 16 secondi dal lancio dei servizi il PID 1 apre una serie di finestre annidate. Il riduttore richiede i sei marcatori, lo stesso insieme di radici vivo a fine misura, tempi entro 100 ms dal nominale, eventi monotoni e coincidenza fra creazioni e differenze del campo processes di /proc/stat. La coda di 3 s segue la finestra di 8 s. Gli altri estremi sono 30, 60 e 300 s.

- `windows` contiene per servizio nuovi processi, nuovi thread, exec riusciti, risvegli sched_wakeup, uscite dalla CPU e nanosecondi di esecuzione guest. Le categorie F e T separano capigruppo e altri thread allo stesso tracepoint di creazione, senza distinguere le syscall fork, vfork e clone. Un processo può cambiare immagine più volte.
- La parentela è registrata alla nascita. Gli eseguibili specializzati spostano l'intero PID e il suo sottoalbero nella categoria più specifica. Per esempio timeout seguito da qcontrol-chassis conta una sola creazione in pic e due exec. Il nome maintenance è troncato nel record a 23 byte. Le radici precedenti al modulo, PID 1 e i compiti non attribuiti rimangono in other. I processi già presenti all'apertura e nati dopo l'inserimento sono in at_open_processes_threads.
- Il tempo deriva da differenze del contatore sum_exec_runtime al cambio di contesto. Un tratto iniziato prima del bordo può entrare e uno ancora in corso può uscire. Sono tempi della CPU emulata con il modulo attivo, senza correzione per il suo costo. I risvegli escludono sched_wakeup_new. Le distanze fra risvegli sono calcolate entro lo stesso TID e raccolte per gruppo come numero, valore centrale superiore e massimo.
- Ogni ciclo termico completo va dal primo cat dopo le due pubblicazioni mv al successivo punto equivalente. Le quattro colonne sono durata, creazioni termica più PIC, intervallo dalla nascita del processo timeout fino alla sua uscita come qcontrol e byte del comando esadecimale. Il riduttore verifica la composizione di ciascun ciclo. Le attività asincrone di storage sono separate.
- La matrice semplice comprende 11 famiglie, ciascuna da sola e per esclusione, insieme completo ripetuto, controllo vuoto, temperatura, clock, quattro lavori cron da soli e per esclusione, doppia esclusione dei campionatori. Per storage da solo una shell aggiunge un sonno di 30 s tra lanci. Se resta la termica senza campionatore, PID 1 aggiorna la cache sintetica. Cron resta indipendente. La seconda serie sostituisce il controllo web con il ciclo estratto da revival-observer-auto in tre configurazioni.
- `birth_bins` raggruppa le creazioni per secondo nominale a partire dal primo marcatore. Lo scarto terminale resta nell'ultima classe. Per i risultati delle finestre fanno fede i marcatori effettivi. Lo scorrimento su 290 posizioni è descrittivo e include finestre sovrapposte. Il filtro supplementare esclude le posizioni con creazioni nelle famiglie storage e cron_health. Non osserva direttamente il rinnovo della cache.

Il [dossier](../../../../../../wiki/docs/testing/eth06.md#quiete-dei-servizi-r5-in-qemu) documenta configurazioni, limiti e priorità. Nessuna serie allena il modello.

## Uso in SYS-01

Le 24 console di idle-v1 con il gruppo web mostrano entrambi i server al controllo finale. In una nuova serie SYS-01 il lancio simultaneo dei due server di prova ha prodotto un falso duplicato. Il lanciatore guest usa ora due file PID distinti e chiude il descrittore 7 nei figli. In produzione il listener nativo usa già un file PID dedicato. Nessun lotto originario viene sostituito.

La chiamata `analyze(..., fan_reads=True)` è riservata alla variante sperimentale di fan-sensors. Verifica 3 cat per il percorso breve e 5 per il percorso lungo, a parità di letture readlink, pubblicazioni e comando PIC. Il contratto storico rimane quello predefinito. Il modulo replay di idle-v1 rifiuta i nuovi cicli. Il confronto specifico risiede nel [ramo SYS-01](https://github.com/LoreXaI/Revival-OS/tree/f4f1d65c42e7f3d81e6fda787e8acd41bd773411/tools/sys-01).
