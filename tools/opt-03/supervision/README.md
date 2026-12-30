# OPT-03 · Come si ricostruiscono i figli del supervisore?

Per la candidata 1.91 di riferimento, radice N256, il ciclo sano riprodotto
su Linux con BusyBox genera 70 discendenti. Il profilo con i soli cambi a
Discovery ne genera 61, quello con i soli cambi ai percorsi di recupero 63,
la combinazione 54. Si tratta di conti funzionali della fixture host.
Le eventuali decisioni sulla candidata richiedono anche le verifiche di
sicurezza, di recupero e di costo del [piano OPT-03](../PLAN.md).

| Profilo | Supervisione | SMB | NFS | rTorrent | Observer | Discovery | Totale creati |
|---|---:|---:|---:|---:|---:|---:|---:|
| `ref` | 9 | 7 | 10 | 10 | 7 | 27 | 70 |
| `discovery` | 9 | 7 | 10 | 10 | 7 | 18 | 61 |
| `recover` | 9 | 6 | 7 | 8 | 6 | 27 | 63 |
| `combined` | 9 | 6 | 7 | 8 | 6 | 18 | 54 |

## Riproduzione

Dalla radice del checkout contenente questa prova e i cinque diff in
`tools/opt-03/{discovery,recover}`, come utente ordinario, su Linux con
procfs, directory temporanea locale eseguibile e tracciamento dei propri
figli consentito. Il riferimento host usa Python 3, BusyBox 1.37.0 in
`/bin/busybox` con ash e applet interne, util-linux flock, GNU patch e
strace 6.19. Usare Python 3.10 o successivo. Compilazioni diverse di
BusyBox possono produrre alberi diversi. Una differenza è un risultato da
esaminare, anche se il valore finale della snapshot coincide.

```sh
python3 -B tools/opt-03/supervision/fixture.py --expected
python3 -B tools/opt-03/supervision/fixture.py --profile ref
python3 -B tools/opt-03/supervision/test_fixture.py -v
```

La prima invocazione produce solo le ipotesi. La seconda riproduce un giro.
Omettere `--profile` per ottenere in JSON tutte e quattro le riproduzioni.
L'ultima verifica le quattro forme e il confronto con le costanti del
[riduttore delle tracce S7](../family.py). Vengono respinti anche
identificatore, genitore, esito ed eseguibile alterati, albero troncato,
sorgente diversa, directory già popolata e profilo ignoto.

Le impronte in `BASE` e `VARIANTS` verificano i sorgenti, ogni diff
e il risultato su copia privata, con tolleranza di patch nulla. Per
riprodurre dopo una modifica dei sorgenti usare il commit contenente
l'esperimento. L'esecuzione lascia i sorgenti intatti. Al termine vengono
ritirate automaticamente le copie temporanee, incluse le tracce host.

## Che cosa misura?

La prova riproduce un giro di `revival-supervise run` con RAID1 sano e
inattivo, prova storage corrente, servizi già attivi e annunci già
pubblicati. Esclude cinque creazioni iniziali una tantum. Interrompe il
ciclo dopo avere verificato l'argomento 15 della pausa e la chiusura dei
descrittori di custodia. I quattro ritorni 3 indicano che i servizi
non richiedono recupero. Il tentativo di ottenere il lock occupato di
Observer restituisce correttamente 1. Discovery restituisce 0. La snapshot
resta byte per byte sullo stesso inode, senza residui temporanei.

La fixture usa i tratti di shell dei percorsi sani con file sintetici.
Adatta identità e permessi all'utente locale, simula rete, demoni e PID,
neutralizza l'avvio dei servizi e i segnali Discovery. Strace intercetta
le chiamate socket e connect e la verifica respinge ogni tentativo.
Le letture di uptime e descrittori locali servono ai controlli della
prova storage e dei lock. Nessun dispositivo o servizio remoto è richiesto.
Per i percorsi di guasto occorrono le verifiche dedicate dei singoli diff.

## Lettura dei risultati

`expected(profile)` costruisce la lista ordinata e `shape(profile)` le
liste dei figli per genitore. `observed(profile)` verifica sugli eventi
di processo di strace la stessa parentela, gli esiti e gli eseguibili
esterni attesi. L'ordine usa l'ingresso nelle chiamate di creazione
riuscite. Una parità temporale rende la prova ambigua e la interrompe.

`id=0` rappresenta la radice già esistente. `creator` indica chi ha
generato il processo prima di eventuali riadozioni. `branch` e
`proposed` sono interpretazioni del percorso. `status` ed `execs`
provengono dalla prova host. Una applet interna può lasciare `execs`
vuoto o apparire come `exe` tramite procfs. BusyBox timeout crea anche
i due processi di sorveglianza e poi esegue il servizio nello stesso PID.

Sul NAS S7.3 attesta la creazione e la parentela. La corrispondenza
dell'albero sostiene l'ipotesi sui comandi, senza osservarli direttamente.
I numeri sono locali a ciascun profilo e cambiano quando spariscono
processi. Confrontare i rami omologhi. Non attribuire il tempo di un
figlio eliminato interamente al risparmio, perché parte del lavoro può
spostarsi nel chiamante.

## Cosa sposta la sola configurazione di BusyBox?

Per separare la dispatch di ash dalle modifiche agli script, usare il tar
1.37.0 e il pacchetto di Buildroot 2025.02.20 con le patch nel loro ordine
originale. La directory di uscita deve essere nuova, con un nome breve e
senza spazi. La build è solo per il PC.

```sh
d=tools/opt-03/supervision
sh "$d/build-boxes.sh" "$BB_TAR" "$BUILDROOT" "$DEST"
python3 -B "$d/nofork.py" "$DEST" > /tmp/opt03-nofork.json
cmp /tmp/opt03-nofork.json wiki/docs/testing/evidence/opt-03/idle-v1/nofork.json
```

Le quattro varianti sono ref (entrambe disattivate), solo (NOFORK),
stand (STANDALONE) e nf (entrambe). PREFER_APPLETS rimane disattivata.
Il replay vincola l'albero ordinato ed esclude il preambolo del worker.
Un comando in una sostituzione di comando può richiedere comunque un
figlio. Gli identificativi omessi sono ordinali della fixture.
Una modifica globale di ash avrebbe conseguenze sugli altri script del
sistema. In questa campagna l'immagine installata mantiene BusyBox intatta.
