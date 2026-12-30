# SUPERVISE-NATIVE · Recupero di rTorrent e Observer

La prova riguarda solo il giro sano della candidata 1.91 N256. Le due
funzioni in [managed.c](managed.c) restituiscono 1 quando le osservazioni
permettono di concludere il controllo come un `recover` con esito 3.
Su ogni altro percorso restituiscono 0 e lasciano la decisione al
supervisore ordinario. La validità termina con il controllo in corso.
Il numero di processi evitabili nel caso sintetico è 10 per rTorrent e
7 per Observer, secondo la [ricostruzione BusyBox](../supervision/README.md).
Restano il costo dei controlli locali e quello del chiamante. Il guadagno
temporale sul Kirkwood richiede una misura.

## Contratto con il chiamante

- Conservare l'identità della radice e degli script, l'ambiente di avvio
  ordinario, il lock del controllo, le ammissioni, le scadenze e le azioni
  di protezione di `buildroot/full-system/revival-supervise` righe 46–61
  e 108–120. Il codice non avvia servizi, non scrive intenti e non
  consuma tentativi di recupero.
- Per rTorrent verificare il token anche prima del tentativo e prima
  dell'eventuale ripiego. La funzione esterna `int sn_storage_same(void)`
  deve restituire esattamente 1 sotto il lock di gestione, attestando
  freschezza, ammissione P2P e continuità con il token del giro. Un veto
  esterno conserva il normale effetto di blocco.
- Conservare il recupero ordinario e il suo timeout sul ripiego.
  Un rifiuto della scorciatoia può ancora portare a un esito ordinario
  3. La gestione di un servizio interrotto rimane nello script.

## Come si dimostra un esito positivo?

Entrambi i percorsi richiedono directory esistente, proprietario fidato,
comando eseguibile, nessun marcatore di manutenzione o arresto e
`managed` seguito da un solo LF nel file di intento, verificato due
volte. Aprono il lock di gestione già esistente e vuoto senza creare o
troncare file, verificano l'inode e usano `flock(LOCK_EX|LOCK_NB)`.
Alla contesa di gestione segue il ripiego. Questo conserva anche
l'attesa bloccante dello script Observer. Tutti i descrittori sono chiusi
prima del ritorno. La shell può aggiornare i tempi dei file di lock con
la redirezione `>`. Il percorso C evita di troncare di nuovo file
già vuoti. I due script usano il lock, senza consultare quei tempi.

Per rTorrent si applicano `buildroot/full-system/revival-rtorrent`
righe 29–49, 218–243 e 272–276. Il link S53 deve indicare esattamente
`/usr/sbin/revival-rtorrent`. Il percorso richiede runtime 0711,
assenza di sospensione del volume e metadati attesi di autostart, senza
leggere il contenuto persistente. Il record di quattro o sei campi
prodotto da `record_client` viene riletto. Il campo 22 di procfs
deve coincidere con la generazione del supervisore. La scorciatoia è
più selettiva dello script e verifica anche generazione, paternità ed
eseguibile del client. Lo stato iniziale con client 0 0, un processo
zombie, una generazione dubbia o un cambio del record rimandano allo
script. Nessuna scansione del jail, del volume dati o del socket DHT.
L'esito riguarda solo la decisione di recupero.

Per Observer il riferimento è
`buildroot/package/revival-lan-observer/S55revival-observer` righe
11–38. Il runtime deve avere modo 0700 o 0755. Sotto il lock di gestione
solo il rifiuto specifico EWOULDBLOCK sul lock del worker già esistente
consente di concludere positivamente. ENOLCK, lock libero o sostituito
e problemi di accesso richiedono il ripiego. L'occupazione corrisponde
alla definizione di `running` del servizio. La disponibilità HTTPS va
valutata separatamente nel controllo Discovery.

## Riproduzione

Dalla radice del checkout, con i requisiti della fixture BusyBox e un
compilatore con libc statica, eseguire come utente ordinario.

```sh
python3 -B tools/opt-03/native/managed_test.py
python3 -B tools/opt-03/native/managed_test.py --cc "$CC" --runner "$QEMU"
```

Per il secondo comando impostare CC al compilatore Linux ARM e QEMU a
qemu-arm. La prova costruisce il binario in una directory temporanea e
imposta SN_ROOT a una radice sintetica dell'utente corrente. In
produzione SN_ROOT deve rimanere vuoto, con proprietario e gruppo 0.

Sono 40 casi per rTorrent e 21 per Observer su ciascuna architettura.
Le tre ammissioni verificano anche il ritorno 3 del frammento sano
dello script originale con BusyBox host. Gli altri casi attendono il
ripiego. La prima versione della prova generava la directory Observer
con il modo implicito dell'host, correttamente respinto quando scrivibile
dal gruppo. La prova ora imposta 0700 e controlla separatamente il
rifiuto del modo 0777. Include contesa e scambio di lock, intento
sostituito, ENOLCK simulato, identità, indisponibilità e cambio della
prova storage. L'interfaccia del token è simulata e verifica il possesso
del lock. I percorsi di avvio e ripristino, i vincoli temporali, il
parser storage reale e il servizio di rete richiedono verifica integrata.
