# MEM-04B · L'ACK libera memoria in tempo per questa scrittura?

Metodo 1.1 nel piano corrente, main 6e61704 verificato nella campagna, simulatore 4470af4. Solo due guest ARM926 QK-TCP, una connessione alla volta. Riutilizzare [BUDGET](../mem04/BUDGET.md) e il [kernel MEM-04](../mem04/KERNEL.md) con nuova build privata e nuova sonda. Nessun accesso al banco. Il carico resta di quattro scritture logiche da 1.048.712 B con 136 B nel primo vettore, MSS 1.448, ponte a 100 Mbit/s, lettore pronto. L'oggetto della previsione è la prima sendmsg non bloccante. Gli arresti futuri e la durata del trasferimento non si stimano dalla prima chiamata.

## Previsioni prima del riscontro

1. A inizio connessione ci aspettiamo 44.800 B con regolazione automatica, finestra massima 65.160 B, cwnd 10 MSS, obiettivo 31.856 B. Nello scenario senza ACK elaborati prima del limite, dopo k nuove allocazioni modelliamo 14.480 + k × 31.856 B copiati e un addebito aggiuntivo di 768 B per skb. Usare da due a cinque skb per la parte da 14.480 B, come in MEM-04. Interrompere alla prima nuova allocazione negata o alla fine della richiesta. Per auto, 256 e 512 KiB il primo rifiuto è atteso prima dello svuotamento nativo del backlog, rispettivamente dopo 1, 8 e 16 allocazioni. A 544 KiB il controllo successivo alle 16 dovrebbe passare. A 2 MiB la prima richiesta dovrebbe essere completa. Verificare anche sul profilo senza manipolazioni.
2. Una risposta arrivata mentre il mittente detiene il socket può restare pendente anche se l'ACK è già disponibile. Il test di memoria precede quello del backlog dopo 16 allocazioni. Prima che il mittente rilasci il socket, prevediamo avanzamento di snd_una solo se avviene uno svuotamento. Per 544 KiB e 2 MiB, con risposte già nel backlog, prevediamo avanzamento prima della fine e possibile variazione della dimensione obiettivo al riavvio. Non prevediamo che ogni rilascio cambi il numero di byte accettati.
3. Serie per ciascuno dei cinque budget. Riferimento naturale, solo ACK puri ritardati sul ponte di 12 ms, pausa attiva di 6 ms dopo l'avvio dei dati ma prima del successivo controllo, combinazione delle due perturbazioni, sola attesa in user space di 6 ms prima di SO_MEMINFO. Nell'ultima variante ripetere la pausa interna e forzare eccezionalmente un controllo anticipato del backlog prima della guardia. Solo questo ultimo controllo altera l'ordine del kernel. Se sono presenti ACK, ci aspettiamo che il caso automatico possa superare i 46.336 B accettati di serie. Non assumere l'arrivo puntuale o l'esistenza di ACK. Conservare i controlli in cui la perturbazione non è riuscita.
4. Prevedere crescita del budget solo per auto senza blocco utente, in presenza di SOCK_NOSPACE, ACK elaborati e controlli TCP favorevoli. Un campione SO_MEMINFO dopo release_sock può già differire dalla guardia. L'attesa esterna può ampliare questo scarto, senza effetto causale retroattivo sulla copia. Distinguere il rilascio degli skb dalle nuove emissioni che ne consumano una parte.
5. Confrontare la previsione senza ACK, il controfattuale senza rilascio su ciascuna storia, e la ricostruzione condizionata alle finestre, alle emissioni e ai tempi di elaborazione. Escludere tronchi, mancate corrispondenze tra log e chiamata, dosi incomplete o scarti. Nessuna taratura, inferenza di frequenza fisica o trasferimento automatico dei prezzi al NAS.

## Esito

**A 512 KiB il credito può già essere nel backlog ma arrivare tardi per la prima chiamata. A 544 KiB può cambiare la quantità accettata.** La differenza nasce dall'ordine dei due controlli, dal tempo in cui il mittente elabora gli ACK e dalla nuova geometria della coda. La crescita automatica del budget, osservata solo dopo la decisione, non spiega il maggior numero di byte accettati nel caso a 544 KiB.

