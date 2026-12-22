# Confronto della supervisione

Eseguire da utente ordinario, su Linux. Le radici di prova devono essere nuove e private. Gli script guest sono riservati alla macchina simulata. I due programmi C in discovery e general sono esperimenti separati, esclusi dagli aggiornamenti. I tre guest usano la stessa macchina ARM926, un collegamento virtuale interno senza uplink e radici temporanee in snapshot.

Il launcher riusa la ricetta di experimental/kirkwood-sim al commit 7ecc2e2. WEB_LAB è la sua cartella tools/kirkwood-sim/qk01/eth06/observer/idle/web_census. W e SYS sono i checkout ab2001c e f4f1d65 con le sorgenti originali e miste. Seguire il README in WEB_LAB per P1, ZI, DTB e QSYS. Qui P1 nell'ambiente indica la radice della fixture BusyBox, distinta dal profilo storage. Usare percorsi assoluti senza spazi. ARM_ROOT e LIB_ROOT contengono le librerie ARM di P0. OPENSSL_INCLUDE contiene openssl e arm-linux-gnueabi. CC_ARM e ARMCC sono lo stesso compilatore soft float, QEMU è qemu-arm. LAB indica una directory privata esterna al checkout.

```bash
export TREE=$PWD
export PKG=$TREE/buildroot/package/revival-lan-observer
export OUT=$LAB/watch-check CC_ARM=$ARMCC LIB_ROOT=$ARM_ROOT
export TOOL=$TREE/tools/web-watch
sh "$TOOL/replay.sh"
export SSL_INCLUDES="$OPENSSL_INCLUDE/arm-linux-gnueabi:$OUT/inc"
python3 -B "$TOOL/run.py" "$LAB/watch" >"$LAB/watch.json"
python3 -B "$TOOL/discovery/guest.py" "$LAB/disc" >"$LAB/disc.json"
python3 -B "$TOOL/general/guest.py" "$LAB/fan" >"$LAB/fan.json"
```

Le prove brevi campionano /proc/stat e /proc/PID/stat ai bordi e includono l'avvio delle varianti C con limite di giri. Le prove live campionano l'eseguibile di produzione già caldo su 64 s. Sottraggono il solo sleep dell'osservatore e misurano i cambi di contesto. Le latenze includono iniezione e ritorno al padre, alla risoluzione di 10 ms di /proc/uptime. Il caso carrier disattiva l'interfaccia virtuale. Nessuna prova del PHY. La prova fanout confronta tre destinatari con eventfd individuali e un inoltro aggiuntivo, con riscontro di tutti i destinatari a ogni giro. La CPU comprende i figli, escluso il generatore degli eventi. Nessuna stima di consegna multicast reale.

Per le verifiche di discovery, usare una directory di lavoro nuova. Si esercitano vere funzioni shell con record temporanei e sostituti dei demoni. La misura con strace richiede l'abilitazione del tracciamento dei propri figli. Il guest usa socket effettivi ma non parla i protocolli applicativi. I comandi census richiedono le tracce private storiche. INDEX indica integrated.json dell'edizione operational-v1, ARCH la radice delle sue tracce, TRACES e PROBE2 le tracce del precedente SYS-01. I riepiloghi numerici consentono di controllare l'aritmetica anche senza i grezzi.

```bash
mkdir "$LAB/isolated"
cd "$LAB/isolated"
bash "$TOOL/discovery/build.sh"
python3 -B "$TOOL/discovery/qualify.py" "$QEMU" "$ARM_ROOT"
python3 -B "$TOOL/discovery/lifecycle.py" "$QEMU" "$ARM_ROOT"
python3 -B "$TOOL/discovery/measure.py"
python3 -B "$TOOL/discovery/census.py" "$WEB_LAB" "$INDEX" "$ARCH"
flags=(-std=c11 -O2 -Wall -Wextra -Werror -D_FILE_OFFSET_BITS=64)
cc "${flags[@]}" "$TOOL/general/classify.c" -o host
"$ARMCC" "${flags[@]}" -static "$TOOL/general/classify.c" -o arm
python3 -B "$TOOL/general/check.py" "$TREE" ./host
python3 -B "$TOOL/general/check.py" "$TREE" "$QEMU" -cpu arm926 ./arm
python3 -B "$TOOL/general/census.py" "$TRACES" "$PROBE2"
```
