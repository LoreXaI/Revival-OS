# RC-INT-01 · Verifica indipendente A3

La prova usa le p1 da 128 MiB **rev2**. La prima estrazione conteneva il crontab storico incompleto. I risultati della prima estrazione non entrano nelle matrici. Una nuova misura sul NAS resta di competenza di B.

## Cosa dimostra ogni prova

- Le patch 0008 e 0009 sono già nella base. Gli estratti sono letti dai sorgenti della build R0, senza riapplicazione. La fixture di contabilità usa i dati simulati del kernel originale e di quello integrato, su ARM926 e su host con jiffies larghi. Il confronto del check usa contatori simulati e helper di Linux 6.18.68 su ARM32, include la deviazione verso il codice storico per altre azioni e per le altre condizioni escluse. Le decisioni software non misurano il tempo di servizio dei dischi.
- Il primario interrotto due volte e il RAID1 con consenso termico ritardato riutilizzano la VM di recupero ufficiale con kernel dedicato. La prova usa i programmi di ripristino della candidata, sostituti dei servizi e SMART sintetico. I due ingressi BusyBox e libcrypto e gli helper compilati hanno digest registrati. I primi due provengono dalla p1 precedente al ripristino del cron e sono stati confrontati con quelli della rev2. Le due suite Firefox usano gli asset riletti dalla p1 S1 rev2. Nessun browser consulta il NAS.
- La matrice MD usa il kernel ARM926 ricompilato dal sorgente condiviso e un albero di moduli guest dedicato per ogni profilo. La p1 esatta viene aperta in snapshot SCSI, in sola lettura. Il volume dei moduli viene montato su `/lib/modules` nella VM. S1 usa il kernel guest BASE senza DMADEVICES. X0 e X1 usano OFF e ON rispettivamente. Solo fra OFF e ON cambia una singola opzione risolta, `CONFIG_ASYNC_TX_DMA`. La classe DMA è assente in BASE e vuota su OFF e ON. Il report registra le differenze da BASE. Non si caricano moduli Kirkwood nella VM.
- Le dodici geometrie sono quelle dell'archivio MD, compresa RAID1 metadata 1.0. Ogni avvio usa dischi temporanei nuovi. Le prove verificano scritture complete e parziali, lettura diretta, SHA-256, e2fsck e riassemblaggio in sola lettura ove applicabile. Due RAID5 e un RAID6 includono la lettura degradata e la sostituzione di uno o due membri. I controlli indipendenti riconciliano i contatori, i membri di ricambio e gli hash del generatore.
- Il distinto kernel ARM926 con EHCI integrato avvia p1 come `/dev/sda1` con `init=/bin/sh`. Si controllano gli indici dei moduli LCD, `revival-state start/require`, il marcatore persistente su p2 sintetica, il digest della tabella dei quattro job, la presenza dei comandi e l'avvio e arresto effettivi di S50crond. Questo non prova le scadenze reali, il passaggio da RootFS1 sulla macchina o l'avvio completo dei servizi.
- La prova di soccorso riusa il runner firmato con l'adattamento r4 già esistente. Corregge nella sola fixture il percorso di stato, la posizione delle chiavi di prova e i formati Samba attesi 2/2. Usa chiavi effimere. La verifica RSA negativa precede prepare/preflight su una copia. Installazione e rollback lavorano sulle p1 esatte, confrontano la rilettura di p1, p2 e GPT e, dopo il ritorno, l'intero disco. Il kernel guest di soccorso usa la propria release. Non attesta le firme del banco, il mezzo fisico o il recupero NOR.

## Samba

La revisione confronta `fc6ddb3` di B con `eca9220` nell'integrazione. La ricetta aggiunge un daemon privato e il suo oggetto condiviso. Il launcher richiede CESA abilitata, verifica i manifest e applica il selettore S1 volatile solo al prossimo avvio del servizio. Nell'immagine S1 il comportamento predefinito resta S0. La sonda di prova in EHCI avvia `smbd --version` e controlla la risoluzione dei tre daemon nel filesystem reale senza listener e senza impostare percorsi del caricatore. Verifica anche il rifiuto della selezione senza il criterio persistente, l'abilitazione, il ritorno e la perdita del solo marcatore S1 al riavvio.

