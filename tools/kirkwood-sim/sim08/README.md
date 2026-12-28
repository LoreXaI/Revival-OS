# SIM-08 · Il ritmo del check modifica il servizio?

**Sì, nel guest RAID1 R4 con sorgente SMB in RAM e limite attivo.**
La variante a tick e 100 ms supera il criterio in due confronti. Sul
Kirkwood manca la prova che il limite intervenga sotto carico. Nessuna
variante appartiene a un firmware. Vedere la [decisione e le prove per
B](../../../wiki/docs/testing/sim08.md), il [piano](PLAN.md),
l'[audit del binario e delle versioni](AUDIT.md), il [regolatore
simulato](MODEL.md) e i [servizi concorrenti](SERVICES.md).

## Come verificare senza avviare macchine?

Dalla directory `tools/kirkwood-sim`, con Python 3.12 e asserzioni attive.

```sh
python3 -B -m sim08
python3 -B -m unittest sim08.test_evidence sim08.test_governor sim08.test_workloads
python3 -B -m sim08 --archive "$LAB_RESULTS/sim-08"
```

I primi due comandi usano solo il repository. Il terzo richiede il deposito
privato C. Ricalcola i 18 flussi S5 e le 30 tracce SMB, verifica log e
sommario delle 12 geometrie. Per rigenerare gli estratti aggiungere
`--generate "$NEW"` con una directory inesistente. Usare [summarize.py
del laboratorio MD](../../../docs/evidence/v1.91-rc1/storage-concurrency-qualification.md)
sulle console per ricostruire il sommario. Il manifesto identifica anche
gli strumenti privati. Il replay pubblico riparte dai tempi relativi e
dai bilanci, controlla due decisioni per traccia e ricalcola punteggi e
simulazioni. Solo il privato controlla ogni decisione.

## Come leggere i risultati?

- [guest.json](../../../wiki/docs/testing/evidence/sim08/v1/guest.json) contiene per avvio le impronte delle sorgenti e le finestre in ordine. Il clock PC ha zero all'inizio del GET. Ogni terna in `reads_ns` dà fine submit, ricezione e consegna al file locale. Prima attesa inclusa. Si controllano byte, ordine QD1, una sola connessione all'albero, cifratura e digest sui 49 MiB. `net` contiene differenze guest a livello di sistema. I tick delle CPU seguono /proc/stat, HZ 100. Il perimetro totale va dalla fotografia prima dell'avvio a quella dopo il rientro, inclusa l'attesa del campionatore. Quello GET racchiude anche connessione e chiusura. I dati in settori dei due membri includono il lavoro concorrente.
- `md` ha origine 5.1. `origin_ns` è il suo intervallo sul clock PC rispetto al GET. Si intersecano le quattro parentesi PC attorno a /proc/uptime considerando i 10 ms troncati e un offset costante, senza sospensione del guest. Nessuna correzione di deriva. `blocks_per_read` dà 64 KiB sicuramente compresi, stima centrale e unione possibile fra submit e ricezione. Per il confronto delle pause `exposure` usa invece gli intervalli fra consegne, separati sopra 150 ms e fino a 150 ms. Registra numero, ns, minimo e massimo di completamenti compatibili con **un unico offset** per tutti gli intervalli. Il riduttore visita ogni attraversamento di bordo. Durata più lunga offre più tempo a MD, perciò si confrontano anche tassi per secondo. Rimane possibile una selezione endogena.
- `wait` riporta numero, somma e massimo in ns, per causa. 1 limite, 2 contesa, 3 checkpoint, 4 drenaggio, 5 confine esterno. Il tempo trascorso include ripresa del thread. `harmonics` misura il modulo della media dei fasori a 0,5, 1 e 2 Hz nei completamenti fra 5 e 11 s da 5.1. `delivery_f1` è un controllo descrittivo aggiunto dopo le prove sulle consegne nei primi sei secondi di GET, con diversa origine. Nessuna stima di fase assoluta dall'ampiezza. Gli operandi di `decisions` e `mark_events` seguono [ABI 1](abi/s5.json), 5.6 e 5.5.
- [score.json](../../../wiki/docs/testing/evidence/sim08/v1/score.json) applica la stessa regola di [PHY-01](../phy01/period.py) per 49 READ. Ogni gruppo consecutivo sopra o sulla soglia dà un solo primo massimo. `step8` conta differenze di otto, `pass_time` applica la previsione temporale. Nessuna selezione del periodo migliore. Il criterio sulle coppie usa i valori prima dell'arrotondamento per la pausa. I conteggi IRQ e softirq in tick sono già inclusi nella CPU globale.

## Come ripetere una prova indipendente nel laboratorio privato?

