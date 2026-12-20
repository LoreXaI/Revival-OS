# P1 · Interfaccia per il solo supervisore privato

[Rapporto RAM e build offline](../../../docs/evidence/v1.91-rc1/smb-close-ram.md). Solo B0, in finestra di laboratorio esplicita, dopo i controlli di isolamento, integrità e salute già qualificati. Il pacchetto non apre una connessione né configura servizi. Occorre la r4 verificata con C2+C0, RX/TX 250/0, MD sano, guardiani attivi, ambiente isolato e fixture sintetiche. Non installare il prototipo e non impostare variabili globali.

## Prima della prova

Il [controllo nativo](native.c) è un piccolo eseguibile autonomo senza file di lavoro o socket. Verificarne SHA-256 nel pacchetto e sul percorso privato dell'helper predisposto da B0. Eseguire come utenza di laboratorio, senza preload e senza argomenti, con tempo massimo esterno al programma. Comando nell'ambiente già controllato da B0.

```sh
"$remote/native.arm"
```

Richiedere uscita 0 e l'unica riga `P1 page=4096 pages=31 child_absent=31 parent_zero=122976`. Le 31 pagine private sono anonime, inizializzate con dati sintetici e pulite. Per ciascuna nel figlio mincore deve restituire ENOMEM. Il padre verifica tutti i byte, attende il figlio e libera il mapping. Un'anomalia, un timeout o un controllo omesso esclude P1. Uscita 2 indica pagina diversa, 3 mapping fallito, 4 madvise fallita, 5 mincore nel padre fallita, 6 fork fallito, 7 pagina non confermata assente nel figlio, 8 attesa fallita, 9 residuo, 10 munmap fallita. Il controllo è obbligatorio per risolvere la discrepanza QEMU. L'helper non attiva la cache, il provider o Samba.

## Launcher e configurazioni

[generate.py](generate.py) conserva da `serve-tx.c` con SHA-256 `51f35cecca183eb68b6063857c0d52ab8668974f58598fde06d652e547c8ca4e` il supervisore, il controllo via stdin, l'identità di sessione e lo smaltimento dei discendenti. Cambia la preparazione del figlio. Il nome in `$O/launch/` è `serve-p1-MODO-PROVIDER-SONDE`. I tre elementi si scelgono separatamente. Il codice non legge opzioni di selezione da client.

| Selettore | Effetto sul solo processo isolato |
|---|---|
| stock o reuse | `REVIVAL_SMB_P1=stock` oppure `REVIVAL_SMB_P1=reuse`. In assenza della variabile il DSO lascia stock |
| software | `REVIVAL_CCM_LAB` e `REVIVAL_CCM_TRACE` assenti |
| afalg | `REVIVAL_CCM_LAB=afalg`. Trace del provider solo con probe |
| clean | `REVIVAL_SMB_P1_LOG` e `REVIVAL_CCM_TRACE` assenti |
| probe | `REVIVAL_SMB_P1_LOG=$remote/samba/state/p1.csv` e, solo per afalg, `REVIVAL_CCM_TRACE=1` |

Verificare ciascun digest prima del trasferimento e sulla copia privata. Usare l'helper di staging già qualificato del banco. Copiare `$O/p1.arm.so` come `$remote/p1.so`. Il launcher imposta `LD_PRELOAD` a quel solo percorso. Sono assenti `LD_LIBRARY_PATH`, `LD_AUDIT`, `REVIVAL_SMB_TX`, `REVIVAL_SMB_TX_LOG`, `REVIVAL_SMB_AEAD_TIMINGS` e `K5_CCM_ARM`. Evitare altri interpositori. Disabilitare P1 terminando il figlio privato e avviando il controllo stock o il launcher privato originario. Nessuna copia nella root installata, nessun cambio al listener ordinario a 8 MiB.

Chiamare il launcher scelto con l'unico argomento assoluto `$remote/samba` già predisposto per il banco. Root privata controllata, percorso senza spazi o due punti, lunghezza totale al massimo 120 byte. Il launcher avvia solo `$remote/samba/revival-lab-smb` con `smb.conf` e `state` locali. Non invocarlo a mano. Il supervisore del banco deve mantenere stdin e i guardiani esistenti. Probe richiede uno stato fresco senza CSV preesistente. Il launcher lo crea con O_EXCL e modo 0600. Prima di ogni probe AF_ALG è necessario anche il contesto K5 che prepara, verifica e rimuove la traccia del provider. Non improvvisare ricreazioni o rimozioni se si incontra un file inatteso.

## Controllo dell'albero

[guard.py](guard.py) genera solo asserzioni di lettura locale destinate al canale già autorizzato di B0. Conservare il guardiano del banco, il controllo del cap, la sessione verificata e la risoluzione del solo worker della share privata tramite smbstatus. La verifica del master si esegue all'avvio, quella dell'albero agli estremi. In un caso con più client occorre identificare e verificare ogni figlio separatamente. Non includere hash dell'immagine, mappe o scansioni di processo nell'intervallo di un GET usato per le prestazioni.

