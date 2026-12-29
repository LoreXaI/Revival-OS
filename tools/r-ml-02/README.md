# R-ML-02 · Cosa rimane del beneficio a pari avanzamento?

Laboratorio sintetico ARM926, Linux 6.12.119. [Esito e dati](../../wiki/docs/testing/r-ml-02.md) · [Piano iniziale](PLAN.md) · [Controlli](SUPPLEMENT.md) · [Selezione](RANK.md) · [Diagnostica successiva](PAUSE.md). C coordina la parte offline. Solo A e B possono valutare una futura esposizione separata. Queste immagini non sono firmware. Per il replay con Python 3.11+ e pexpect eseguire dalla radice:

```bash
bash tools/r-ml-02/verify.sh
```

Con storia completa dei rami locali si possono controllare anche la provenienza del codice e l'estrazione dai dati fisici:

```bash
cd tools/r-ml-02
E=../../wiki/docs/testing/evidence/r-ml-02/v1
python3 -B manifest.py "$E" --check
python3 -B bus.py | cmp - "$E/bus.json"
```

## Riprodurre il laboratorio

Riferimenti in [CONTEXT](../r-ml-01/CONTEXT.md). Usare solo una finestra libera dopo la verifica di local/BUILD.md. Dalla directory di questi strumenti, OUT indica la radice privata out del deposito principale. BASE contiene la copia Linux privata realizzata seguendo la [preparazione R-ML-01](../r-ml-01/README.md) fino a ml.sha256 incluso. Il piano eredita le patch 0008 e 0009 e il kernel con 0009 a quattro unità. Ogni build richiede una nuova destinazione e circa 1,8 GiB di sorgenti e oggetti. Verificare anche la quota temporanea. Archiviare moduli, pin e immagine prima di liberare le sole copie temporanee generate. Nel turno effettivo una copia interrotta per quota prima della build headroom è stata scartata. Nessun avvio parziale conteggiato.

```bash
set -euo pipefail
umask 077
X=$(mktemp -d)
TREE=$(mktemp -d)
F=$(mktemp -d)
mkdir "$X"/{panels,pause,replay,public}
nice -n19 bash build.sh "$OUT" "$BASE" "$TREE"
cmp transfer.sha256 "$TREE/transfer.sha256"
nice -n19 bash ../r-ml-01/folio.sh "$OUT" "$BASE" "$F" folio
cmp ../r-ml-01/folio.sha256 "$F/folio.sha256"
nice -n19 python3 -B ../r-ml-01/matched.py "$OUT" "$F" "$X/replay" steady/start steady/return
nice -n19 python3 -B ../r-ml-01/matched.py "$OUT" "$TREE" "$X/replay" light/start light/return
taskset -c 2,3 nice -n19 python3 -B transfer.py "$OUT" "$TREE" "$X/panels" main phase repeat
taskset -c 0,1 nice -n19 python3 -B transfer.py "$OUT" "$TREE" "$X/panels" trace gate
```

[Qualifica funzionale e memoria](safety/README.md), [scrittori e protocolli](mixed/README.md), [ipotesi di recupero](recovery/README.md), [worker](recovery/WORKER.md), [fase temporale](tails/README.md), [precedenti](tails/PREVIOUS.md) e [kit RAM2](arm/README.md) contengono ingressi e procedure specifiche. Rientro per ogni avvio tramite spegnimento QEMU e rimozione dei dischi sintetici a fine processo. Nessuna risorsa persistente sul NAS. Il runner verifica STOP prima degli avvii. Conservarne ricevute e console. Ulteriori repliche costituiscono nuovi lotti, escludere un avvio corrotto preservandolo a parte. Il ramo non interviene sul caricamento moduli della 96.

## Ripetere le controprove sulle pause

