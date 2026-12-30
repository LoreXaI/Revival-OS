# OPT-02 · Da una READ al disco e al socket

1.91 sperimentale, ARM926 Linux 6.12.119, LDMIA-U. Il primo intervento da valutare sul Kirkwood è [N256](nfs/README.md) con due worker e pipe originale. [HTTP-ALIGN](http/README.md) e [P64](pipe/P64.patch) restano controlli separabili. [TX per ASYM-01](tx/README.md) è una sensibilità senza scritture hardware. Nessuna modifica applicata alla candidata.

## Riproduzione pubblica

Da questa directory eseguire `bash check.sh` senza rete. Occorrono Python 3.11+, Git con oggetto 8c18797, patch, BusyBox ash, sh, compilatore C di sistema, sha256sum e cmp. Il replay ricostruisce i risultati dalle [osservazioni](../../../wiki/docs/testing/evidence/opt02/v1/records.json), controlla anche le controprove, applica e inverte la modifica al launcher su copia privata, verifica il criterio sul budget e le due simulazioni Marvell. Nessun avvio di servizi. Gli [obiettivi iniziali](FORECAST.md) precedono la scelta delle controprove.

La chiave del run unisce i parametri seguenti. In ogni boot AUTO è 32 KiB. Si forza N64 per approssimare il massimo storico del NAS. Il limite cambia a server fermo. Nessun rsize o wsize esplicito. La prova `write` aggiunge due scritture con fsync, COMMIT e confronto sul volume. La prova `duo` usa file distinti. I contatori condivisi dei due processi coprono intervalli sovrapposti. Non sommarli.

| Run | Scopo |
|---|---|
| up, down | letture applicative 64 KiB, tutti i massimi in ordine alternato |
| wide2, rev | letture da 1 MiB fino a N512 |
| seq | hot preceduta dal controllo POSIX_FADV_SEQUENTIAL sul solo fd client |
| ctrl16/32/64/128 | sonde su pipe da 16/32/64/128 pagine. REF e ALT di Lighttpd nello stesso avvio |
| t1…t4 | serie senza sonde interne, kernel originale e P64 in ordine ABBA, inversione dell'ordine entro il boot |
| s16, s64 | flusso di 264 MiB su 256 MiB di RAM con sonde, confronto incluso, controllo N64 |
| veto64 | rifiuto della crescita e controllo positivo con lo stesso limite di 256 KiB. Processo senza privilegi, socket locale, file verso file e pipe esplicita |

`records.json` conserva righe numeriche, contatori cumulativi e durate in ns, intestazioni delle sonde, pin delle console integrali private e degli ingressi. I due contatori di un oggetto si sottraggono. `results.json` conserva per ciascuna dose read dell'applicazione o GET, compresi gli aborti da 64 KiB. Per HTTP il primo intervallo include intestazioni, per slow le attese sono imposte dal client. Non confrontare la banda di early con un GET completo. CPU e tempo del GET early finiscono dopo il primo blocco, MD viene riletto dopo la chiusura e 100 ms. Le grandezze `gaps_ms` sono p50, p95, p99, massimo a rango superiore fra consegne. Per NFS si osserva il completamento di un passo applicativo, nel flusso lungo di un gruppo da 8 MiB. `devices` contiene per sdb e sdc le letture, le fusioni e i settori da 512 B. MemAvailable ai bordi non misura il picco. La CPU di sistema in tick da 10 ms esclude idle e iowait, comprende client e server. I tempi appartengono al clock del guest.

`diag.reads` conta invocazioni do_splice_read, `direct` gli ingressi in splice_direct_to_actor, `fresh` i tentativi con pipe assente, `slots` la somma delle capacità attive all'ingresso. `sync_ra` e `ra_pages` contano occasioni e pagine richieste al readahead sincrono su miss di filemap, senza misurare la finestra effettivamente caricata. Solo gli ingressi dei thread nfsd vanno alla classe nfs per questo contatore. `msg_more` osserva il campo del messaggio all'uscita da sock_sendmsg, `bvec` somma i vettori presentati, inclusi eventuali tentativi parziali. I contatori sono globali al guest. Usare differenze modulo 2³² su intervalli isolati. Né istogrammi di pacchetti né misure di interrupt Marvell.

## Nuove acquisizioni facoltative

Serve l'archivio privato di laboratorio. Preparare R radice del deposito, G directory tools/raid1-opt-02/guest del checkout [11f62d7](https://github.com/LoreXaI/Revival-OS/tree/11f62d77d875f4bd9d5f309120771cd2bef9480f/tools/raid1-opt-02/guest), PY interprete con pexpect e L albero guest verificato. Il launcher storico richiede anche il suo fratello raid1-opt-01, gli ingressi QK e il kit dei moduli. Usare soltanto in una copia nuova di questa directory fuori da Git. Da http/ preparare light.ref e light.alt con la [ricetta di build](http/README.md) e l'archivio verificato già presente. Nessuna scheda di rete, loopback soltanto. Non eseguire gli script del guest sull'host.

