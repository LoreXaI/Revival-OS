# OPT-03 · Monitor LCD A125, prototipi B2

Questa ricetta riproduce offline i controlli a 300 e 500 ms e la variante
ad eventi del [piano OPT-03](../PLAN.md). Usa i sorgenti della candidata
1.91 N256 verificati al commit `2909ec9b23211f825eafa9c7d06091de7f23d9f9`.
Si esegue dal checkout che contiene anche questo kit. La procedura non
installa nulla, non avvia il monitor e non accede alla seriale o al NAS.
I soli programmi eseguiti sono gli strumenti di costruzione e le verifiche
su directory e telemetria sintetiche.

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

[inputs.sha256](inputs.sha256) identifica le patch di produzione in ordine,
il profilo Lua di partenza e i sorgenti sperimentali. Gli ingressi mancanti
o discordanti e la destinazione già esistente bloccano la procedura.
Non sono previsti download, sostituzioni o sovrascritture. In caso di
interruzione si conserva il tentativo e si riparte in una directory nuova.
Se la candidata evolve, riprodurre dal commit contenente la versione del
kit usata per la prova. Non aggiornare i digest per fare passare il replay.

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
