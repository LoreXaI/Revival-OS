# Quale limite NFS conviene alla 1.91?

**OPT-02-PHY · candidata 1.91 standalone · 30 dicembre 2026.** Il riferimento fisico usa NFSv3 TCP a due worker, massimo di 64 KiB e lettura anticipata di 128 KiB sul volume RAID1. La scelta fra 256 e 512 KiB richiede il confronto sul Feroceon. Sul RAID1 reale, a parità di settori letti, 256 KiB dimezzano gli interrupt del 7042 nel sequenziale locale. La configurazione di produzione resta invariata.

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

Per ciascuna proposta sono passati 61 casi su tre interpreti, compresa BusyBox ARM con comandi esterni simulati. Due ricostruzioni private dell'immagine per profilo sono identiche tra loro. Cambiano i tre blocchi del launcher e il blocco del suo inode. La verifica del filesystem e del collegamento per la modalità scrivibile è positiva. I 50 scenari sul readahead usano chiamate di sistema simulate. Restano da verificare sul sistema integrato il passaggio a lettura e scrittura e la persistenza della configurazione scelta.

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

## Come ripetere la riduzione?

Nella cartella del [manifesto](evidence/opt-02-phy/v1/manifest.json) verificare le [impronte](evidence/opt-02-phy/v1/SHA256SUMS.txt) ed eseguire il [riduttore](evidence/opt-02-phy/v1/replay.py.txt) sui [campioni](evidence/opt-02-phy/v1/samples.json). Confrontare l'uscita con i [risultati](evidence/opt-02-phy/v1/results.json). Il replay è locale e non avvia servizi. La riproduzione delle immagini richiede l'archivio privato.

```sh
sha256sum -c SHA256SUMS.txt
python3 -B replay.py.txt | cmp - results.json
```
