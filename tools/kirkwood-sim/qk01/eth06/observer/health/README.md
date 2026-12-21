# Salute attiva, verifica parziale offline

Il prototipo C11 accetta soltanto record sintetici già letti. `guard_health` con argv[0] uguale a health termina sempre con errore. Nessun accesso al banco, fork, output di consenso o sostituzione di guardie. L'integrazione rimane sospesa.

* `quiet_adapter.py` 18–57 mantiene il comando di `compare-mac.py` 138–154. `health_md_check` riproduce la prima parte di `diagnose.py` 38–52 e `storage-protection.sh` 3–29 su record canonici. Gate v1, secondi interi di uptime, età tra 0 e 330 inclusi, manutenzione zero, shutdown considerato solo fino a 30 inclusi come nel sorgente, volume ext4 rw, MD e contatori. Esige uno zero per singolo contatore. Il solo esito successivo è richiedere la fase termica.
* Dopo termica nativa, manutenzione e journal, listener, client, kernel e link esterni obbligatori, `health_member_check` richiede nuove letture di uptime, diskseq distinti, pubblicazione canonica con nove campi per disco, firmware passed, salute good, età da 0 a 1799 inclusi, in_sync, assenza certa dei quattro indicatori di blocco. Come in `idle_watch.py` 15–50 e check_active, l'età si calcola dal campo 4, senza dedurla dalla data di pubblicazione. Conservativamente richiede anche il campo 3 spinning pubblicato da revival-storage-health 688–695. La modalità standby è esclusa. Serve poi identità corrente con digest verificato e seconda lettura di sync_action dopo l'identità. `health_after_identity` controlla soltanto quest'ultima, lasciando ancora da acquisire uptime e spurious.
* Letture incomplete devono produrre un record nullo. Si respingono lunghezze oltre 65536, input senza LF finale, NUL, formati ambigui e membri duplicati. Queste restrizioni possono arrestare casi non canonici accettati dalla shell. Nessuna equivalenza stabilita per dati arbitrari, tempi, I/O, ABI ARM o gestione degli arresti.
* `health_prefix` formatta PID e starttime forniti alla sola sequenza 1. Restano esterni acquisizione e attestazione dell'identità, protocollo heartbeat e controlli di sequenza, errore, interruzione, cadenza, silenzio e chiusura. Servono due canali e processi separati. Ogni altro stadio originale rimane obbligatorio.

Riproduzione host nella cartella del prototipo con `TMPDIR="$PWD" cc -std=c11 -O1 -Wall -Wextra -Werror -pedantic health.c test.c -o health-test && ./health-test`. Eseguite 49 asserzioni su sole fixture sintetiche.

## Estensione a termica e manutenzione

Le letture sintetiche aggiungono due stadi tra MD e verifica del listener. Il codice non esegue il comando di servizio, non tocca lock né legge sensori o file di sistema. I valori esterni devono essere riletti e verificati a ogni ciclo prima di qualsiasi impiego reale. Un dato assente o un errore di accesso non dimostrano assenza del segnale di arresto. Le strutture azzerate fermano il controllo.

* `health_thermal_check` richiede il profilo esplicito selezionato alla costruzione della root. `build-ext4-root.sh` 313–327 installa due possibili implementazioni. Il profilo di base riconosce `full-write=submitted`. Quello stable riconosce anche `fan-write=submitted` con livello low, medium, high o full. I file `thermal-service.sh` 28–103 e `stable/thermal-service.sh` 32–106 richiedono stato observed, sensore ok, soglia effettiva 1–125000 m°C, temperatura strettamente inferiore e campione vecchio da 0 a 15 secondi inclusi rispetto alla parte intera di uptime. Nessuna soglia fissa di esercizio si deduce dalle fixture.
* Si richiede la presenza dei tre comandi, una directory runtime senza collegamento simbolico, stop assente e due lock occupati. L'adattatore dovrà verificare file regolari senza collegamenti simbolici ed esito di contesa della prova esclusiva non bloccante. Un errore generico di flock resta indeterminato e comporta arresto, regola più restrittiva della shell. Il contratto fisico di `thermal-checkpoint.sh` 9–20 richiede ttyS1 a caratteri e indirizzo MMIO f1012100 sulla porta 1. La fixture conserva tale vincolo, inclusi confronto senza distinzione di maiuscole e zeri esadecimali iniziali. Si respingono anche righe duplicate. L'osservazione sintetica non dimostra l'identità di un titolare di lock o il funzionamento fisico della ventola.
* `health_maintenance_check` richiede assenza certa di entrambi gli indicatori active in runtime e journal. Per `diagnose.py` 53–58 e `revival-storage-maintenance` 126–145, 1882–1883, running o error fermano il controllo anche nei volumi annidati. Il campo state dei singoli lavori resta distinto da status. Per prudenza si accetta solo un sottoinsieme del formato pubblicato, con status principale idle, disabled o deferred, e le stesse scelte per ciascun eventuale status secondario. Il lettore limita la profondità a 12, richiede JSON compatto a riga unica senza escape, interi non negativi e nessun status duplicato nello stesso oggetto. Una rappresentazione diversa può causare un arresto aggiuntivo. Manca la verifica dello schema completo del servizio.

Nel secondo test sono incluse varianti sintetiche delle condizioni di `test-readiness.py` 54–90 e `test-chassis.py` 102–117. Le prove sono indipendenti dai servizi, dalle identità reali e dagli orologi della macchina. Entro una directory di lavoro nuova si riproducono con i comandi seguenti.

```sh
set -e
sha256sum -c SHA256SUMS
for src in test.c test_thermal.c
do
    TMPDIR="$PWD" cc -std=c11 -O1 -Wall -Wextra -Werror -pedantic health.c "$src" -o health-test
    ./health-test
    rm health-test
done
```

Risultato host di questa revisione, 49 asserzioni di base e 321 su termica e manutenzione incluse le troncature per prefisso. Il manifesto attuale copre entrambe. Il manifesto v1 è storico. Si riferisce ai primi 5017 byte di health.c, ai primi 2421 byte di questo testo, a health.h e test.c invariati. Le impronte delle copie sorgente consultate sono in sources.txt. I nomi senza directory identificano i componenti del banco, disponibili nell'archivio privato.

Il controllo operativo resta sospeso. Mancano acquisizione autentica, verifica di conformità al profilo installato, orchestrazione e gli ulteriori stadi indicati sopra. Nessuna stima di costo o decisione su ETH-06 segue dal risultato host.
