# OPT-03 · Riconciliazione degli annunci LAN

Prototipo separato per [OPT-03](../PLAN.md), riferimento 1.91 N256.
La [patch](revival-discovery.patch) modifica soltanto
[revival-discovery](../../../buildroot/full-system/discovery/revival-discovery).
Il replay applica e inverte la modifica in una directory temporanea.
Accetta anche una copia del sorgente già al digest finale. Il kit non
abilita il prototipo nell’immagine, non avvia servizi e non invia pacchetti.

## Quale lavoro si evita?

Il [supervisore](../../../buildroot/full-system/revival-supervise) richiede
`refresh` alla fine del controllo in modalità normale, con timeout 10 s,
e attende 15 s dopo il giro. La patch mantiene la cadenza. Ogni volta
ricontrolla rete, servizi, listener e processi. Non conserva un esito
positivo per il giro seguente.

- A directory già pronta evita `mkdir -p`. Se manca o è un collegamento
  ripercorre il comando originale. Restano il controllo della radice e il
  lock non bloccante. La shell legge la portante da sysfs, dove Linux
  6.12.119 produce una riga 0 o 1 con LF oppure errore.
- Lo stesso awk che verifica l’indirizzo assegnato restituisce anche
  l’indirizzo esadecimale per procfs. Prima di `awk -v` sono ammessi solo
  cifre e punti, così eventuali escape vengono rifiutati. La shell verifica
  il nome host ASCII in locale C e rifiuta anche valori su più righe.
  Questi due rifiuti riguardano ingressi anomali. Resta la gestione nativa
  del cambio di interfaccia, indirizzo o hostname.
- Un solo `stat` controlla tipo, modo, numero di link, UID, GID e limite
  di 96 byte del record HTTPS. L’awk HTTPS formatta la porta e termina
  alla prima prova di indirizzo, porta, stato LISTEN e UID esatti.
  In assenza di prova continua fino alla fine. Le righe successive a una
  prova positiva e i loro eventuali errori di lettura non vengono osservati.
- Rimane separato il [controllo SMB](../../../buildroot/full-system/discovery/discovery-smb-listening.c)
  su PID, identità dell’eseguibile e proprietà dell’inode del socket.
  Restano indipendenti i due momenti di verifica SMB e HTTPS. La
  pubblicazione XML tramite file temporaneo e rename, i segnali e il
  recupero dei demoni sono invariati. L’aggiornamento della coppia
  `current` e `avahi.conf` resta costituito da due scritture distinte.

## Riproduzione

Dalla radice del progetto su Linux, con Python 3.10 o successivo, GCC,
patch, strace con decodifica dei descrittori e BusyBox ash. Servono
anche le comuni utilità di sistema, tra cui flock, stat, awk e grep.
La directory temporanea deve consentire l’esecuzione. Il replay usa
solo file e processi locali con le credenziali correnti.

```bash
testdir=tools/opt-03/discovery
nice -n 19 python3 -B "$testdir/replay.py"
```

Per ripetere anche il controllo ARM, fornire i quattro percorsi locali
della toolchain, di qemu-arm, della root con loader e librerie ARM e
della BusyBox originale. Il replay richiede il binario di N256 con SHA-256
`2140553f24b1b34d1e29cba688e003dab85dca619bee1d67102a1e748979a897`.
L’opzione `--scratch` indica una directory di lavoro già esistente.
Un tentativo usa una sottodirectory nuova che viene ritirata all’uscita.

```bash
nice -n 19 python3 -B "$testdir/replay.py" --scratch "$TMPDIR" \
    --arm-cc "$CC" --qemu "$QEMU" --arm-root "$ARM_ROOT" \
    --arm-busybox "$ARM_ROOT/bin/busybox"
```

[replay.py](replay.py) vincola entrambi gli script, il diff,
[l’origine delle fixture SMB](../../../buildroot/full-system/discovery/test-smb-listening.py)
e il sorgente dell’helper. Ricompila quest’ultimo con `TEST_ROOT="."`.
La rete, il nome host, gli account, i PID dei demoni, i segnali e i file
di sistema sono sintetici. Per verificare i metadati si sostituiscono UID
e GID root con quelli del chiamante. Il confronto include esiti, azioni
richieste, contenuto XML, configurazione e stato della rete. A regime e al
ritorno verifica anche inode e data di modifica. La prova ARM usa qemu-user
per shell, applet e helper, con stub host per i confini simulati.

## Risultati locali e limiti

Il replay ha verificato 73 coppie host e 20 ARM. Nel caso sano la shell
crea 24 processi nel riferimento e 15 nella variante in entrambi gli
ambienti. Sono esclusi il lancio del refresh e i due processi del timeout
del supervisore. La misura usa strace host e il tracciamento di qemu-arm.
Il conteggio può dipendere dagli applet incorporati nella BusyBox.

Tra i casi comuni figurano riavvio dei due demoni, perdita di portante,
cambio UID o inode, lock occupato, arresto fallito, arresto idempotente e
ritorno allo script originale sullo stesso stato. L’host copre anche
porte limite, alias, indirizzi assegnati o estranei e guasto prima del
rename. In questo guasto il vecchio XML resta integro senza HUP. Può
restare un temporaneo nella radice di prova, come nel riferimento.

In un controllo separato della sola funzione HTTPS su host, il listener
valido precede 256 connessioni già stabilite. Dei 23.329 byte del file
sintetico, l’awk di riferimento legge 23.329 byte e il nuovo 463 sul
sistema provato. Il valore dipende dai buffer. Non misura la produzione
di procfs nel kernel né il tempo sul Kirkwood. Il replay non esercita
pacchetti DNS-SD o WSD, concorrenza reale fra pubblicatori, avvio
completo o passaggio di custodia del supervisore.