Questi controlli proseguono dopo il congelamento. Ogni nuovo pannello usa due avvii simmetrici per helper. Eseguire i comandi in sequenza su una macchina libera. Nel turno originale alcuni gruppi usavano core disgiunti contemporaneamente, con possibile contesa sull'host. La prima serie 2/3 usava CPU 6,7, la conferma 2,3. Anche dispatch usava 6,7. Le altre serie usavano 2,3. Non stimare tempi fisici dal TCG.

```bash
taskset -c 2,3 nice -n19 python3 -B pause.py "$OUT" "$TREE" "$X/pause" again pace native
for v in small worker dispatch headroom;do
    t=$(mktemp -d)
    case "$v" in
      small) b=small; modes="small compact peer confirm" ;;
      headroom) b=small; modes="headroom verify bounded" ;;
      worker) b=worker; modes="work shift" ;;
      dispatch) b=worker; modes="dispatch" ;;
    esac
    nice -n19 bash "$b.sh" "$OUT" "$TREE" "$t" "$v"
    cmp "$v.sha256" "$t/$v.sha256"
    taskset -c 2,3 nice -n19 python3 -B pause.py "$OUT" "$t" "$X/pause" $modes
done
```

[workers.py](workers.py) segna entrate e uscite del worker md0_raid1, elaborazione, cond_resched e sonni espliciti. [dispatch.py](dispatch.py) aggiunge identificazione dell'idle ed eventi della lettura su disco virtuale. L'associazione è limitata a un lettore sincrono, minor 16 o 32 su disco e partizione 3, settore assoluto in 24 bit. Il riduttore richiede una sola sequenza 81–84 corrispondente fra presentazione e ritorno. Non è un identificatore universale. Le finestre tracciate terminano all'uscita dal ciclo di produzione, prima del completamento di tutti i blocchi finali. La distribuzione dei lotti conta solo intervalli completi. Il numero di eventi PAIR è invece verificato fino al termine. Gli ordinali di emissione e completamento sono indipendenti. Il tracciamento non autorizza il riuso del simbolo diagnostico worker08 in produzione.

## Rigenerare le tabelle dalle console

Usare una destinazione nuova per E. Per gli originali X è OUT/lab-results/r-ml-02. Le riduzioni uniscono le serie ammesse per nome, indipendentemente dal loro ordine di esecuzione. Il replay pubblico riparte dalle righe pertinenti, senza console di avvio, root o eseguibili.

```bash
E=$(mktemp -d)
python3 -B control.py "$E" "$X/replay"
python3 -B evaluate.py "$E" "$X/panels"
python3 -B - "$E" "$X/panels" <<'PY'
from evaluate import Path,sys,dump,collect
dump(Path(sys.argv[1])/"gate.json",collect(Path(sys.argv[2]),("gate",)))
PY
python3 -B rank.py "$E"
python3 -B timeline.py "$E" "$X/panels"
python3 -B latency.py "$E" "$X/pause"
python3 -B bus.py > "$E/bus.json"
```

I contatori sono quelli del guest UP. Latenze dal pread al termine della verifica dei byte. Ordine zero per gli indici di latency e results, ordine uno nelle tavole tails. Tick globali occupati su dose MD fissa, comprese le applicazioni. Per il tempo di servizio il primo e ultimo bordo dei membri racchiudono il lettore con costo misurato separatamente. La stima del progresso sottrae i settori ordinari e divide i rimanenti per due. La lettura non atomica degli estremi e i completamenti in volo limitano l'accuratezza. La tolleranza numerica interna di 1e-10 punti sui confronti percentuali evita falsi negativi al confine binario e conserva identici i risultati congelati.

## Come verificare le code e il supporto delle immagini

I [precedenti del block layer](tails/BLOCK.md), la [ricostruzione SCSI](recovery/SCSI.md) e il [timer LSI](tails/LSI.md) motivano la controprova successiva. Nella sequenza seguente usare X su ext4 e RAM sufficiente in /dev/shm. HEADROOM è la directory t del precedente ciclo headroom con zImage 2/5 e moduli attestati. Il suffisso timed abilita strace, da eseguire separatamente. Kernel e immagini degli altri esperimenti restano invariati.

