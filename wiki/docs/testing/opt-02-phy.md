# Quale limite NFS conviene alla 1.91?

**OPT-02-PHY · candidata 1.91 standalone · 30 dicembre 2026.** La candidata usa **NFSv3 TCP a 256 KiB con due worker e anticipo del RAID1 a 128 KiB**. Rispetto al riferimento da 64 KiB, le letture da RAM migliorano del 7,05% e del 12,25%. Il confronto locale sul volume dimostra che raddoppiare l’anticipo dimezza gli interrupt del 7042 nel sequenziale. I risultati sugli accessi brevi e concorrenti sconsigliano di applicarlo a tutto il volume.

[Configurazione SATA](sata-01-r.md) · [RAID1 LDMIA-U](raid1-191.md) · [CTR e MC-14](opt-01.md) · [Manutenzione](sched-00.md)

## Cosa è stato osservato sul NAS?

Il riscontro passivo è legato allo stesso avvio H3 con immagine USB `f831bdda` di OPT-01. La revisione sorgente di riferimento è `b91e2f8`. Due tentativi di trasporto non hanno restituito campioni. Dopo il ripristino del collegamento, il controllo in sola lettura ha verificato quanto segue.

| Componente | Dato iniziale | Uso nel confronto |
| --- | --- | --- |
| NFSD | 65.536 byte, due worker, un solo export in lettura e scrittura | Riacquisire questi valori prima di una modifica temporanea |
| RAID1 | Inattivo, due membri sincronizzati sul 7042, dischi in standby, nessun errore ext4 | Fissare identità e generazione del volume, conservare le code dei membri |
| Interruzioni | 203.478 sul 7042 e 0 sul SATA integrato | I valori sono cumulativi. Servono due campioni per calcolare IRQ/MiB |
| Ethernet | GE0 con portante, GE1 senza, una coda esportata `tx-0` e MTU 1500 su ciascuna porta | Stesse condizioni durante i confronti |

**HW-TX-01.** Il driver integrato nella NOR non espone `hw_tx_profile`. Il campo mancante resta nullo. Non equivale al valore zero dell'enumerazione che indica un regolatore assente. I 200 MHz di TCLK provengono dal firmware diagnostico storico 91 R4. La patch per leggere il risultato del probe richiede un avvio diagnostico separato e un ritorno qualificato. Il conteggio delle code non distingue i layout. Nessun accesso sperimentale ai registri. Per ASYM-01 resta da verificare la codifica della coda sul 6282. La specifica 6281 colloca la capacità nei bit 31–16 e il rate nei bit 14–0. Linux 6.12.119 usa uno spostamento di 10 e limita il rate a 10 bit.

## Perché servono due prove fisiche?

L'export ordinario comprende la radice dati. Samba espone la stessa radice forzando l'identità di servizio usata da NFS con `all_squash`. Una directory 0700 accessibile a quell'identità sarebbe raggiungibile anche attraverso Samba. Il controllo si è fermato prima della creazione. La verifica riguarda la configurazione, senza aprire dati personali.

- **Costo RPC.** Il confronto separato in RAM richiede la sospensione dell'export ordinario, un solo PC autorizzato, un solo export temporaneo protetto e lo stesso contenuto per ogni limite. Verificare anche la negoziazione libera, le RPC effettive e l'integrità a entrambe le estremità. Un `fsync` su tmpfs non dimostra persistenza su disco.
- **Costo storage.** Un file anonimo sul volume consente di ripetere le letture senza creare un percorso condiviso. Ogni cambio di readahead richiede una nuova apertura. Confrontare i settori oltre alle richieste completate, alle fusioni e agli IRQ. Un vantaggio locale non dimostra da solo un guadagno end-to-end con NFS, HTTP o ReadyMedia.

## Quali verifiche precedono la scelta?

