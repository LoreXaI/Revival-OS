# F0 · Canale IRQ persistente per eth0

Qualifica funzionale locale. Il canale C ha riprodotto le risposte della shell sui 34 campioni storici di quiete e su nove coppie sintetiche. Confronto al byte sul PC e con QEMU ARM926 in modalità utente. Restano da verificare sul dispositivo la disposizione esatta dei file procfs, il trasporto, le scadenze e il costo. Nessuna autorizzazione a sostituire la sorveglianza del banco.

## Interfaccia

* Eseguibile con argomenti `irq 30 CHIAVE`. La chiave ha 64 cifre esadecimali minuscole. Identifica il contesto stabilito dal chiamante. Il ramo IRQ la riporta come il riferimento. L'identità completa e le verifiche di salute competono al canale dedicato.
* Per il dispatcher compilare separatamente con `-DIRQ_EMBED` ed esporre `int guard_irq(int argc, char **argv)`. Passare `guard_irq(argc - 1, argv + 1)` con `argv[0]` ricevuto uguale a `irq`. Il processo resta dedicato a questo canale.
* Una riga LF per richiesta, da 1 in ordine consecutivo in decimale canonico. Il client storico invia una sola richiesta alla volta. Solo il primo messaggio reca il prefisso `a=PID,START ` ricavato dai campi 1 e 22 del processo corrente. Segue `SEQ CHIAVE obs=UPTIME,IRQ,COUNT,UNHANDLED,LAST_MS`. La durata di funzionamento ha due decimali. Il vettore deve apparire una sola volta nella tabella a CPU singola e terminare in eth0. Le tre righe spurious sono lette di nuovo per ogni campione. Uscita immediata dopo `SEQ fail=STADIO,1` per dati mancanti o invalidi. Nessun recupero dalla cache. Il formato massimo, compreso LF, richiede al più 231 byte.
* EOF pulito restituisce 0. Argomenti o sequenza invalidi restituiscono 2. Letture invalide restituiscono 1, senza frame se manca l'ancora. Errori di scrittura terminano il canale. Il supervisore deve rifiutare anche un flusso troncato o assente. I limiti e gli arresti restano nel decoder originale. Due risposte necessarie per la disponibilità IRQ, intervallo nominale 1 s, silenzio massimo 3 s, avvio 8 s.
* L'eseguibile di prova usa `-DIRQ_FIXTURE`, legge solo le fonti relative a `proc/` nella radice di prova, con `proc/self/stat` sintetico e PID 407, variabile in compilazione con `-DIRQ_FIXTURE_PID=408` per distinguere le due sonde. Il percorso normale usa getpid e procfs assoluto. Nei test il percorso normale viene solo compilato.

## Cosa copre la prova

La sorgente precedente è `6da32c72caa3c089f8fb507d4deea1fdceb304b444fdf966eb5fadfd0cb603b2`. Il canale introduce sequenza stretta, controllo delle righe uniche di stat e uptime, formato del secondo campo uptime, rifiuto di vettore duplicato anche con altra interfaccia e controllo degli errori del flusso. Il framing è compatibile con le richieste del monitor originale. Su input difettosi la shell può produrre errori diversi o rimandare il rifiuto al decoder. Non si presume equivalenza su ogni possibile file malformato.

La fonte chiusa eth06-solo-quiet-02 è identificata in `samples.json`. Si preservano differenze in centesimi e contatori IRQ cumulativi traslati al primo campione, oltre ai tre campi spurious. Per il replay si aggiungono 321050 centesimi e 10000 interrupt. Le righe di procfs sono ricostruite a partire dai dati decodificati. Spaziatura, identificativi, nome del processo, tempo inattivo e altri vettori sono sintetici. I campioni non costituiscono nuove misure, né una riserva.

Il flusso di 34 risposte ha SHA-256 `5ba4dfc9c1687848dcf30b58cfecb8cf11c410623aaac5b03fdbcf5c81bf8213`. Le nove coppie provano uguaglianza e superamento del limite di 5500 IRQ/s a 100 e 1 centesimi, riduzione di count senza arresto automatico, tempo fermo, contatore decrescente, unhandled a uno o superiore e cambiamento di last_unhandled. Le prove negative comprendono anche la scomparsa della sorgente spurious fra due richieste valide. La seconda riceve il solo errore senza nuova ancora e la terza resta senza risposta. Il tracciamento del solo eseguibile host sui 34 campioni ha registrato zero chiamate di creazione di processi. Non si stimano tempi sotto tracciamento.

## Riproduzione

Linux x86_64, GCC 15, BusyBox host 1.37.0, Python 3.14.4. Da questa cartella scrivibile, con BusyBox presente nel PATH. Il confronto pubblico controlla le risposte sul filo. Il test arm usa GCC 13.3.0 EABI statico e qemu-arm 10.2.1, a richiesta. Le directory temporanee sono ritirate a fine esecuzione.

```sh
sha256sum -c SHA256SUMS
python3 -B verify_irq.py
python3 -B verify_irq.py --trace
python3 -B verify_irq.py --arm "$CC" "$QEMU"
```

Per ripetere anche la verifica del decoder e delle fonti servono i tre file privati nelle revisioni fissate in `extract.py`, in ordine compare-mac.py, ethernet_guard.py e quiet_adapter.py v2, e la sessione chiusa. La shell è estratta dall'assegnazione originale con prefisso del supervisore, PID, chiave e percorsi di prova. Il comando seguente rigenera in memoria il riferimento e la serie, li confronta e usa il decoder originale su ciascuna risposta. La variante con `--arm` produce lo stesso riepilogo.

```sh
python3 -B verify_irq.py --scripts "$MAC" "$GUARD" "$QUIET" --session "$SESSION" | cmp - checks.txt
```
