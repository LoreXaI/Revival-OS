# RR-LBA · guasto combinato in Virtio-SCSI

**Esito funzionale nel guest ARM926.** Con DIAG V3-TX, anticipo selettivo compilato e RR-LBA incorporata, l'errore di lettura ordinaria arriva a MD su ciascun lato. Il retry torna alla selezione Linux. Le copie della regione dati coincidono dopo il recupero. Questo isola la sequenza dal percorso Symbios del precedente Oops. Non identifica la causa ultima dell'Oops, non verifica l'inserimento di un modulo sul NAS e non stima la velocità dei dischi.

## Che cosa distingue le prove

Linux 6.12.119 su VersatilePB, controller delle quattro unità sintetiche Virtio-SCSI, rete assente. RAID1 MD0 con due membri, metadata 1.0, LDMIA-U, dati inizialmente a zero. Il parametro parte da 0, passa a 4096 KiB e torna a 0. Anticipo MD azzerato durante il guasto e poi ripristinato. La ricetta imposta e rilegge `rotational=1` su tutti e quattro i dispositivi prima della creazione. Questo esercita il controllo di ammissibilità. La meccanica HDD rimane esterna.

| Avvii | Cosa si osserva |
|---|---|
| g05 e g06 | Un errore READ per avvio su sdb o sdc. La sonda mostra RR 0 o 1 sul primo accesso, −1 sul retry, in degradazione e in ricostruzione. Torna a 0 o 1 sul volume sano, poi −1 alla disattivazione. |
| g08 e g09 | Stesse ricette in ordine inverso e kernel senza sonda. Verificano errore, contenuto, recupero e riapertura. La scelta interna non è direttamente osservabile. |
| g10 | Dopo il guasto READ su sdb e la rimozione esplicita, un WRITE EIO persistente raggiunge il primo ricambio sdd3. Il dato sulla copia superstite è corretto, il blocco di sdd3 contiene zeri. Secondo recupero su sde3. |
| g11 | Come g10, con ulteriore lettura diretta da MD prima della rimozione di sdd3. Contenuto corretto, `rr=-1 degraded=0 recovery=0`. La selezione RR è nuovamente osservata soltanto dopo la sostituzione. |

I primi accessi usano 4096 byte con O_DIRECT agli LBA MD 32768 e 130816, pari ai settori 34816 e 132864 dei dispositivi. La regola blkdebug READ scatta una sola volta. La console ripete l'errore tramite dmesg. Contiamo un evento consegnato per tipo, evitando di dedurre la consegna dalle sole regole o dal trace QEMU. In RW, la riga di reindirizzamento può citare anche il dispositivo iniziale. La sonda vede il ritorno del selettore RR prima della politica nativa. Non ricostruisce tutte le letture interne del recupero.

In g10 e g11, malgrado `[UU]`, sdd3 risulta `in_sync,write_error,want_replacement` con 15 intervalli contigui di 128 settori da 512 B, da 32768 incluso a 34688 escluso. Un blocco da 4 KiB è letto direttamente da ciascun membro prima della rimozione. Il controllo riguarda il primo blocco di tale intervallo. La richiesta successiva su MD in g11 verifica il ripiego con queste condizioni compresenti, senza distinguere quale veto abbia prevalso. La sequenza impone esplicitamente fail, remove e add. Il secondo recupero non è un automatismo dimostrato.

Per tutti i casi ammessi, check a differenze nulle e digest dei 130944 settori dati di ciascun membro superstite prima di mkfs. Il riduttore ricrea il blocco dalla formula del generatore in run.py e calcola il digest atteso sull'intera estensione. Seguono ext4, confronto del payload dopo scrittura, dopo rimontaggio e dopo riassemblaggio in sola lettura, e2fsck e arresto MD. Non si dimostra persistenza di un filesystem preesistente attraverso il guasto.

Sono conservati separatamente g01/g02, letture RO con recovery già attivo, g03 con ipotesi eccessiva sul destinatario del retry e g07 con ipotesi errata di degradazione obbligatoria all'errore WRITE. Nessun g04 o g12. La combinazione WRITE e ricambio è stata verificata soltanto con la sonda.

## Replay senza avviare guest

Dalla directory `tools/kirkwood-sim/diagv3`, con il deposito privato originale in `OUT` (radice relativa `diag-v3/c/rr-final` del laboratorio), `TMPDIR` privato su tmpfs e `E` directory degli allegati `wiki/docs/testing/evidence/diag-v3/v2`:

```sh
nice -n 19 python3 -B virtio/verify.py "$OUT" "$E/virtio.json"
```

Il comando rigenera l'estratto con reduce.py e confronta i byte, controlla i sigilli delle prove, rigenera i file delle sei ricette in una directory temporanea e verifica 18 mutazioni negative in memoria sotto il controllo dei digest. Il deposito contiene console, manifest di avvio e chiusura, opzioni, script generati, registri host e tracce QEMU per i casi WRITE. La ricevuta pubblica riporta impronte e risultati. I soli allegati non consentono il replay dei log privati.

## Riproduzione futura su dati sintetici

Il riavvio è distinto dal replay. Servono la base guest TX sigillata di C in `BASE`, l'ambiente di cross-compilazione HR di A, il laboratorio OPT-01/02 intatto, `R` radice Revival e `RUN` directory privata nuova su tmpfs. Predisporre in `RUN` le directory tools/raid1-opt-01/guest, tools/raid1-opt-02/guest, buildroot/full-system e buildroot/phase5 dall'archivio Git `11f62d77d875f4bd9d5f309120771cd2bef9480f`, con i percorsi relativi intatti. Non spostare né riusare i prodotti originali come output. Usare il percorso lessicale della base originaria per la rilocazione.

```sh
set -eu
umask 077
export TMPDIR="$RUN"
nice -n 19 python3 -B virtio/build.py "$BASE" "$RUN/trace" trace
nice -n 19 python3 -B virtio/build.py "$BASE" "$RUN/plain" plain
```

Confrontare prima i due build.json con builds nella ricevuta. La variazione di percorsi o toolchain può produrre un nuovo pin, da esaminare separatamente. Per replicare una ricetta corrente usare il kernel già verificato del profilo scelto. Esempio g11, con `pin` pari a builds.trace.kernel nella ricevuta:

```sh
nice -n 19 python3 -B virtio/recipe.py "$RUN/test-g11" 0 rw 1
nice -n 19 python3 -B "$RUN/test-g11/retry.py" "$R/out" \
    "$RUN/tools/raid1-opt-02/guest" "$RUN/trace/obj/arch/arm/boot" \
    "$RUN/log-g11" "$pin"
```

Per g05/g06 e g08/g09 usare rispettivamente i lati 0/1 e 1/0, il profilo corrispondente e l'ultimo argomento 0 nella generazione. Per g10 usare la ricetta storica custodita, verificata da verify.py sottraendo la lettura ulteriore alla g11. Non eseguire gli script shell del guest sul PC. Nessun accesso al banco o autorizzazione alla sostituzione di moduli.