Una coppia nuova di guest ARM926, una connessione alla volta, un solo caso per combinazione. Tutti i 30 casi completano la dose di 4.194.848 B corretta, senza scarti osservati, errori NIC o ritrasmissioni del mittente. I byte della tabella sono quelli restituiti dalla prima sendmsg. I cinque casi nella colonna «Anticipo», uno per budget, usano un ramo sperimentale che forza il controllo del backlog una sola volta nella prima chiamata dopo la pausa interna.

| Budget | Previsione senza ACK | Naturale | ACK +12 ms | Pausa interna | Pausa interna e ACK +12 ms | Pausa esterna | Anticipo |
|---|---:|---:|---:|---:|---:|---:|---:|
| Auto | 46.336 | 46.336 | 46.336 | 46.336 | 46.336 | 46.336 | 86.880 |
| 256 KiB | 269.328 | 269.328 | 269.328 | 269.328 | 269.328 | 269.328 | 304.080 |
| 512 KiB | 524.176 | 524.176 | 524.176 | 524.176 | 524.176 | 524.176 | 551.688 |
| 544 KiB | 556.032 | 584.992 | 556.032 | 579.200 | 556.032 | 573.408 | 570.512 |
| 2 MiB | 1.048.712 | 1.048.712 | 1.048.712 | 1.048.712 | 1.048.712 | 1.048.712 | 1.048.712 |

Le pause da 6 ms sono richieste. Quelle interne misurano 6,002–6,022 ms fra P e I. Con la pausa esterna il tratto U→O, comprensivo del rientro e della lettura, dura 6,746–15,641 ms. Il ritardo aggiunto agli ACK sul ponte è un obiettivo di pianificazione. Il massimo ritardo ulteriore registrato dal ponte nel lotto, considerando tutte le trame, è 15,981 ms.

La pausa esterna segue il ritorno. A 544 KiB i 573.408 B erano già stati decisi quando il programma ha atteso. In questa replica è cambiata la finestra massima durante il controllo nativo, con obiettivo finale 40.544 B contro 46.336 B del primo riferimento. Anche l'ordine fisso dei casi, la traduzione QEMU e le due scale temporali separate di ponte e guest limitano l'interpretazione. Nessuna frequenza attribuita al NAS, nessuna proposta di attesa attiva in produzione.

### Dove si prende la decisione?

Nell'albero Linux 6.12.119 del guest, `net/ipv4/tcp.c` in `tcp_sendmsg_locked` controlla la memoria prima di esaminare `process_backlog >= 16`. Questo contatore riguarda le allocazioni in quel percorso. La segmentazione di una testa già accodata può produrre altri skb senza incrementarlo. Al passaggio 16 le due prove naturali hanno entrambe 524.176 B utili e 538.000 B addebitati, inclusi 18 × 768 B per 16 skb residui e due skb trasmessi. La soglia da 524.288 B blocca la copia. Gli ACK fanno avanzare snd_una di 14.480 B solo fra i marcatori che circondano release_sock.

Con 557.056 B di budget il controllo passa. `sk_flush_backlog` esegue il lavoro pendente e la copia riparte da `tcp_send_mss`. Il percorso naturale si ricostruisce così.

1. I tre avanzamenti portano snd_una a 14.480 B. Il recupero lordo fra ingresso in `tcp_ack` e ritorno da `tcp_clean_rtx_queue` somma 16.016 B. L'avanzamento di snd_nxt da 14.480 a 43.440 B accompagna 2.304 B di nuovi addebiti. La coda scende di 13.712 B netti, da 538.000 a 524.288 B.
2. La finestra massima cresce da 65.160 a 93.056 B. L'obiettivo passa da 22 a 32 MSS. Prima di chiedere un nuovo skb il kernel aggiunge 14.480 B all'ultimo già presente. La successiva verifica a 538.768 B ammette altri 46.336 B, poi 585.872 B addebitati impediscono di proseguire. Il valore restituito è 524.176 + 14.480 + 46.336 = **584.992 B**.
3. Con ACK ritardati nessun dato è stato elaborato al controllo del backlog. L'obiettivo resta 31.856 B e la chiamata accetta 524.176 + 31.856 B. In entrambe le versioni il budget resta fisso.

### Quando cresce il budget?