```bash
Q=$(mktemp -d)
nice -n19 bash worker.sh "$OUT" "$TREE" "$Q" queueprobe
cmp queueprobe.sha256 "$Q/queueprobe.sha256"
mkdir -p "$X/back" "$X/second/timed" "$X/ramcontrol"
taskset -c 2,3 nice -n19 python3 -B backend.py "$OUT" "$Q" "$X/back" file-start ram-start ram-return file-return
taskset -c 2,3 nice -n19 python3 -B backend.py "$OUT" "$Q" "$X/second/timed" file-start ram-start
taskset -c 2,3 nice -n19 python3 -B ramcontrol.py "$OUT" "$HEADROOM" "$X/ramcontrol" headroom
python3 -B queues.py "$E" "$X"
python3 -B tails/sliding.py "$E" > "$E/sliding.json"
```

[queueprobe.py](queueprobe.py) conserva gli eventi E80–84. E85 ed E86 riportano gli esiti di queuecommand e scsi_dispatch_cmd. E87 conta il budget rifiutato, E88 la richiesta SCSI di 3 ms, E91 il requeue, E92 RESOURCE, E93–94 le due richieste BUDGET, E100 il passaggio per out_put_budget. E89 codifica ID di coda su 16 bit, numero di hctx su otto, flag di lavoro e timer pendenti e sei bit di ritardo richiesto in ms. E90 identifica il lavoro eseguito. E95–96 delimitano gli altri comandi, incluso 0x35, con destinazione e operazione. E97–98 delimitano il drenaggio di aggiornamento dell'avanzamento in settori. E99 registra i jiffies dopo do_timer. I contatori coprono la sola finestra registrata.

Le sonde non aggiungono un ID persistente. Per la sola lettura di punta si associa il primo ritorno E85 dopo E82 nel contesto UP. Il controllo completo verifica anche tutti i valori di ritorno e il percorso E80–84. Un accesso iniziale D è cominciato prima della traccia, rimane nel massimo applicativo e viene escluso dal raccordo interno. E89–90 sono accoppiati soltanto per contesto, a conteggi uguali e senza sovrapposizioni. I ritardi fra gli eventi includono attese di esecuzione. La fase è il tempo da E99 a E82. Il controllo senza check ripete 1.024 letture in testa o coda e verifica i settori.

[backend.py](backend.py) sposta i membri sintetici e il kit su tmpfs, lasciando identici root, firmware virtuale e richieste di persistenza. [queues.py](queues.py) verifica 24 passaggi completi di 64 LBA su due extent. Le posizioni delle righe QEMU partono da zero, senza unità di tempo. Per ciascun tratto da 256 letture conserva i marcatori fra il primo e l'ultimo READ e da due accessi prima a due dopo il primo flush. Il tag QEMU può essere riutilizzato. Nessun puntatore host viene pubblicato.

Nelle sole prove timed si associa la prima riga del flush alla crescita del log fra due letture di schedstat. Si conservano offset e durate dei fdatasync in microsecondi fra 20 ms prima e 30 ms dopo i bordi, con l'attesa in runqueue di ciascun thread persistente nella finestra estesa di 24 e 34 ms. Le letture di /proc sono sequenziali, soggette a ritardo e a perturbazione. Il campionamento nominale è ogni 3 ms più costo di lettura. Non si identificano in modo univoco thread, file o comando, né si sommano tempi host e guest. Il primo tentativo con strace e fine seriale troncata è escluso. Per il successivo si richiede la stringa completa prima di chiudere la console. L'originale escluso rimane in X/timed. Il replay pubblico usa estratti anonimizzati, per verificare il raccordo con i log originali occorre l'archivio privato.