~~~sh
export R G PY
export L="$R/out/lab-results/raid1-opt-01/c/build/linux-6.12.119"
nice -n 19 bash kernel.sh "$(mktemp -d)" p64 d16 dp64 dp32 dp128
nice -n 19 "$PY" -B guest.py up:native:up:read down:native:down:read duo:native:focus:duo write:native:focus:write wide2:native:wide:big rev:native:rev:big
nice -n 19 "$PY" -B guest.py ctrl16:d16:mini:webbig ctrl64:dp64:mini:webbig t1:native:mini:webbig t2:p64:mini:webbig t3:p64:back:webbigreverse t4:native:back:webbigreverse
nice -n 19 "$PY" -B guest.py seq:d16:wide:seq s16:d16:mini:streambig s64:dp64:mini:streambig ctrl32:dp32:wide:webbig ctrl128:dp128:wide:webbig veto64:dp64:mini:guard
~~~

`python3 -B replay.py --extract PRIVATE --out NEW` permette di ricostruire gli estratti dal lotto storico. La verifica TX richiede il suo ctrl64 originale. Per un lotto indipendente usare una nuova destinazione e conservare i propri pin. Il lanciatore qui consolidato comprende i controlli aggiunti dopo le prime serie. Gli script iniziali, il supporto di prova da 16 poi 24 MiB, i pin e le console restano distinti. La configurazione e gli eseguibili non sono quelli di una nuova immagine firmware. Sono esclusi wide per ordine sconosciuto e diag16 per valore iniziale mancante nel primo profilo breve. Il primo controllo C delle pipe è stato respinto dal compilatore per il tipo di offset prima di qualsiasi avvio. Il test pubblicato usa offset a 64 bit.

## Limiti del prototipo kernel

La patch P64 opera sulla pipe privata vuota del task, per file regolari buffered destinati a NFSD o al socket. Riusa la contabilità e i veti di pipe_set_size, ripristina max_usage al ritorno e mantiene anello e addebito fino alla fine del task. I 48 slot aggiunti rappresentano 192 KiB di capacità contabilizzata, senza preallocazione di 48 pagine dati. In caso di errore continua con il limite nativo. Una nuova chiamata può ritentare la crescita. L'anello più grande aumenta anche il lavoro della scansione su errore o invio corto. Non usare DIAG in produzione. Per il rientro usare il kernel originale e omettere entrambi i delta. Restano da qualificare pressione prolungata, equivalenza degli altri consumatori e costo sul silicio.

## Readahead con N256 invariato

Per completare il lotto aggiungere i quattro boot sotto riportati prima dell'estrazione. Usare il guest sacrificabile isolato. Nessuna scrittura su sysfs dell'host. I tempi delle console includono l'attesa del processo emulato e possono variare con l'host.

~~~sh
nice -n 19 "$PY" -B guest.py raAC:native:ac:rabig raDB:p64:ca:rabig raBD:p64:ac:rabig raCA:native:ca:rabig
~~~

Confronto a due fattori. A e C usano la pipe originale, B e D la P64, tutte senza DIAG. A e B usano i 128 KiB originali del dispositivo md0, C e D 256 KiB. Ogni blocco di prove ricrea NFSD e il mount, verifica il valore di md0 prima di ciascun carico, rilascia la cache fra i carichi ed esegue nell'ordine una lettura da 8 MiB, 264 MiB e due letture concorrenti di file diversi da 8 MiB. Il primo processo legge passi da 1 MiB e il secondo da 64 KiB. Le partenze sono ravvicinate, senza barriera. Il server e il client girano sullo stesso ARM926. Fra A e C, oppure B e D, cambia anche la posizione nella sequenza. L'ordine inverso controlla questo effetto. Per ciascun boot si ripristinano entrambi i limiti prima dei controlli MD finali.

I contatori sym66 e sym67 vengono dai due interrupt sym53c8xx virtuali ai bordi del carico singolo, compresi avvio del processo, caricamento della sorgente di confronto e verifica finale. La scheda aggiunta dal launcher storico serve membri e supporto della fixture. La somma dei contatori membri nei limiti cronometrati misura separatamente le operazioni completate dai dischi sintetici. Nessuna corrispondenza uno a uno presunta fra IRQ, richieste e notifiche fisiche. Le 33 durate dello stream comprendono il confronto byte per byte dopo ciascun gruppo da 8 MiB. Anche per questo il confronto appropriato è tra i quattro bracci dello stesso carico.