```python
from guard import assertion
script = isolate.QUIET + isolate.guard(state)
script += assertion(state["remote"], int(state["master"]), mode, provider, probe,
                    dso_sha, worker=worker_pid)
d.require(d.ssh(script, timeout=10) == "p1-verified", "P1 identity or profile")
```

Qui `guard` è il modulo in questa cartella, da importare con il nome locale appropriato senza sostituire i guardiani esistenti. `worker_pid=None` per il solo master, altrimenti intero verificato. `dso_sha` è il digest locale di `p1.arm.so`. Vengono controllati SHA-256 dei file, alias dell'eseguibile, sessione e gruppo uguali al master, parent del worker, stesso starttime durante la lettura, mapping eseguibili con percorso e inode attesi e insieme esatto delle variabili rilevanti. L'esito pubblico del controllo non contiene PID, percorsi o ambiente. Riconciliare anche PID e starttime fra estremi usando le letture di `worker_point` del banco. Il selettore prova un profilo richiesto, non il successo del provider o del prestito per singola risposta.

| Oggetto r4 del processo | SHA-256 |
|---|---|
| `revival-lab-smb` | `c1782d08c9a0ff5915cc8f9949c0b96e775d324c6c03f0eb0354ff45001bf564` |
| `/usr/lib/revival/samba-cesa/libgnutls.so.30` | `6da01d2a6bac1c2646c1d00fa6007a8ea883f51b7c3cd4ddab22b42ce6b449e4` |
| `/usr/lib/libnettle.so.8.10` | `1daa3b8a7dc50a3f2ccb391d99de44c898f4b5eef7b65a4f7a20579868e180f8` |

## Diagnosi, esclusioni e pulizia

Per un GET diagnostico integro da 16 MiB con worker nuovo attendere 136 risposte M=122.960 e una M=65.616. Ordine della coda libero. Con stock attendere 137 righe `stock`, con P1 una `new` e 136 `reuse`. In AF_ALG incrociare i 137 successi TX della traccia con lunghezze e verso del framing del listener. Un controllo piccolo o un solo IRQ non bastano. Senza eventi software, indicare inferenza da binari e configurazione. Il CSV P1 misura il percorso del temporaneo. Gli esiti del provider vanno verificati separatamente.

CSV senza header con percorso, M, risultato e sei coppie (CPU del thread in ns, fault minori cumulativi del thread). Punti prima del prestito, dopo preparazione e copia AAD, dopo raccolta, dopo chiamata contigua, dopo ridistribuzione e dopo pulizia e rilascio. Il tratto di raccolta comprende i due header. Stock osserva solo estremi e lascia a zero i quattro punti interni. I siti stock dettagliati richiedono la [sonda storica](../memory-8m/sites.md) in una prova distinta, senza combinare gli interpositori. Il log P1 usa file preaperto e verifica identità prima della scrittura. Il limite di 1 MiB e gli errori di registrazione possono troncare la copertura. Verificare sempre esiti, conteggi e geometria contro digest e traccia del client.

```sh
python3 -B account.py --mode reuse --log "$private/p1.csv" --get 16777216
python3 -B account.py --mode stock --log "$private/control.csv" --get 16777216 16777216 16777216
```

[account.py](account.py) accetta una sola sessione con un solo worker nuovo e il multinsieme previsto di READ completi. Campi `model` calcolati per i due percorsi ideali, `first` e `sum_cpu_ns_minflt` misurati nella singola traccia. Rifiutare i confronti con `busy`, `fork`, `unavailable`, errore, contatori mancanti, copertura incoerente o cambio di worker. Un duplicato che sostituisce una risposta della stessa dimensione non è distinguibile con la sola distribuzione. Gli errori e le finestre incomplete devono restare nel denominatore dell'affidabilità. I dati grezzi restano privati.

Per i confronti puliti riavviare ciascun profilo `clean` e verificare assenza delle sonde. Controllare nuova sessione, massimo 120 KiB e digest. Ripetere i controlli diagnostici prima e dopo. A fine prova attendere terminazione del supervisore, controllare il rilascio dei figli e lo stato dei servizi ordinari. Eliminare soltanto helper, log, fixture e credenziali creati nella propria area dopo averne riconfermato identità e proprietà. Applicare stop e recupero del banco anche in presenza di fallimenti della diagnosi.

## Impronte e risultati del controllo offline

[Dieci SHA-256 ARM](arm.sha256) riprodotti su due directory di output nuove con GCC ARM 13.3.0. Il manifest ha SHA-256 `4360e2ef975e546f879af890eb84fc452e0c65c247a2a516ede28159641ca8b0`. La verifica richiede uguaglianza byte per byte del manifest. Su ogni file impiegato nel laboratorio ricontrollare l'impronta dopo la preparazione. Il file `p1.arm.so` va verificato nell'area privata anche dopo il cambio del nome in `p1.so`.

