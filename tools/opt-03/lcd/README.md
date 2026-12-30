# OPT-03 · Monitor LCD A125, prototipi B2

La candidata 1.91 adotta LCD-EVENT B2 sul solo profilo A125. La ricetta
riproduce anche il riferimento a 300 ms e la controprova a 500 ms del
[piano OPT-03](../PLAN.md). I sorgenti di partenza N256 sono quelli del
commit `2909ec9b23211f825eafa9c7d06091de7f23d9f9`. Per ripetere l’intera
ricetta di laboratorio prima dell’integrazione, il commit
`e46979a250daada4ab2beb228da2820d1259d2e3` contiene già il kit e il
profilo Lua originale. La procedura non richiede il NAS.

## Come si riproduce?

Servono Linux con inotify, Bash, GNU coreutils, tar, xz, gzip, patch, make,
GCC e binutils per host, Python 3, qemu-arm e la toolchain esterna Bootlin
ARM EABI con glibc statica e GCC 13.3.0. Il nome `arm-linux-gcc` del wrapper
va conservato. Il percorso assoluto di CC va passato senza spazi e insieme
alla toolchain completa. La prova di riferimento usa qemu-arm 10.2.1.
Lo script registra la versione e l’impronta dell’emulatore e verifica
wrapper, compilatore effettivo, ar, ranlib e strip. Gli archivi vanno
forniti dall’operatore su disco locale.

| Archivio | SHA-256 |
|---|---|
| qcontrol-0.5.7.tar.xz | `75178363eaf67b0ad2089da666deebf3b76fd37aa4134b79ee3b8a83e7d7151b` |
| lua-5.4.8.tar.gz | `4f18ddae154e793e46eeab727c59ef1c0c0c2b744e7b94219710d76f530629ae` |
| buildroot-2025.02.20.tar.xz | `fa79fa606387b3d485a6cfd30eb2302b2cc30775ffb668f2a1269ff4c9674b6b` |

Dalla radice del progetto, sostituire i tre percorsi di esempio.
Scegliere una destinazione nuova su un filesystem eseguibile, esterno al
checkout. Il replay di riferimento ha impiegato circa 16 MiB.

```bash
export CC=/percorso/toolchain/bin/arm-linux-gcc
export QEMU=/percorso/bin/qemu-arm
archivi=/percorso/archivi
kit="$PWD/tools/opt-03/lcd"
lavoro=$(mktemp -d)
nice -n 19 bash "$kit/build.sh" \
    "$archivi/qcontrol-0.5.7.tar.xz" \
    "$archivi/lua-5.4.8.tar.gz" \
    "$archivi/buildroot-2025.02.20.tar.xz" \
    "$lavoro/risultato"
(cd "$lavoro/risultato" && sha256sum -c "$kit/outputs.sha256")
```

[inputs.sha256](inputs.sha256) resta il manifesto storico N256. Lo
script applica la patch Lua al contrario nella sola directory di prova
prima di verificare le impronte del manifesto. Poi riapplica la patch e
confronta il risultato con il profilo della candidata. Verifica anche
l’identità della [patch di produzione](../../../buildroot/thermal-autonomy/lcd/qcontrol-a125-events.patch)
con la copia del laboratorio. I controlli usano i digest originari dei
risultati. Se un ingresso manca o diverge la procedura si ferma.
Dopo un’interruzione scegliere una destinazione nuova.

## Quale coppia destinare all’immagine?

Su host Linux con BusyBox e procfs, dopo il comando precedente, eseguire

```bash
python3 -B buildroot/thermal-autonomy/lcd/test-lcd-phase.py \
    --replay-b2 "$lavoro/risultato" --qemu "$QEMU" \
    --output "$lavoro/qcontrol-lcd"
export REVIVAL_LCD_QCONTROL="$lavoro/qcontrol-lcd"
```

La prova usa l’ELF della candidata per i messaggi di arresto e una
variante ricompilata con `LCD_RUN="./monitor"` per i test continui
sulla pseudoterminale. Verifica le sei osservazioni inotify, il ritorno
al periodo originale durante l’arresto, i pulsanti, gli avvisi, il
timeout della luce, il vincolo UART0 e le ricevute. La variante PTY
rimane sul PC. Il percorso storico con gli argomenti `archive host`
resta disponibile per una compilazione indipendente con Buildroot.