Servono gli ingressi locali verificati in BUILD, il client e le librerie
abbinati, gli archivi B03–B05 e le fixture MD. Non usare dati o immagini
di un sistema in servizio. LAB indica la radice con out, SIM indica
tools/kirkwood-sim del ramo. REGISTRY indica il registro privato dati-26 del ripristino MEM-04. Una replica genera tempi e digest propri.
Spazio temporaneo necessario per i sorgenti, la compilazione e le copie
sparse su tmpfs. Nuove directory private, senza riutilizzare i nomi delle
acquisizioni. Da una shell Bash dedicata.

```sh
set -eu
umask 077
WORK=$(mktemp -d)
DEST=$(mktemp -d)
export TMPDIR="$WORK"
cd "$SIM"
python3 -B -m mem04.kernel_source "$LAB" "$WORK/linux" "$REGISTRY"
. "$LAB/out/r4-root-md/env"
mkdir "$WORK/build"
cp "$LAB/out/r4-root-md/kernel/.config" "$WORK/build/"
make -C "$WORK/linux" O="$WORK/build" LOCALVERSION=-arm926-md-lab -j6 olddefconfig
make -C "$WORK/linux" O="$WORK/build" LOCALVERSION=-arm926-md-lab -j6 zImage
bash sim08/kernel.sh "$LAB" "$WORK" "$SIM/sim08/abi" "$DEST"
(cd "$DEST" && sha256sum -c "$SIM/sim08/images.sha256")
cd "$LAB"
PY="$LAB/out/smb-191-server/env/bin/python"
run_guest() { "$PY" -B "$SIM/sim08/guest.py" "$DEST/$1" "$2" "$DEST/$3.img"; }
"$PY" -B "$SIM/sim08/guest.py" "$DEST/base2" base
for profile in native smooth short fine; do run_guest "${profile}1" first "$profile"; done
for profile in fine short smooth native; do run_guest "${profile}2" second "$profile"; done
run_guest controls contrast native
run_guest sizes sizes native
run_guest others contrast smooth
run_guest curve curve native
run_guest native3 early native
run_guest tight3 early tight
run_guest tight4 late tight
run_guest native4 late native
run_guest smooth3 early smooth
python3 -B "$SIM/sim08/variant.py" smooth "$WORK/md.s5" > "$WORK/linux/drivers/md/md.c"
make -C "$WORK/linux" O="$WORK/build" LOCALVERSION=-arm926-md-lab -j6 zImage modules
cmp "$WORK/build/arch/arm/boot/zImage" "$DEST/smooth.img"
PYTHONPATH=out/md-191-bench-plan "$PY" -B "$SIM/sim08/matrix.py" "$WORK/build" "$DEST/matrix"
python3 -B out/md-191-bench-plan/summarize.py "$DEST/matrix" --release 6.12.119-arm926-md-lab
cd "$SIM"
python3 -B -m sim08 --archive "$DEST" --generate "$DEST/results"
```

La sequenza riproduce gli ordini entro ciascuna serie. Nell'acquisizione
iniziale più VM hanno lavorato in parallelo e l'host non era riservato.
I due tentativi base e n1 prima dei GET si sono fermati all'inventario
dei processi transitori. In seguito si conserva l'output dell'inventario
anche se un processo scompare. Le asserzioni sul servizio restano attive. Il boot smooth3 è successivo alla matrice, dedicato ad annullamento e ripartenza. Si conserva anche il GET senza includerlo nelle coppie prefissate.
Radice P4 sintetica privata derivata per boot, stessa immagine sorgente,
strumenti, servizi e controllo dell'impronta prima e dopo ciascun guest.
Le riscritture della fixture di stato producono digest di root diversi.

## Come separare le modifiche dal firmware?

La parte MD di [S5](s5-md.patch) e il registratore GPL di A in abi
sono copie esatte da `bbf1bbedcc050c23c4717f3eee59bb8765c381a5`,
kernel/phy01, congelate per poter ricostruire il guest autonomamente.
L'ABI comprende anche eventi EDMA assenti qui. Nessuna dipendenza Git
dal ramo diagnostico. [variant.py](variant.py) interviene solo su
ACTION_CHECK nel kernel della VM. Una maggiore risoluzione sostituisce
il divisore intero con tick trascorsi più uno, moltiplicando prima
per HZ in u64, con una divisione aggiuntiva di ampiezza maggiore su ARM.
Uso limitato agli array e alle durate di prova. Restano da qualificare
overflow su intervalli estremi, costo dei timer, interruzione sotto
errore e passaggi fra operazioni. Nessuna installazione prevista.

L'estrazione su quarto disco SCSI virtuale avviene solo dopo il ritorno
idle, 60.000 record da 64 B più header, scadenza 30 s. La prova senza
sonde del kernel diagnostico mantiene il quarto disco, il kernel stock
ne è privo. Il profilo di rete QEMU è ristretto, il client usa porte
locali. La matrice funzionale separata parte senza NIC. Per il rientro
si chiude il guest usa e getta, preservando i registri e gli ingressi
originali. Il firmware 96 e i parametri del PC restano invariati.