Separando i tre intervalli, il primo avanzamento di snd_una avviene in 11 casi dentro la copia, in 7 fra i marcatori immediatamente prima e dopo release_sock, in uno dopo tale coppia e prima del campione SO_MEMINFO. Negli altri 11 non se ne osservano entro il campione. Degli 11 anticipati, cinque sono interventi espliciti. Includendo tutti gli avanzamenti, gli intervalli hanno rispettivamente 11, 16 e 10 casi, sovrapponibili. I marcatori esterni al lock possono includere un'IRQ dopo l'effettivo rilascio del socket. Il campo backlog registra memoria di coda, non byte di payload già riconosciuti.

In automatico con pausa interna, al controllo sono visibili 6.144 B di backlog, snd_una zero, 44.800 B di budget e 48.640 B addebitati. Al marcatore successivo a release_sock il budget è già 71.680 B e la coda 34.928 B. Con sola attesa dopo la chiamata budget 44.800 B e coda 48.640 B ai due lati del rilascio, poi 67.200 B e zero al campione. Con l'anticipo sperimentale l'avanzamento iniziale consente di estendere la coda residua da 2.896 a 43.440 B senza richiedere un altro skb, con budget ancora 44.800 B. La crescita a 112.000 B avviene dopo.

Si osservano 234 coppie ingresso ACK e pulizia RTX, 215 passaggi per `tcp_new_space` e quattro chiamate di espansione con aumento del budget, sulle tre connessioni automatiche descritte. Il riscontro usa i controlli in `net/ipv4/tcp_input.c` (`tcp_check_space`, `tcp_should_expand_sndbuf`, `tcp_sndbuf_expand`). Occorrono NOSPACE, assenza del blocco utente del budget e volo inferiore a cwnd. Nel profilo osservato, assumendo assenza di pressione TCP e riordino ordinario, la proposta è 4.480 × max(10, cwnd) B con tetto a 2 MiB e senza riduzione del valore già maggiore. Non si può anticipare l'espansione senza conoscere ACK, emissioni, stato di congestione, limiti ed eventuale pressione globale.

### Quanto si può prevedere?

- **Prima della prova** la geometria fissa senza ACK interni centra il primo ritorno in 4/5 casi naturali, 22/25 nell'ordine nativo dei controlli, 23/30 includendo le cinque variazioni dell'ordine. Il ramo da 2 MiB non è discriminante per la quantità accettata. La stessa dose passa con e senza avanzamento interno.
- **Ricostruzione dopo la prova** in [ack.py](ack.py). L'ingresso aggiuntivo è l'elenco dei controlli del backlog, ciascuno vuoto oppure con la terna snd_una, snd_nxt e max_window dopo lo svuotamento. Il modello conserva la sequenza delle lunghezze non trasmesse, consuma il prefisso emesso, ricalcola l'obiettivo al riavvio e lascia riempire l'ultima testa prima di tentare un'altra allocazione. Non usa queued, size_goal o il risultato della chiamata come ingressi. Per 2–5 skb in volo come in MEM-04 la quantità accettata è univoca e corretta in 30/30. Estendendo da una testa a una per MSS in volo, 29/30 restano univoci. A 256 KiB con anticipo sono possibili sia 260.640 sia 304.080 B. La sequenza degli svuotamenti appartiene alla storia osservata, quindi questi non sono nuovi successi previsivi.
- **Controfattuali locali**, stessi avanzamenti e tre skb in volo dopo ogni svuotamento. Congelare l'obiettivo a 31.856 B dà 23/30. Nel caso a 544 KiB naturale si ottengono 587.888 B. Mantenere invece addebitato il payload confermato, lasciando invariato il conteggio delle teste, dà 29/30. Il caso che cambia è quello a 256 KiB con anticipo. Sono sensibilità contabili, senza retroazione sul mittente o sul ricevitore. Per altri MSS, GSO, salti di riordino, ritrasmissioni o pressione occorre ricostruire anche le scissioni e i vincoli modificati.
- Per una previsione esterna servono almeno stati iniziali, tempo fino ai controlli rispetto all'arrivo al mittente, ACK cumulativi per quel momento, credito aggiornato, nuova emissione possibile e numero plausibile di skb. Le latenze del ponte non sono timestamp relativi alla copia nel guest. Una sola fotografia dopo la chiamata non discrimina rilascio, espansione e occupazione simultanei. Per le ipotesi indipendenti vedere [il piano MEM-04B](PLAN.md).

## Replica e custodia

