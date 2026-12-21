# Due processi persistenti per F0

Un eseguibile seleziona un solo ruolo all'avvio. Il processo [salute](../health/README.md) verifica il profilo attivo H3/S1, comprese le [firme dei listener](../listener/README.md) e i [descrittori](../fd/README.md). Il processo [IRQ](../irq/README.md) risponde a richieste indipendenti. Il PC conserva il controllo di sequenza, identità, disponibilità e arresto con il decoder storico. Nessun servizio residente nel firmware. Soltanto la versione compilata per dati sintetici è stata eseguita.

## Cosa passa in laboratorio

* La shell v3 e il lettore C verificano la lista canonica dei descrittori prima di leggere i link. L'ordine di visita è lessicografico. Entrambi si fermano se un link visitato è illeggibile e confermano due volte il positivo. Il riferimento storico resta identificato dal proprio commit.
* Una prova con pubblicazione vecchia di 331 s e attributi validi ha distinto la sola verifica dell'età degli attributi dalla verifica completa. Il riferimento attivo di questa prova controlla anche la pubblicazione, come all'ammissione. Si accettano 330 s inclusi e attributi fino a 1799 s, mai successivi alla pubblicazione. Il file active.awk opera soltanto sull'albero sintetico.
* In common.py la shell usa il corpo storico di prova con il listener v3 e il filtro attivo. I percorsi di dati sono locali. I due FD usati per mantenere l'identità di directory sono esposti tramite procfs. La funzione termica e l'elenco dei processi della shell sono simulati. I 28 casi comuni su host e ARM926 concordano come decisioni e byte emessi. Le prove specifiche per stadio esercitano ulteriori errori, inclusi quelli di input che il C tratta più severamente.
* channels.py esercita il supervisore e il decoder originali su due pipe. Il ritardo salute di 2,4 s ammette almeno due risposte IRQ nel frattempo. Su entrambi i canali uscita anticipata, errore di sequenza o silenzio interrompono il controllo. Richieste ogni 4/1 s, silenzio massimo 9/3 s, avvio 10/8 s per salute/IRQ. Il limite di 5.500 IRQ/s è invariato.
* dual_test.py collega i due lettori reali su input sintetici con clock del PC. Misura il comportamento dei canali in parallelo e l'arresto alla scomparsa di carrier, tabella IRQ o concordanza di identità. Il lavoro fisso separato usa 12 richieste salute e 48 IRQ senza attese artificiali. Solo sul processo host la traccia esclude fork, vfork, clone e clone3. I numeri di richieste non sono una durata misurata.
* Restano da qualificare la forma dei dati H3 sotto carico, eventuali arresti conservativi, la chiusura del trasporto, il costo di avvio, il carico per campione e la copertura di coda. QEMU user usa ABI e librerie ARM con kernel host. Non trasferire al NAS tempi o consumi. Nessun confronto fisico fra osservatori è autorizzato dai risultati locali.

## Riproduzione

Linux, Python con asserzioni attive, compilatore C11, header Nettle e libreria corrispondente, BusyBox e strace. Dalla cartella protocol, scegliere una directory temporanea vuota T con percorso assoluto. GUARD e QUIET sono le copie dei due sorgenti storici del laboratorio con impronte fissate in channels.py. Per la sola verifica dei singoli stadi consultare le rispettive cartelle.

~~~sh
set -eu
sh build.sh fixture "$T/fixture"
python3 -B channels.py "$GUARD" "$QUIET" | cmp - channels.json
python3 -B dual_test.py "$GUARD" "$QUIET" --trace "$T/fixture"
python3 -B common.py "$GUARD" "$QUIET" busybox ash -- "$T/fixture" | cmp - common.json
~~~

Per ARM impostare CC, CPPFLAGS, LDFLAGS e NETTLE_LIB per la toolchain e la p1. Il runtime estratto deve contenere il loader, libc, Nettle, BusyBox e le dipendenze della p1 verificata. Usare QEMU user con CPU arm926 e radice P. Le applet supplementari invocate dalla shell vengono eseguite con la stessa BusyBox ARM.

~~~sh
set -eu
sh build.sh fixture "$T/fixture.arm"
python3 -B dual_test.py "$GUARD" "$QUIET" "$QEMU" -cpu arm926 -L "$P" "$T/fixture.arm"
python3 -B common.py "$GUARD" "$QUIET" "$QEMU" -cpu arm926 -L "$P" "$P/bin/busybox" ash -- "$QEMU" -cpu arm926 -L "$P" "$T/fixture.arm" | cmp - common.json
~~~

## F0 · confronto proposto per i due controlli persistenti

Proposta offline. Il confronto shell cat → read resta autonomo e invariato. Usare sessioni nuove. Distinguere il costo diretto del controllo dalla CPU globale risparmiata per GET.