Per l’immagine LCD, [build-ext4-root.sh](../../../buildroot/full-system/build-ext4-root.sh)
passa l’eseguibile a [install-lcd.sh](../../../buildroot/thermal-autonomy/lcd/install-lcd.sh),
che installa anche [a125-monitor.lua](../../../buildroot/thermal-autonomy/lcd/a125-monitor.lua).
L’installatore controlla la compatibilità dei percorsi del monitor per
evitare gli scambi con le varianti periodiche o PTY. Verificare anche
l’impronta dell’eseguibile nella radice finale contro `qcontrol-events`
di [outputs.sha256](outputs.sha256). La riga `a125-events.lua` fissa il
profilo storico di B2. La ricetta rimuove e riapplica la sola
[modifica delle etichette RAID](lcd-bbl.patch) e verifica anche la
corrispondenza tra `with-bbl.lua` e il sorgente da installare. La prova
PTY usa quest’ultimo insieme al gemello ARM di B2.
Se si prepara il kit LCD Net, fornire lo stesso eseguibile come
`panel/qcontrol-lcd` e come `--lcd-panel`. Per tornare alla coppia
precedente ripristinare insieme ELF e Lua dall’immagine N256 verificata.
L’attivazione del pannello rimane subordinata al profilo hardware.

## Quali artefatti confrontare?

[outputs.sha256](outputs.sha256) fissa sorgenti derivati e risultati.
La ricetta applica le patch Lua di Buildroot 2025.02.20, costruisce
la libreria statica e collega il monitor con i flag del riferimento.
L’avviso del linker su dlopen riguarda l’eventuale caricamento di moduli
esterni. I profili LCD usano il codice Lua incorporato.

| Artefatto | Ruolo e profilo |
|---|---|
| `qcontrol-ref` | Monitor originale N256 a 300 ms, profilo `a125-monitor.lua`. |
| `qcontrol-500` | Controprova della cadenza, con lo stesso profilo originale. |
| `qcontrol-events` | B2 con il profilo generato `a125-events.lua`. |
| `qcontrol-pty` | Variante di prova con radice delle notifiche `./monitor` al posto di `/run`. Richiede la fixture PTY separata. |

[period.py](period.py) controlla digest e istruzioni del solo ELF N256
ricostruito, varia un byte all’offset `0x4bd4` e verifica il digest finale.
Il disassemblato in `0x14bd4` passa da `adds r7,r4,#300` a
`adds r7,r4,#500`. È un controllo sperimentale specifico del binario.
Il protocollo a 500 ms non è proposto per la produzione.

[lcd-events.patch](lcd-events.patch) contiene il delta su `a125.c` e il
sorgente completo di `lcd-events.h`. Il monitor registra il padre prima
dei produttori, gestisce la UART prima delle notifiche e rilegge le fonti
al successivo secondo di CLOCK_BOOTTIME, coerente con i secondi interi di
`/proc/uptime`. I nomi estranei possono risvegliare il processo senza
richiamare Lua o rinviare la scadenza. La perdita di un watch, l’overflow,
un batch pieno da 4096 byte o più di 32 risvegli inotify nella finestra di
un secondo comportano riconciliazione e ritorno al periodo di 300 ms
fino al riavvio del monitor. Anche la presenza iniziale del file di stato
power o la sua pubblicazione attivano il percorso periodico.

[lcd-cache.patch](lcd-cache.patch) conserva i campi decodificati a parità
di contenuto completo. Ogni aggiornamento rilegge le fonti e ricalcola
freschezza, priorità degli avvisi e stato del pannello. Per riprodurre B2
servono insieme le due patch. Le letture periodiche rimangono necessarie
anche a retroilluminazione spenta.

## Quali prove sono incluse?

- [test-events.c](test-events.c) usa la stessa intestazione generata per
  B2. Copre directory tardive, pubblicazioni prima dell’aggancio, chmod,
  rename, ricevute proprie, eventi estranei, perdita della directory,
  sovraccarico, errori, scadenze e transizioni power. L’overflow è iniettato
  nel decodificatore.
- [test-cache.lua](test-cache.lua) confronta nove campi di `info(now)` fra
  profilo originale e B2 con stringhe sintetiche, tempi futuri e regressivi,
  soglie di età 15/16 e 330/331 secondi, allarmi SMART, ventola e calore.
  L’esito atteso è `3174` confronti e `28566` valori per ambiente.
- Entrambe le prove vengono eseguite su host e tramite
  `qemu-arm -cpu arm926`. L’esito complessivo è `LCD offline PASS`.
  L’emulazione utente usa il kernel dell’host per inotify. La ricostruzione
  dell’ELF PTY lascia separata la verifica di tasti, banner e ricevute.
  Nessuna di queste prove misura la cadenza fisica, la riduzione di costo
  o la continuità del servizio sul Feroceon.
