# Commento operativo per la riproduzione RXRA512

Sviluppo 1.91 del 1 gennaio 2027, Linux 6.12.119. Laboratorio isolato,
nice 19. Il solo profilo unificato usa [grow.inc](grow.inc) e
[il proprietario condiviso](apply.py). Inattivo al boot. Con il file
di controllo RA aperto, anche a modo zero, il controllo RX resta
indisponibile e viceversa. Chiudere anche i duplicati, drenare fuori
tempo le richieste pendenti e controllare il ripristino. Disarmare RA
attende le sottomissioni ammesse, non il completamento storage. Una
nuova dose richiede cache, inode, descrizione aperta e identità verificati.
I dati già prodotti sopravvivono al disarmo. Nessun comando di rete o
installazione fisica.

## Ricostruzione e prove

Dalla radice di tools/diag-v3-rx, R e K sono le radici del progetto
con gli archivi privati e del simulatore, L vale $R/out/lab-results.
Servono toolchain, ingressi storici e una directory temporanea nuova con
quota verificata, distinta per profilo. F è un nuovo deposito privato.
Usare solo percorsi locali, QEMU senza interfacce di rete e membri sintetici.

```bash
set -euo pipefail
umask 077
export R K L F
export U=$(mktemp -d /dev/shm/rxra.XXXXXXXX)
export N="$U" J="$U" E="$F/one"
mkdir -p "$E"
for kind in target replica guest; do
    bash reduced/stage.sh "$kind"
    python3 -B unified/apply.py "$U/$kind/src"
    bash build.sh "$U/$kind" "$kind"
done
bash unified/guest.sh "$U/isolation"
TMPDIR=/tmp python3 -B unified/marker_test.py
```

Per la sola RX2R si usa invece reduced/build.sh per ognuno dei tre
profili in un nuovo spazio. Seguire [pacchetto e replica](../pack3/README.md)
e [matrice ARM](../reduced/GUEST.md), aggiungendo --unified alle riduzioni
della composizione unica. Le due ricevute e i due sigilli restano distinti.
La copia ARM di CB128 richiede qemu-arm. Il controllo della proprietà
DMA su host è un modello. La coerenza fisica resta da verificare.

## Perché il conteggio dei break non basta?

[marker_test.py](marker_test.py) compila direttamente la parte di
v3_select successiva ai controlli. Con prima pagina 32 e passo 32 la prima
concessione è 4128. Omettendo il solo marcatore 64 ma ammettendo 96, la
soglia riparte e si arriva a 4192, senza incrementare i break. Questa
costruzione prova la semantica del ramo dopo l'ammissione. Il replay
verifica separatamente se il ramo viene esercitato nel guest.

Le sonde seguenti sono **solo per copie private del guest**, fuori dai
kit. Prevedere circa 1,8 GiB per albero sorgente e spazio per i dischi.
La destinazione della dose lunga usa dischi sparsi locali su ext4.
Due prove preliminari in tmpfs sono escluse per errori I/O con EDQUOT
del registratore. Nessuna conclusione MD da quelle prove.

```bash
for kernel in observe long_observe; do
    python3 -B unified/observe.py "$U/guest" "$U/$kernel"
    bash build.sh "$U/$kernel" guest
done
bash unified/observe.sh "$U/trace128-2" 128 2
bash unified/observe.sh "$U/trace256-2" 256 2
bash unified/observe.sh "$U/trace256-1" 256 1
bash unified/observe.sh "$F/one/bridge3" 256 2 long
python3 -B unified/timeline.py "$U"/trace* "$F/one/bridge3"
```

Conservare run/{console,start.json,end.json} per rieseguire la sola riduzione.
Le sonde registrano entrata e ritorno di nfsd_read, visita al selettore,
break, ammissione e concessione. Il buffer è limitato a 2048 o 12288 eventi.
Il replay esclude saturazione, tracce alterate, READ non bilanciate, buchi,
duplicati e incoerenze di contatori. Le posizioni delle READ sono byte,
quelle del selettore pagine da 4096 B. first_gap_context contiene indice
anonimo del worker, pagina, prossimo marcatore atteso, validità secondo
Linux e concessioni cumulative. grant_runs_page_count contiene pagina
iniziale assoluta e lunghezza in concessioni a passo 128. I ritorni
precedono la risposta sul filo. La temporizzazione di loopback e la
concorrenza possono cambiare l'ordine anche ripetendo il medesimo caso.
Il replay su registri fissi è deterministico.