Il replay indipendente da `c881c59` sostituisce **solo** l'impronta di ingresso S0 con quella della rev2. Ricostruisce l'overlay e il normale pacchetto sotto staging con header espliciti. L'oggetto TX è una dipendenza del solo smbd S1. La prova usa il codice reale di fallback sul guest ARM in modalità utente, fixture di errore separate e confronto host. Non dimostra offload Marvell, prestazioni o accettazione fisica. I flag di tracciamento del replay e i percorsi per i suoi eseguibili ABI non costituiscono dipendenze del servizio. I file e le due liste di controllo sono verificati nella p1 finale.

## Riproduzione

Richiede gli ingressi privati di laboratorio descritti dal registro locale, gli oggetti Git `69f765e` e `c881c59`, le quattro immagini con le ricevute JSON di A, il pacchetto S1 di B e sorgenti R0 già preparati fuori dall'albero degli oggetti. Se manca uno di questi ingressi, l'estratto pubblico documenta i risultati ma non sostituisce la ripetizione. Conservare i log in directory private nuove. Usare tmpfs per le immagini temporanee. Eseguire i comandi dalla radice del worktree integrato.

```bash
set -euo pipefail
umask 077
export PYTHONDONTWRITEBYTECODE=1
unset PYTHONOPTIMIZE
T=$PWD/tools/rc-int-01/qualification
P=$(mktemp -d "$LAB/rc-int-a3.XXXXXXXX")
N=$P/final
mkdir "$N"
# ROOTS contiene le quattro ext4 rev2 e i JSON. LAB è la radice out/.
# S0 S1 X0 X1 sono i digest SHA-256 dichiarati, PATCHED la sorgente di R0.
export ROOTS S0 S1 X0 X1
bash "$T/host.sh" "$P/host"
bash "$T/storage.sh" "$LAB" "$P/storage"
bash "$T/md.sh" "$LAB" "$PATCHED" "$P/md"
TARGET_ROOT="$ROOTS/S0.ext4" TARGET_SHA256=$S0 bash "$T/recovery.sh" "$LAB" "$P/recovery"
python3 -B "$T/prepare.py" "$N/adapter"
python3 -B "$T/roots.py" "$LAB/r4-root-md/candidate.ext4" "$ROOTS" "$OVERLAY" \
    "$S0" "$S1" "$X0" "$X1" > "$N/roots.json"
mkdir "$N/ui"
debugfs -R "rdump /usr/share/revival-observer/public $N/ui" "$ROOTS/S1.ext4"
bash "$T/browser.sh" "$N/ui/public" "$N/browser"
bash "$T/samba.sh" "$LAB" "$N/samba" "$ROOTS"
for name in S1 S0 X0 X1; do
    opts=()
    if test "$name" = S1; then opts+=(--samba); fi
    python3 -B "$T/ehci.py" "$LAB" "$ROOTS/$name.ext4" "${!name}" "$N/ehci-$name" "${opts[@]}"
    bash "$T/profile.sh" "$LAB" "$N" "$name" rescue "${!name}" "$S0"
    if test "$name" != S0; then
        JOBS=2 bash "$T/profile.sh" "$LAB" "$N" "$name" build "$PATCHED"
        bash "$T/profile.sh" "$LAB" "$N" "$name" matrix "${!name}"
    fi
done
python3 -B "$T/report.py" "$P" > "$P/report.json"
```

Le opzioni di build e la verifica del profilo sono fissate dalla versione Git dei runner in `prepare.py`. Le variazioni del disco temporaneo, dei log e dei tempi guest rendono specifici di una singola esecuzione gli hash di console, moduli ext4 e risultati di I/O. I limiti attesi sono sui contenuti, gli invarianti e la chiusura. Il riepilogo `--core` riguarda solo la p1 S1 rev2 per il banco principale e può precedere la fine delle prove XOR.

### Controllo dell'estratto pubblico

`python3 -B public/check.py core-report.json` controlla perimetro, identità delle p1, coppia di ritorno, stato dei volumi, domini, profili, copertura e totali. Lo stesso comando accetta il riepilogo completo. Confrontare anche il digest stampato con il riferimento di consegna. L'estratto non sostituisce le console private. La riconciliazione dei log originali richiede `report.py`. Il browser headless ha riportato anche diagnostica interna di Firefox e telemetria di servizio non raggiungibile. Entrambi gli script ufficiali hanno raggiunto il loro verdetto PASS su loopback.

Nella campagna archiviata le build sono state serializzate. Le prove X1, dopo la verifica della configurazione, sono state suddivise in quattro gruppi su immagini snapshot indipendenti. Ciascun gruppo ha eseguito tre delle dodici geometrie. L'ordine di esecuzione non è una misura prestazionale.