```sh
(cd "$O" && sha256sum -c arm.sha256)
```

Doppio replay riuscito per ciclo vita host e ARM, sedici risposte per ciascuna combinazione log e modo, conteggi ed esclusioni. [Profili e guardiani](check-guard.py) verificati su otto alberi sintetici con controlli negativi. L'helper ha dato esito 0 su host e 7 su QEMU ARM926. La modalità di sola segnalazione della differenza è del test sintetico di ciclo vita in emulazione. L'helper rifiuta sempre la condizione con uscita 7. Su r4 nativa i quattro controlli iniziali hanno dato esito 0. I quattro GET diagnostici nel listener isolato hanno confermato il profilo dei worker e la copertura di 137 risposte ciascuno. I manifest in [sim06](sim06/) riportano esito nativo e impronte per lotto.

## Esportazione additiva

[export.py](export.py) legge soltanto archivi di laboratorio chiusi. Nessun accesso al banco. Utilizza `sim06-smb-v1` con estensioni locali, `fit_allowed=false` e `timing_eligible=false`. Aggiungere una cartella nuova per ogni lotto. Esempio nella cartella di questo file.

```sh
python3 -B -m unittest test_export
python3 -B export.py "$target" --create closure-p1-proof-1 --source "$closed"
python3 -B export.py "$target"
```

Gli identificatori sono `closure-p1-proof-1`…`4` e `closure-p1-end-1`…`4` per i GET singoli iniziali e finali. Ciascuna serie diagnostica usa, in ordine, software stock, software reuse, AF_ALG reuse e AF_ALG stock. Ogni GET ha un nuovo scope. I blocchi `closure-p1-fixed-1` e `closure-p1-fixed-2` hanno tre GET da 16 MiB per finestra a +2, +22 e +42 s con NFS offerto a 8 MiB/s. Il secondo inverte i due ordini a provider fisso. `closure-p1-pace` riprende il primo ordine con 29 GET da una risposta a intervalli di due secondi. Nessun lotto è dato per eseguito dalla sola presenza del piano.

- Escludere `closure-p1-fixed-1` dai confronti netti e dalle stime della deriva. La [ricevuta di esclusione](fixed-1-context.json) collega le due finestre integre a un aggiornamento contemporaneo sul PC, conserva il terzo tentativo interrotto e distingue il quarto caso mai avviato. Gli orari UTC stimati riguardano il solo PC. Il controllo pubblico in [test_export.py](test_export.py) ripete la conversione relativa al primo campione indicato, verifica le impronte e i riferimenti alle diagnosi e controlla che gli intervalli osservati siano disgiunti. Per verificare l'evento di aggiornamento stesso servono i log privati del PC. Dopo il primo blocco, un'eventuale interruzione durante il controllo dell'albero conserva anche l'esito di `poll` se disponibile, lo stato di annullamento e la presenza della traccia. Non imputare questi tre campi in retrospettiva.
- Il manifest contiene l'esito nativo, l'intervallo in cui l'helper è stato eseguito, le impronte delle build verificate, delle fonti e degli export. Un controllo nativo fallito prima del primo GET resta un record di preflight interrotto. Confrontare `planned_windows`, `records` e `successful_windows`. Ogni tentativo incompleto conserva un esito separato, inclusi i file di telemetria mancanti. Non imputare valori alle prove assenti.
- Il lettore riconcilia la geometria e gli eventi del provider per le diagnosi, insieme a hash del CSV, riusi ed esiti. La sezione `p1.thread` conserva delta di CPU e fault minori per tratto, inclusivo del costo delle sonde interne. Il totale è interno alla chiamata e non è sommabile alla CPU del worker. La contabilità in byte è derivata dal codice per le rotte verificate.
- A sonde interne spente il provider effettivo e il riuso effettivo rimangono ignoti. `p1.model` mostra i costi condizionati all'applicazione integrale delle rispettive rotte. Controllare le corrispondenze con i profili prima e dopo. Il tempo dei GET riguarda il client, il carico CPU di sistema e quello del worker hanno estremi propri. Il massimo intervallo di progresso contiguo è il massimo entro i singoli GET, esclusi i tempi pianificati fra GET. Nel profilo a una READ l'intervallo interno fra completamenti è assente. RSS e VmHWM agli estremi sono dati per processo. `cminflt`, `cmajflt`, `cutime` e `cstime` sono contatori di figli già attesi. Gli eventuali `pressure_total_us` del sistema sono cumulativi in microsecondi. I valori opzionali non disponibili sono omessi dai sottocampi di memoria. Non vengono esportati identificativi dei processi, chiavi dei socket, indirizzi o nomi delle fixture.