I [controlli offline](evidence/opt-02-phy/v1/checks.json) includono le alternative [N256](evidence/opt-02-phy/v1/N256.patch) e [N512](evidence/opt-02-phy/v1/N512.patch). Ciascuna agisce sul launcher condiviso in lettura e scrittura prima di creare il listener. Le due patch sono alternative da valutare singolarmente. Le impostazioni di autorizzazione e il numero di worker restano invariati. A servizio fermo il massimo sopravvive. Occorre ripristinare il valore positivo rilevato e verificarlo prima e dopo l'avvio. Scrivere zero non ripristina il calcolo automatico.

Per ciascuna proposta sono passati 61 casi su tre interpreti, compresa BusyBox ARM con comandi esterni simulati. Due ricostruzioni private dell'immagine per profilo sono identiche tra loro. Cambiano i tre blocchi del launcher e il blocco del suo inode. La verifica del filesystem e del collegamento per la modalità scrivibile è positiva. I 50 scenari sul readahead usano chiamate di sistema simulate. La [verifica della composizione N256](#installazione-n256) distingue i cambi di modalità nel guest dal ripristino del servizio ordinario al riavvio del NAS.

## Cosa cambia passando da 64 a 256 o 512 KiB?

**N256 è la scelta per la candidata.** La quarta sessione fisica ha completato i sei passaggi in 63,101 s, avvio e rientro compresi. Con 256 KiB si ottiene quasi tutta la banda di 512 KiB e si riceve prima il primo MiB. Il [launcher comune](https://github.com/LoreXaI/Revival-OS/blob/db7732f14d93c5af056107148564c28b5e3ce757/buildroot/full-system/revival-nfs-read-only) imposta e rilegge 262.144 byte prima di creare i listener. Se scrittura o verifica falliscono il servizio si ferma prima di esporre la condivisione. Restano due worker, le opzioni di export e i permessi originari.

Sul NAS con p1 `f831bdda` il limite era temporaneo. Ogni passaggio usa un nuovo montaggio client e la negoziazione libera di NFSv3 TCP. Il client ha ottenuto sia `rsize` sia `wsize` pari al massimo del server. I due passaggi a 512 KiB condividono la stessa istanza NFSD. I dati sono sintetici in RAM, con 32 MiB letti e 1 MiB più 37 byte scritti per passaggio.

| Ordine e KiB | READ / WRITE | Lettura MiB/s | Primo MiB ms | Intervalli p95 / max ms | Scrittura fino a fsync ms | CPU globale in tick | MemAvailable min ai bordi KiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 · 64 | 512 / 17 | 103,68 | 10,67 | 11,00 / 11,36 | 18,73 | 161 | 422.316 |
| 2 · 256 | 128 / 5 | 110,99 | 11,99 | 9,00 / 9,01 | 15,11 | 256 | 421.044 |
| 3 · 512 | 64 / 3 | 110,80 | 15,95 | 9,10 / 9,12 | 14,89 | 166 | 421.704 |
| 4 · 512 | 64 / 3 | 110,77 | 15,93 | 9,04 / 9,04 | 14,83 | 156 | 420.492 |
| 5 · 256 | 128 / 5 | 108,85 | 12,69 | 11,22 / 11,35 | 15,03 | 161 | 421.720 |
| 6 · 64 | 512 / 17 | 96,97 | 10,84 | 11,63 / 28,85 | 16,32 | 210 | 421.792 |

- **Lettura.** N256 guadagna il 7,05% e il 12,25% rispetto al riferimento dei rispettivi ordini. La banda del riferimento di ritorno scende del 6,47% e il relativo intervallo server registra 119 segmenti TCP ritrasmessi globalmente. L’attribuzione a una RPC precisa è impossibile. Il vantaggio esiste anche all’andata, dove il contatore resta fermo. Nessun errore o reinvio RPC del client nei trasferimenti.
- **Primo MiB e continuità.** Il tempo fino alla prima consegna aumenta con il limite. Con N512 si attendono altri 3,97 e 3,24 ms rispetto a N256. La banda cambia di −0,17% e +1,77%. I 31 intervalli successivi da 1 MiB non indicano un peggioramento sistematico con N512. Il p99 coincide con il massimo per la numerosità disponibile.
- **Scrittura.** Un solo COMMIT per passaggio. I sei confronti SHA sul server concordano con il client, comprese le scritture corte finali. N512 risparmia circa 0,23 e 0,20 ms rispetto a N256. La differenza fra i due riferimenti è 2,41 ms. La persistenza dopo perdita di alimentazione non è verificabile su tmpfs.
- **Costo.** Le finestre NAS includono preparazione, controlli, lettura, scrittura e smontaggio. Il costo globale sui 33 MiB e 37 byte utili è 48,79 / 77,58 / 50,30 / 47,27 / 48,79 / 63,64 ms/MiB. Il secondo intervallo è più lungo e include un rinnovo della protezione. Non è dimostrato un risparmio di CPU sul NAS. I due campioni di memoria per passaggio non misurano il picco.
- **Trasferibilità.** Si confermano le 16, 4 e 2 READ per MiB con domanda ampia. Il server conta una READ in più per il marcatore. Entrambi i controller SATA registrano zero IRQ nelle sei finestre. Restano separati i dati locali del RAID1, la concorrenza simulata e il costo del servizio fisico. Nessuna prova SMB o dashboard sotto questo carico. Il beneficio atteso dall’aumento ulteriore del limite non giustifica il ritardo iniziale per i lettori brevi.

Il laboratorio ha verificato la continuità durante un cambio di pubblicazione al secondo passaggio. Negli altri cinque le prove sono rimaste identiche. All’arresto iniziale i processi erano già assenti, quindi l’attesa aggiuntiva non è intervenuta. Smontaggi, ritorno esplicito a 64 KiB, servizio ordinario e rimozione dell’area in RAM sono verificati.


## Quali risultati restano validi quando interviene la protezione?

Sul Feroceon la prima sessione si ferma dopo l’arresto del servizio ordinario, prima della creazione dell’export temporaneo. Cambiano i processi al rientro. Il motivo preciso del veto resta indeterminato. Prima della seconda sessione la diagnostica è stata estesa per fase. Il ripristino è stato ricontrollato nel guest ARM926 anche interrompendo il canale.

La **seconda sessione** raggiunge il riferimento a 64 KiB. Un solo PC monta in NFSv3 TCP l’unico export temporaneo, in RAM. Sia `rsize` sia `wsize` valgono 65.536 byte. I risultati seguenti descrivono quel trasferimento. La finestra è esclusa dai confronti fra profili.

| Evidenza | Esito e limite |
| --- | --- |
| Lettura client | 32 MiB integri in 317,39 ms, **100,82 MiB/s**, 512 READ. Tra 32 consegne da 1 MiB il p50 dei 31 intervalli è 9,40 ms, il p95 11,35 ms, il massimo 16,39 ms. |
| Scrittura e sincronizzazione | 1 MiB e 37 byte in 17 WRITE, una COMMIT e 16,74 ms in `fsync`. Riapertura, confronto dei byte ed estremo finale riusciti. La rilettura non genera READ del contenuto sul server. |
| Controllo sul NAS | I 513 READ del server includono il marcatore di 65 byte. Il secondo controllo di protezione dopo il campione finale è raggiungibile solo dopo il confronto positivo del digest del file sul server e la verifica degli inode. La ricevuta del digest sarebbe stata scritta dopo quel controllo. Manca quindi il valore registrato, che nel replay resta nullo. |
| Telemetria | Nessuna ritrasmissione RPC nei tratti utili. Il server conta 208 tick occupati, di cui 139 di sistema e 22 in softirq. Il periodo compreso tra i due campioni dura fra 2,57 e 2,71 s, con preparazione e verifiche. Non consente di isolare il costo CPU della lettura né della scrittura. |
| Protezione | Veto `protection` prima della conferma finale. La traccia non distingue uno stato attivo da una pubblicazione in corso. Nessun passaggio al profilo successivo. |
| Ripristino | Smontaggio client verificato nella seconda sessione. In entrambe, ritorno esplicito a 65.536 byte, due worker, export e policy originari verificati, area temporanea rimossa. |

La prova documenta il percorso RPC e la sincronizzazione in RAM. Restano da verificare la durabilità sul volume, la lettura da disco tramite NFS e gli effetti combinati sui servizi. I dati del 7042 provengono da una misura locale indipendente.

Il [manifesto NFS](evidence/opt-02-phy/v5/manifest.json) e le [impronte](evidence/opt-02-phy/v5/SHA256SUMS.txt) collegano le due sessioni ai [campioni anonimi](evidence/opt-02-phy/v5/samples.json). Salvare nella stessa directory anche il [riduttore client](evidence/opt-02-phy/v5/client.py.txt), il [riduttore server](evidence/opt-02-phy/v5/frames.py.txt), il [replay](evidence/opt-02-phy/v5/replay.py.txt) e i [risultati](evidence/opt-02-phy/v5/results.json). Usare i comandi in fondo alla pagina. La riduzione coincide con quella dei dati originali. I log privati servono a verificare il ramo di arresto e il rilascio del servizio.

### Perché il processo era ancora visibile dopo l’arresto?

Nella terza sessione sul NAS i cinque controlli di protezione, compreso quello del rientro, risultano favorevoli. Il launcher conclude l’arresto con codice zero. Le porte NFS, i worker e la tabella degli export risultano vuoti, ma `pidof` vede ancora `rpcbind`. Il banco rinuncia a creare l’export di prova. Il servizio ordinario è ripristinato. La traccia non contiene l’identità completa né lo stato di quel processo.

Il [launcher distribuito](https://github.com/LoreXaI/Revival-OS/blob/b91e2f88ebcf1495e5d9201666c8a39709bf2191/buildroot/full-system/revival-nfs-read-only) verifica il PID e l’eseguibile con `start-stop-daemon -K -t`. Nel guest ARM926, con BusyBox della candidata, un processo `rpcbind` terminato e ancora in attesa di raccolta da parte del padre riproduce la divergenza. Lo strumento del launcher restituisce 1 e `pidof` restituisce 0. Dopo la raccolta entrambi restituiscono 1. La prova identifica una spiegazione possibile. Il primo tentativo del test nel guest è escluso perché il binario di verifica era su un supporto senza permesso di esecuzione.

La correzione riguarda esclusivamente il banco. Prima del controllo globale si può attendere al massimo un secondo solo per i due processi originari ancora in stato Z, confrontando nome, PID e istante di creazione. Nessun segnale aggiuntivo. Un processo vivo o una prova ambigua fermano la sessione. Nel guest il veto persiste se il padre trattiene il processo, mentre la raccolta dopo 400 ms consente di proseguire. Le due letture della protezione al termine di ogni trasferimento controllano anche la continuità fra pubblicazioni, inclusa la cronologia delle cinque condizioni di blocco.

Il [manifesto del controllo dei processi](evidence/opt-02-phy/v6/manifest.json) contiene le impronte delle console private. Scaricare le [impronte degli allegati](evidence/opt-02-phy/v6/SHA256SUMS.txt), gli [eventi](evidence/opt-02-phy/v6/episodes.json), il [controllo degli eventi](evidence/opt-02-phy/v6/closure.py.txt) e il suo [esito](evidence/opt-02-phy/v6/closure.json). Per i trasferimenti usare i [campioni](evidence/opt-02-phy/v6/samples.json), le funzioni del [client](evidence/opt-02-phy/v6/client.py.txt) e del [server](evidence/opt-02-phy/v6/frames.py.txt), il [replay](evidence/opt-02-phy/v6/replay.py.txt), le [metriche](evidence/opt-02-phy/v6/results.json), il [confronto](evidence/opt-02-phy/v6/compare.py.txt) e il [riepilogo](evidence/opt-02-phy/v6/comparisons.json).

```sh
sha256sum -c SHA256SUMS.txt
python3 -B closure.py.txt | cmp - closure.json
python3 -B replay.py.txt | cmp - results.json
python3 -B compare.py.txt results.json | cmp - comparisons.json
```

L’[inventario completo rispetto alla 1.90](evidence/opt-02-phy/v6/changes.tsv) si riferisce ai sorgenti della candidata `db7732f`.

## Quante operazioni arrivano al 7042?

**Il passaggio da 128 a 256 KiB dimezza le letture e gli interrupt del 7042 nei due confronti fisici in ordine inverso.** A ogni passaggio il lettore apre di nuovo lo stesso file sintetico anonimo sul RAID1, verifica che tutte le pagine siano assenti dalla cache e controlla i 128 MiB fino all’ultimo byte. Varia solo l’anticipo del volume. I limiti dei membri restano invariati.

| Passaggio | Anticipo KiB | Letture MD e rd0 | IRQ 7042 | MiB/s locali | p95 ms per MiB | CPU lettore ms/MiB | CPU globale ms/MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Controllo 1 | 128 | 1.024 | 1.024 | 86,03 | 20,79 | 10,63 | 16,64 |
| Controllo 2 | 128 | 1.024 | 1.032 | 71,55 | 18,14 | 11,83 | 16,41 |
| Andata 1 | 128 | 1.024 | 1.024 | 52,51 | 35,60 | 11,60 | 23,05 |
| Andata 2 | 256 | 512 | 512 | 78,66 | 20,69 | 9,61 | 20,78 |
| Ritorno 1 | 256 | 512 | 512 | 86,92 | 14,16 | 10,92 | 16,02 |
| Ritorno 2 | 128 | 1.024 | 1.024 | 69,27 | 31,83 | 10,84 | 19,84 |

La colonna delle letture riporta lo stesso conteggio ai due livelli, senza sommarli. A ogni passaggio MD e rd0 registrano 262.144 settori ciascuno, rd1 nessuna lettura. Zero fusioni di lettura sui membri, zero interrupt SATA Kirkwood. Sul 7042 si passa da otto a quattro IRQ per MiB. Il secondo controllo comprende anche tre scritture MD e cinque per membro, con 24 e 28 settori rispettivamente. Questo intervallo resta separato. Dai contatori aggregati non si ricava un rapporto fisso tra richieste e interrupt.

Il p95 usa 128 intervalli da un MiB. Il costo CPU globale esclude iowait e include le altre attività fra le due fotografie dei contatori, più distanti dei tempi del lettore. Cala del 9,83% e del 19,29% nelle due coppie, ma la sua deriva fra i due riferimenti è del 13,90%. Per il lettore il segno cambia. La variazione di banda fra controlli e la concentrazione delle letture su un membro limitano la generalizzazione. **Resta attivo il valore originario di 128 KiB.** Per scegliere un valore globale contano anche le interruzioni e il secondo lettore, discussi nella controprova HTTP.

### Come è stato verificato il rientro?

Il primo tentativo si è fermato prima dell’avvio. Al successivo controllo i dati di alimentazione avevano sette secondi e gli attributi SMART 560, oltre i 300 ammessi. La causa esclusiva del primo veto resta indeterminata. Una sola lettura protetta di 4 KiB ha preceduto il rinnovo ordinario. La seconda preparazione ha eseguito anche il controllo di ammissione completo prima del via.

Il file di prova è rimasto privo di nome e di collegamenti, con accesso riservato a root. Nessuna modifica ai permessi della radice condivisa. Il custode ha verificato il ritorno a 128 KiB e la chiusura del lettore. B ha confermato separatamente RAID inattivo, due membri sincronizzati, zero errori e mismatch, rimozione dell’area temporanea in RAM. In ARM926 anche la perdita del controllo al quarto passaggio ha lasciato 128 KiB e impedito l’avvio tardivo del lettore.

### Come confrontare i due banchi?

Scaricare [manifesto](evidence/opt-02-phy/v3/manifest.json), [impronte](evidence/opt-02-phy/v3/SHA256SUMS.txt), [riduttore delle letture](evidence/opt-02-phy/v3/raid.py.txt), [riduttore dei contatori](evidence/opt-02-phy/v3/reduce.py.txt), [campioni Feroceon](evidence/opt-02-phy/v3/feroceon.json), [risultato fisico](evidence/opt-02-phy/v3/feroceon-result.json), [campioni ARM926](evidence/opt-02-phy/v3/arm926.json) e [risultato del guest](evidence/opt-02-phy/v3/arm926-result.json). Conservare i nomi nella stessa cartella. Il guest riproduce la geometria delle letture. Gli IRQ del 7042 si misurano sul NAS.

```sh
sha256sum -c SHA256SUMS.txt
for f in arm926 feroceon; do
    python3 -B raid.py.txt "$f.json" | cmp - "$f-result.json" || exit 1
done
```

## Quanto si legge in più quando il client si ferma?

Un avvio ARM926 con LDMIA-U confronta dieci schemi a passi da 64 KiB, ciascuno su sei passaggi. Prima di ogni schema il lettore verifica a cache fredda lo stesso file sintetico da 128 MiB. Venti millisecondi dopo la chiusura confronta la residenza con i settori letti. I byte in eccesso sono quelli oltre i dati distinti richiesti. Possono servire se il client riprende la lettura.

| Dati richiesti | Eccedenza a 128 KiB | Eccedenza a 256 KiB |
| --- | ---: | ---: |
| Primi 64 KiB | 64 KiB | 64 KiB |
| Primi 128 KiB | 128 KiB | 256 KiB |
| Primi 256 KiB | 128 KiB | 384 KiB |
| Due flussi da 256 KiB in regioni separate | 320 KiB | 832 KiB |
| Sedici blocchi con passo da 2 MiB | 64 KiB | 64 KiB |
| Sedici blocchi a posizioni pseudocasuali | 0 | 0 |

Nei 60 casi coincidono settori MD, somma sui membri e pagine residenti convertite in settori. Due processi e due descrittori intercalati danno lo stesso bilancio. La simultaneità dei due processi non è garantita. Il secondo descrittore trova già tutte le 16 pagine del primo blocco o del successivo a entrambe le regolazioni.

**Decisione sul volume.** Conservare 128 KiB. A 256 KiB il risparmio sulle letture lunghe è confermato sul 7042, ma il costo degli arresti anticipati si ripete nel guest e il secondo lettore HTTP rallenta in entrambi gli ordini. La prova locale sul NAS non copre queste interazioni. Per riaprire la scelta globale occorre misurare il beneficio netto con accessi parziali e simultanei su un volume isolato. Restano invariati i singoli dischi e le pipe.

La [scheda](evidence/opt-02-phy/v4/metodo.txt) descrive [lettore sintetico](evidence/opt-02-phy/v4/reader.c.txt), [60 osservazioni](evidence/opt-02-phy/v4/result.json) e [riepilogo](evidence/opt-02-phy/v4/summary.json). Con [replay](evidence/opt-02-phy/v4/replay.py.txt), [manifesto](evidence/opt-02-phy/v4/manifest.json) e [impronte](evidence/opt-02-phy/v4/SHA256SUMS.txt) nella stessa directory eseguire `sha256sum -c SHA256SUMS.txt` e `python3 -B replay.py.txt | cmp - summary.json`.

## I due servizi lavoravano davvero insieme nel guest?

Nel primo confronto ARM926 i processi lettore e scrittore si sovrappongono in tutte le dodici coppie. Durante ciascuna lettura i contatori del server riportano **zero WRITE e zero COMMIT**. Con richieste applicative da 64 KiB e readahead di 256 KiB sia N256 sia N512 usano 64 READ per 8 MiB. Il p95 del lettore sale da 5,41 a 7,00 ms e da 6,38 a 8,07 ms nei due ordini. Non si può attribuire questo aumento a WRITE simultanee sul server. L'ultimo tratto di scrittura in memoria termina fra 99 e 175 ms dopo l'ultima lettura.

Con `fsync` ogni MiB si osservano WRITE e COMMIT durante la lettura in tutte le 14 coppie. Con readahead di 128 KiB il passaggio da N256 a N512 riduce la durata della coppia di 6,88 e 8,67 ms e il p95 del lettore da 8,79 a 6,42 ms e da 10,42 a 9,15 ms. Il lettore termina però più tardi. Con readahead di 256 KiB la durata cambia di −13,06 e +17,11 ms. Il risultato dipende dal carico e dall’ordine. Le CPU del client e del server condividono il core emulato.

## Cosa cambia per HTTP e streaming?

Con pipe da 64 KiB, due GET da 264 MiB per variante in ordini opposti danno queste medie sul RAID1 sintetico. Le quantità lette restano uguali per ogni percorso.

| Percorso ARM926 | Letture membri a 128 → 256 KiB | IRQ SCSI virtuali | p95 del secondo lettore a due Range, ms per 128 KiB |
| --- | ---: | ---: | ---: |
| Lighttpd 1.4.81 della candidata | 2.118,5 → 1.075 | 2.135,5 → 1.088,5 | 6,77 / 8,47 → 8,86 / 11,14 |
| Invio di ReadyMedia 1.3.3 estratto dal servizio | 2.114 → 1.074 | 2.129,5 → 1.083 | 11,43 / 10,30 → 8,34 / 9,31 |

La colonna delle latenze riguarda una prova separata con due richieste Range da 32 MiB. Il percorso media esclude scanner, catalogo e negoziazione DLNA. Con interruzione dopo 64 KiB verificati, il percorso media registra 2.048 / 768 settori a 128 KiB e 4.864 / 4.864 a 256 KiB. Il contatore a 100 ms dalla chiusura non dimostra lo svuotamento della coda. La pipe maggiore cambia anche il segno di questa differenza. Per i risultati a pipe da 256 KiB, il disallineamento degli header e il costo di `sendfile`, vedere le [controprove del simulatore](https://github.com/LoreXaI/Revival-OS/blob/7f28d58faefa5c9be93c1d14d5ce8d599387732b/wiki/docs/testing/opt02phy.md).

## Come rientra il banco in caso di interruzione?

Nel guest ARM926 il limite NFS iniziale è stato fissato a 65.536 byte. Con demoni reali e adattamenti per loopback, policy e protezioni simulate, il servizio originario è tornato in esecuzione dopo il ciclo completo, dopo un'interruzione durante l’arresto e dopo la chiusura del canale a 256 KiB. I sei passaggi usano blocchi numerati e verificano la scrittura di 1 MiB e 37 byte. Una prima esecuzione è esclusa perché il client di prova non inviava il segnale di presenza durante l’attesa.

Sul volume sintetico il ritorno a 128 KiB è riuscito dopo tre interruzioni con segnale e dopo la chiusura del canale a 256 KiB in quattro revisioni della prova. Il lettore tardivo è stato respinto. Questi test usano canali locali e verificano la logica di ripristino. Il trasporto, le identità fisiche e gli IRQ del 7042 richiedono riscontri sul NAS.

Il [manifesto delle controprove](evidence/opt-02-phy/v2/manifest.json) distingue anche i tentativi esclusi. Le [impronte](evidence/opt-02-phy/v2/SHA256SUMS.txt) coprono [campioni](evidence/opt-02-phy/v2/samples.json), [riduttore](evidence/opt-02-phy/v2/replay.py.txt) e [risultati](evidence/opt-02-phy/v2/results.json). Usare gli stessi comandi della prima serie in ciascuna cartella.

## Come è stata verificata la composizione N256? {#installazione-n256}

La [modifica al launcher](https://github.com/LoreXaI/Revival-OS/commit/db7732f14d93c5af056107148564c28b5e3ce757) è l’unico cambiamento di produzione rispetto alla p1 di OPT-01. La nuova partizione USB da 128 MiB differisce in quattro blocchi da 4 KiB, tre per il contenuto del launcher e uno per i metadati. Il percorso di scrittura resta un collegamento allo stesso script. Le ricostruzioni coincidono e il controllo del filesystem è pulito. LDMIA-U, CTR, MC-14, SATA-01B e la manutenzione risultante da SCHED-00 restano invariati.

- **Avvio dei servizi.** Due boot ARM926 con Linux 6.12.119 e RAID1 sintetico, metadati 1.0, coprono dieci montaggi con NFSv3 TCP sul loopback. Il client negozia 64 KiB sul riferimento, 256 KiB in sola lettura e per due avvii in scrittura, poi di nuovo 64 KiB al ritorno. Il guest usa adattamenti per rete, policy e disponibilità del volume. Il primo tentativo si è fermato prima dell’avvio del servizio perché il filesystem sintetico era montato in sola lettura. Nei due avvii successivi le scritture da 1.048.613 byte sono state sincronizzate e verificate dal client e sul volume sintetico.
- **Guasti.** Verificati il rifiuto della scrittura in sola lettura, l’errore di risorsa occupata quando NFSD è attivo, la pulizia dopo un errore simulato successivo all’apertura e un recupero da intenzione sintetica. Arrestare il servizio lascia il limite impostato. Il ritorno a caldo richiede di ripristinare il massimo precedente a servizio fermo e verificarlo. Il ripristino della sola policy di export non annulla il limite.
- **Aggiornamento e ritorno.** Il soccorso ARM926 verifica entrambi gli ordini. Ogni prova installa la destinazione e torna alla sorgente, rilegge la p1, controlla il contenuto della seconda partizione e i due intervalli GPT. Ogni ordine respinge una firma errata e due tentativi con p2 montata. Le prove usano chiavi di laboratorio. Il pacchetto di ritorno per il NAS è distinto.

**Verifica dopo il riavvio del NAS.** L’aggiornamento della partizione di sistema da `f831bdda` a `809b8018` ha raggiunto lo stato `installed`. La tabella GPT coincide con quella iniziale e la partizione di stato è montata. Coincidono le impronte del Device Tree, delle note di kernel e moduli e dei sette file previsti. Il server ha ripreso l’unica esportazione protetta in lettura e scrittura con NFSv3 TCP, due worker e massimo effettivo di **262.144 byte**. Il RAID1 è inattivo, entrambi i membri sono sincronizzati sul 7042, l’anticipo è 128 KiB e i contatori di disallineamenti MD ed errori ext4 sono a zero.

Samba ha ripreso il profilo S1. Media e rTorrent sono attivi, aMule è fermo come previsto. Il servizio web è in esecuzione e il marcatore TLS è presente. GE0 ha negoziato il gigabit, GE1 è scollegata. Il riscontro al nuovo avvio è passivo. I sei trasferimenti sul Feroceon risalgono alla prova temporanea su RAM. Il pacchetto di ritorno firmato ripristina la precedente p1 con CTR e MC-14. Il ritorno fisico resta disponibile in caso di necessità. Il ripristino in ARM926 riguarda le due immagini esatte, con firme di prova.

Il [manifesto v7](evidence/opt-02-phy/v7/manifest.json) collega le [prove ARM926](evidence/opt-02-phy/v7/guest.json) alla [verifica sul NAS](evidence/opt-02-phy/v7/installation.json). Per ripetere il confronto nella cartella v7 usare le [impronte](evidence/opt-02-phy/v7/SHA256SUMS.txt), il [riduttore](evidence/opt-02-phy/v7/replay.py.txt) e il [risultato atteso](evidence/opt-02-phy/v7/results.json) con i comandi seguenti.

## Come ripetere la riduzione?

Nella cartella del [manifesto](evidence/opt-02-phy/v1/manifest.json) verificare le [impronte](evidence/opt-02-phy/v1/SHA256SUMS.txt) ed eseguire il [riduttore](evidence/opt-02-phy/v1/replay.py.txt) sui [campioni](evidence/opt-02-phy/v1/samples.json). Confrontare l'uscita con i [risultati](evidence/opt-02-phy/v1/results.json). Il replay è locale e non avvia servizi. La riproduzione delle immagini richiede l'archivio privato.

```sh
sha256sum -c SHA256SUMS.txt
python3 -B replay.py.txt | cmp - results.json
```