1. Congelare come riferimento S una sola versione della shell. Tenere due canali e due processi distinti con gli stessi compiti e frequenze. Una pausa salute deve lasciare procedere IRQ. In ordine salute/IRQ confrontare SS con CS, poi SS con SC e solo dopo le due qualifiche SS con CC. In C nessun figlio nel ciclo ordinario. Per ogni passaggio ripetere equivalenza funzionale inclusi negativi, freschezza, sequenza, arresti, nessuna perdita di copertura, 4/1 s tra richieste, 9/3 s di silenzio massimo, 10/8 s all'avvio e soglia invariata 5500 IRQ/s.
2. Misurare in quiete a listener inattivo. Un supervisore per ruolo lancia un solo figlio diretto e raccoglie una volta a fine sessione wait4 con utime + stime del processo e discendenti già attesi. Verificare assenza di orfani, uscita pulita, sequenze complete e nessun figlio residuo. Distinguere avvio e chiusura inclusi, confrontare pari lavoro e numero di richieste. Stesso supervisore in entrambi i bracci. Una risposta SSH può precedere wait. Mai sommare queste misure ai contatori dei figli o al busy totale. Per finestre interne usare delta dei quattro campi utime/stime/cutime/cstime del solo padre con bordi senza figli pendenti verificati. Altrimenti censurare l'attribuzione. A 100 Hz stress di ±40 ms per canale, ±80 ms sul confronto. La risoluzione di wait4 in microsecondi non dimostra accuratezza della CPU sottostante.
3. Riferimento storico guard-next 6d144e32c738c862f86d9abc48ec6de4751cbf382c95da833961a659eb6863f1. Otto secondi centrali, 300 tick busy con una salute completa e due a cavallo. Dodici secondi di sensibilità nella stessa serie, 3/12 richieste complete e 234/13 tick figli accreditati. Nessuna prova del momento del wait. Sui 13 tick IRQ il margine di 100 ms supera il risparmio residuo anche azzerando i 130 ms e applicando lo stress di 80 ms. Prevedere prima dei dati una durata di quiete maggiore per IRQ, ad esempio 48 s e fasi identiche ai bordi, senza estrapolare un costo. Conservare separatamente 8 e 12 s come diagnostica.
4. Solo dopo quiete valida ripetere durante GET stock 49 MiB, sei READ da 8 MiB e una da 1 MiB, digest, stesso client e servizio, dischi, dashboard OFF, listener privato, estremi TCP e worker. Iniziare l'offerta allo stesso offset programmato dalle richieste iniziali, registrare invio e completamento per canale e intersezioni esatte o censurate. Evitare allineamenti a posteriori. Sui quattro GET storici busy varia di 273 tick, worker di 8, il solo 10% storico di 548,5 ms non basta.
5. Per fase e confronto congelare sei coppie SS/SS disgiunte, poi quattro coppie AB BA BA AB soltanto con riferimento stabile secondo i veti preesistenti. Per ciascuna metrica richiedere riduzione 4/4 e mediana di ogni ordine oltre il massimo fra 100 ms, 10% della mediana SS e massimo scarto assoluto A/A. Ripetere con stress di quantizzazione ed estremi, per busy 10 tick più bordi. Se cambia il verdetto resta inconclusivo. Decisioni distinte per costo diretto a lavoro fisso e beneficio busy per GET. Nessuna correzione dei lotti storici, nessuna inferenza di beneficio applicativo dalla sola quiete.

## SYS-01 · Chiusura del canale lato lettore

Il test locale `close_test.py` riusa gli alberi di dual_test. Verifica EOF senza lavoro, una e due risposte, una richiesta divisa fra scritture e 11 suffissi anomali per ruolo. Ogni richiesta completa precedente all'errore conserva la sua risposta. La parte incompleta deve fallire e stdout deve terminare esattamente dopo l'ultima risposta valida. Il confronto è identico su host e ABI ARM926.

~~~sh
python3 -B close_test.py "$T/fixture"
python3 -B close_test.py "$QEMU" -cpu arm926 -L "$P" "$T/fixture.arm"
~~~

Serve ancora il controllo sul lato PC. Dopo aver chiuso stdin attendere entrambi gli EOF, verificare codice di uscita, assenza di byte residui e richieste pendenti. Un annullamento deve fermare entrambi i canali, anche durante l'avvio. Verificare anche la cadenza e una risposta a un nuovo invio dopo la fine del lavoro per ogni ruolo. Il successo delle pipe sintetiche lascia aperte la qualificazione del trasporto sul banco e l'equivalenza con il profilo dei dischi.

### Scadenze dei lettori su pipe locali

Da questa directory eseguire `python3 -B deadline_test.py "$T/fixture"` con percorso assoluto e asserzioni attive su Linux. Le nove coppie comprendono una chiusura con entrambi i campioni finali e, per ogni ruolo, lettore sospeso prima o dopo la prima risposta, uscita interrotta e richiesta troncata. Si controllano scadenze iniziali di 10 e 8 secondi e silenzi di 9 e 3 secondi rispettivamente per salute e IRQ. Il proprietario del processo verifica la chiusura. Un figlio sospeso non consuma il segnale di terminazione e richiede uccisione esplicita e raccolta. I 100 ms di attesa in quel caso appartengono alla fixture.

In SYS-01 i 18 figli locali sono stati raccolti. La verifica indipendente col supervisore PC su pipe locali ha accettato due cicli nominali, prima e dopo dieci arresti attesi. Il supervisore ha segnalato il figlio ancora sospeso e il proprietario ne ha completato la raccolta. Resta da attestare la pulizia del processo remoto anche dopo perdita del canale SSH. Un profilo per dischi attivi respinge lo standby e richiede il listener privato previsto. Nessuna equivalenza implicita per profili diversi.
