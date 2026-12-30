# ASYM-01 · Costo del ricevitore e riserva RX

Laboratorio offline del simulatore. Il limite osservato a 69,557 MiB/s comprende la verifica.
Il ring da 256 entra nel confronto con 128 e 160. Nessuna modifica al driver,
al firmware, alla moderazione o ai crediti. Solo B può operare sul banco con A.

## Replay senza rete

Da questa directory, con Python 3 e libreria standard, in un checkout del simulatore.

```sh
set -eu
e=../../../../wiki/docs/testing/evidence/asym01-rx/v1
(cd "$e" && sha256sum -c SHA256SUMS.txt)
python3 -B history.py | cmp - "$e/history.json"
python3 -B ../rings.py | cmp - "$e/rings.json"
```

I programmi rifiutano fonti 84a/F5/F6 cambiate e divergenze dal replay dei ring
già pubblicati. Il riduttore dei log richiede gli originali privati di C.
Con `python3 -B reduce.py run-host run-arm` si ricostruisce `loop.json`.
Il tempo di una nuova esecuzione varia. Il confronto deterministico riguarda le
impronte, la dose, l'ordine, i veti, la separazione fra modalità e le finestre.

### Verifica dell'originale

Il piano 84a di B è legato al riepilogo pubblico dal digest in `history.json`.
Controllare l'uguaglianza di `endpoints.arm` con il digest di `strip` in
`receiver.txt`. Per ripetere l'estrazione in una directory temporanea vuota
usare i due file di `eth-06/b/network` dall'archivio privato e il compilatore
ARM Bootlin GCC 13.3.0 del laboratorio. CC indica il percorso assoluto che
termina in gcc. KIT indica la directory di questo README.

```sh
set -eu
flags='-std=c11 -O2 -Wall -Wextra -Werror -fstack-protector-strong -D_FORTIFY_SOURCE=2 -static'
"$CC" $flags endpoint.c -o orig
"${CC%gcc}strip" -o strip orig
sh "$KIT/extract.sh" "$PWD" > receiver.txt
```

Il sorgente completo e il ricevitore operativo originale restano privati.
L'estratto pubblico conserva il ramo dati, le istruzioni e le impronte.
Il nuovo programma riproduce il controllo, il formato e la sequenza. Cambiano
il custode, la raccolta dei tempi e la sincronizzazione iniziale. Il segnale
ARMED è incluso una volta nel nuovo tempo, l’originale lo emetteva prima.

### Controprova locale

Con gli stessi flags, su Linux. Non servono privilegi. Le prove TCP usano
esclusivamente 127.0.0.1. La prova in QEMU user usa il kernel dell'host.
Per una prova funzionale breve aggiungere `--mib 1`. La dose ordinaria del
controllo è 16 MiB. La dose lunga `--mib 256` corrisponde a una porta in 84a.

```sh
gcc $flags "$KIT/rx84.c" -o rx.host
"$CC" $flags "$KIT/rx84.c" -o rx.arm
python3 -B "$KIT/loop.py" ./rx.host > run-host
python3 -B "$KIT/loop.py" ./rx.arm --qemu "$QEMU" > run-arm
python3 -B "$KIT/reduce.py" run-host run-arm
```

Il controllore mantiene aperto stdin e duplica su fd 3 un TCP IPv4 già
connesso e vuoto. Il ricevitore non apre listener. Predisporre stdout e
stderr raccolti separatamente. Attendere la riga ARMED prima di inviare la
sequenza `loop.pattern()` con i marcatori di `trial` e fare half-close in
scrittura alla dose esatta. Ogni blocco di 65.536 byte è completato anche con
ritorni corti. Timeout interno 90 s, veto su dati pendenti, EOF precoce,
eccedenza o alterazione in full. Un byte di controllo, chiusura o errore su
stdin provoca veto alla verifica di vitalità successiva. Il custode mantiene
un limite esterno e drena l'output, fino a 128 KiB per dose. Richiedere rc 0,
una sola riga JSON dopo ARMED e stderr vuoto. Per scan e base basta uno stdin
silenzioso aperto. Non usare /dev/null come stdin.

| argv oltre il nome ELF | Lavoro |
|---|---|
| full 256 | recv su 64 KiB riutilizzati e verifica integrale dei blocchi |
| copy 256 | stessi recv e marcatori, senza confronto |
| trunc 256 | recv con MSG_TRUNC, scarto TCP, controllo sentinella dopo il tempo |
| splice 256 | TCP → pipe nativa → /dev/null, drenaggio ad ogni ritorno |
| scan 256 / base 256 | RAM, due array uguali con marcatori, confronto attivo o omesso |