Il testo iniziale prima del separatore della sezione Esito ha SHA-256 `b011b08385d71c6630e8f6d9e390661c50241101bb13ab2a65f8656bdac9e837`. La trasformazione [ack_patch.py](ack_patch.py) verifica la base e i tre file del solo guest. La [sonda](ack_probe.inc) registra al massimo 512 righe per primo invio da una connessione attiva, mai payload o numeri di sequenza assoluti. Il mittente legge il log a fine dose, dopo drenaggio. Il ramo posticipato usa una sola usleep esterna, quello interno una pausa sul clock del guest con IRQ abilitate e socket posseduto. L'anticipo chiama esplicitamente `sk_flush_backlog` al termine della pausa e forza il riavvio solo se c'è lavoro. Separare gli effetti della sonda e della pausa sul tempo CPU.

Nell'[estratto](../../../wiki/docs/testing/evidence/mem04b/v1/ack.json) i campi seguono `fields`. Clock ns dall'ingresso, sequenze relative e memoria in B, cwnd e volo in segmenti. S apre la chiamata, T conserva obiettivo e MSS, G il controllo di memoria con conteggio e obiettivo, F/D il controllo ordinario del backlog e l'esito, P/I la pausa interna, J l'esito del controllo forzato. A porta il cumulativo in ingresso a TCP, R segue la pulizia RTX, B ed E delimitano il controllo di espansione con Y all'ingresso del ramo autorizzato. W indica il limite con sito e copiati. L e U conservano il ritorno ai lati di release_sock. O porta nei due dettagli i dati effettivamente letti da SO_MEMINFO. Il campo pause_ms dell'endpoint ereditato è un selettore codificato. Usare timing e ack_ms per il trattamento reale.

Dalla radice del simulatore per la verifica pubblica. Per la sola replica integrale aggiungere WORK pari a `lab-results/mem-04b/ack/guest`. Le impronte private in raw includono guest.log, guest.jsonl e sources.json, con log completo della coppia, impronte degli ingressi, byte unici, tratti dati e contatori acquisiti. Non è stato registrato un PCAP dei due versi.

```sh
taskset -c 6,7,8 python3 -B -m unittest mem04b.ack_test
taskset -c 6,7,8 python3 -B - <<'PY'
from mem04b import ack
import json, os
from pathlib import Path
data = json.loads(Path('../../wiki/docs/testing/evidence/mem04b/v1/ack.json').read_bytes())
if os.getenv('WORK'):
    assert ack.extract(Path(os.environ['WORK'])) == data
print(json.dumps(ack.report(data), allow_nan=False, sort_keys=True))
PY
```

Per ricostruire su questo laboratorio, in una shell vincolata alle stesse CPU, ROOT è la radice principale, ARCHIVE il deposito privato delle campagne e NEW una destinazione nuova per il guest. Lanciare solo in laboratorio virtuale isolato con spazio sufficiente in tmpfs eseguibile. Non servono nuove esecuzioni per verificare l'estratto. La ricostruzione da codice riproduce il profilo senza garantire la medesima temporizzazione del guest.

```sh
set -eu
umask 077
. "$ROOT/out/r4-root-md/env"
P="$ARCHIVE/mem-04/kernel"
D=$(mktemp -d /dev/shm/mem04b.XXXXXXXX)
export TMPDIR="$D"
cp -a "$P/linux" "$D/"
mkdir "$D/build"
cp "$P/build/.config" "$D/build/"
make -C "$D/linux" O="$D/build" LOCALVERSION=-arm926-md-lab -j3 olddefconfig
make -C "$D/linux" O="$D/build" LOCALVERSION=-arm926-md-lab -j3 zImage
python3 -B -m mem04b.ack_patch "$D"
make -C "$D/linux" O="$D/build" LOCALVERSION=-arm926-md-lab -j3 zImage
CC="${CROSS_COMPILE}gcc" PYTHONPATH=qk01 python3 -B - "$ROOT/out" "$NEW" "$D/build/arch/arm/boot/zImage" <<'PY'
from pathlib import Path
from mem04b import ack
import sys
ack.acquire(*map(Path,sys.argv[1:]))
PY
```

La copia ha riprodotto esattamente il kernel MEM-04 `874e9d75…`. La nuova zImage è `1b3f0b6133bcf0a678c0ef762ded0e5d117fb40f86c5e648a2f78d7254234b0e`. Solo l'avvio isolato sostituisce temporaneamente il percorso del kernel. Nessuna installazione o modifica agli ingressi originali.