Per i quattro modi TCP il tempo va dal rilascio del mittente all'ultimo
blocco. Il controllo EOF resta esterno. `first_ns` separa l'attesa iniziale,
`gap_ns` misura gli intervalli fra completamenti di blocco. `reads` conta i
tentativi di lettura e `drains` quelli sul secondo lato della pipe.
L'orologio di processo include il kernel addebitato al processo. I due campioni
getrusage esterni possono differire leggermente dalla finestra CPU.
Il valore sender_ns termina alla consegna alla socket locale.
Rifiutare i confronti con major fault o sentinella TRUNC alterata.
Solo full prova il contenuto ricevuto. Intercalare full prima e dopo i controlli
di costo, che per costruzione non permettono la verifica retroattiva del flusso.

## Scheda B · solo dopo OPT-02 e via del banco

1. Prima il controllo RAM base/scan/scan/base e poi full/copy/trunc/splice in
   andata e ritorno con ring iniziale. Appaiare dosi, offerta e sorgente.
   Separare le verifiche di strumento dal confronto di capacità. Conservare
   dallo stesso bordo i tempi NAS e del mittente, CPU globale e processo,
   softirq, IRQ, syscall del kit, segmenti, ritrasmissioni, scarti, memoria e
   progressione utile. Confrontare prima una porta, poi le due solo se utile.
   Un risultato su GE1 da solo non corregge la doppia RX storica.
2. Dedicare GE1 al peer diretto. Verificare su GE0 gestione e recupero
   indipendenti. Nessuna operazione se interfaccia, percorso, accessi o
   isolamento sono incerti. Identificare IF dalla topologia attestata,
   senza dedurlo dal nome. Verificare disponibilità e versione di ethtool.
   Conservare `ethtool -i "$IF"`, `ethtool -g "$IF"`, `ethtool "$IF"`,
   `ethtool -k "$IF"`, `ethtool -c "$IF"`, `ethtool -a "$IF"` ove supportato,
   stati link, MTU, indirizzi, code e riscontro PAUSE. Partire da RX=128,
   salvare TX effettivo e stato iniziale. Se i valori essenziali mancano
   o divergono, rinviare. Tenere disattivate le varianti DMA.
3. Il cambio è interruttivo. A traffico fermo, con ritorno già predisposto
   su GE0, la sola variazione per passo è
   `ethtool -G "$IF" rx "$N"` con N in 128, 160, 256. Nessuna persistenza.
   Con interfaccia attiva il driver fa stop/open. Netlink può ignorare la
   richiesta dello stesso valore. Per stimare il disturbo da riallocazione
   confrontare 128 prima e dopo 128→160→128. Poi 128–160–256–256–160–128.
   La seconda dose 256 è una replica a caldo senza riapertura. Annotare
   esattamente ogni transizione. Aspettare stabilizzazione, rileggere RX/TX,
   link, offload, moderazione e configurazione. Reiniziare le finestre dei
   contatori, controllare errori e disponibilità del servizio sul peer.
4. Su ogni taglia confrontare offerta regolare senza pressione e raffiche
   dello stesso volume, a verifica e carico identici. Registrare fine invio,
   drenaggio, ultimo byte verificato, p50/p95/p99 e massimo, progresso e pause
   di una seconda lettura leggera alla stessa domanda, CPU globale/MiB,
   disponibilità memoria, slab, fallimenti refill, scarti MAC, backlog
   software, IRQ, softirq, ritrasmissioni e rientro. Segnare assente ogni
   contatore non esposto. Servono diagnostica dedicata e controllo del costo
   per misurare permanenza RX, OWN, miss di cache e identità dei buffer.
   Interrompere su discordanza, errore, blocco, perdita gestione o integrità.
5. Prevedere su ogni uscita il ripristino `ethtool -G "$IF" rx 128` se
   variato, poi confermare parametri e traffico integro. Il driver aggiorna
   le taglie prima della riapertura. Un errore può lasciare la porta non
   operativa anche se la lettura delle taglie è plausibile. In tal caso
   sospendere il lotto, usare il recupero concordato da GE0 e collaudare
   link, flusso, servizi e stato iniziale. Nessun retry automatico.
6. Preferire il ring più piccolo che elimina scarti ripetibili o migliora
   continuità oltre la variabilità del controllo, senza sacrificare CPU/MiB
   o progresso del concorrente. A parità conservare 128. Successivamente
   isolare RX-SYNC su ACK, SDMA128 su dati solo dopo verifica hardware e
   combinazione solo per finaliste. Nessun incremento automatico dei crediti.
