# OPT-02-PHY · N512 su md0

**N512 è compatibile nei due avvii ARM926.** Il limite più alto dimezza le RPC WRITE rispetto a N256. Il lettore a passi di 64 KiB esegue invece lo stesso numero di RPC READ. Con readahead md0 di 256 KiB il passaggio a N512 abbrevia il tempo totale della coppia ma aumenta il p95 del lettore in entrambi gli ordini. Conservare N256 come riferimento per il confronto fisico.

Profilo nativo Linux 6.12.119 LDMIA-U, pipe originale, RAID1 sintetico a due membri metadata 1.0, NFSv3 TCP loopback, due worker, export sync, secure, root_squash, all_squash. Fixture isolata di OPT-02 su 256 MiB di RAM. Prima le letture RO e poi le scritture RW con directory dedicata. In entrambi i casi si prova il rifiuto della scrittura fuori dalla directory. Il client negozia liberamente salvo il controllo `locked`. Gli script esercitano direttamente NFSD e mount.nfs. Nessuna installazione sul NAS o verifica fisica del launcher della candidata.

### Come leggere il confronto

[Previsioni](FORECAST.md) congelate prima del primo boot. La prima compilazione esclusa per un confronto tra offset signed e unsigned non aveva prodotto alcuna misura. Due ordini inversi e sei profili per ciascuna modalità, 24 mount e 60 tratti cronometrati. Ciascun tratto contiene 128 chiamate logiche di 64 KiB, ultima eventualmente corta. p95 al rango superiore, intervalli lato client. Scritture misurate fino al ritorno di fsync, con attesa di fsync separata dai 128 intervalli. Apertura, chiusura e confronto dei byte fuori tempo. I tempi dipendono da TCG, backend e pianificazione host.

| Massimo KiB | RA md0 KiB | READ per file | WRITE per file | Letture membri a freddo | Durata lettore + scrittore ms | p95 lettore ms |
| --- | --- | --- | --- | --- | --- | --- |
| 64 | 128 | 128 | 128 | 66 | 606,94 / 596,49 | 9,74 / 7,88 |
| 256 | 128 | 64 | 32 | 64 | 525,74 / 576,94 | 5,84 / 8,77 |
| 512 | 128 | 64 | 16 | 64 | 571,66 / 529,10 | 7,14 / 8,03 |
| 256 | 256 | 64 | 32 | 34 | 544,90 / 510,51 | 5,41 / 6,38 |
| 512 | 256 | 64 | 16 | 34 | 514,55 / 502,22 | 7,00 / 8,07 |
| 512 client 64 | 128 | 128 | 128 | 64 | 601,16 / 609,56 | 9,31 / 6,52 |

- RX parte da offset 4095 su un file da 8 MiB, con controllo di lettura corta ed EOF. Il server fornisce 8 MiB e i membri restituiscono 16.384 settori totali. RH rilegge dall'inizio dopo DONTNEED sul file del client. Restano le RPC ma i membri non leggono settori. Il mount documenta la negoziazione. Il replay riconcilia proc3 e mountstats, senza traccia individuale dei pacchetti.
- WX scrive 8.384.500 B da offset 4095 creando un file lungo 8 MiB meno 13 B. Il lettore RD e lo scrittore WR operano poi su due file distinti di 8 MiB, con avvii ravvicinati senza barriera. In tutti i casi gli intervalli si sovrappongono. La durata di coppia va dal primo inizio all'ultima fine. Le statistiche globali dei due processi coincidono solo in parte e non si sommano.
- Per le 24 scritture si osservano 24 COMMIT, fsync e close riusciti, unmount client, arresto NFSD, sync e rilascio cache, confronto byte per byte sul volume, incluso il prefisso a zero. Il riassemblaggio finale controlla il payload di riferimento dopo check e repair con zero mismatch. Le fixture di scrittura sono rimosse prima del check. Questa prova non simula perdita di alimentazione, scrittura sul 7042 o persistenza a seguito di crash.
- Il costo CPU globale di WX a RA128 scende da 35,02 / 33,77 a 33,77 / 32,52 ms/MiB fra N256 e N512. La differenza equivale a un tick per prova su un guest che esegue anche il client. Non basta per scegliere N512. Il vettore di ricezione SunRPC di due worker richiede teoricamente 512 KiB ulteriori rispetto a N256. Le letture di MemAvailable ai bordi non misurano il picco né il solo costo del server.

### Replay senza rete

Da questa directory eseguire `sha256sum -c SHA256SUMS`, `python3 -B test_native512.py` e `python3 -B replay.py` con Python 3.11+. [Osservazioni](records.json) con digest dei grezzi privati, tempi monotoni in ns, tick a 100 Hz, settori da 512 B e conteggi RPC. Il replay ricostruisce anche i tempi di sincronizzazione. Per rilavorare i grezzi, usare solo una copia indipendente con `python3 -B replay.py extract /percorso/archivio`, contenente fw e rv. Conservare i dati pubblicati invariati.

Per ripetere i due avvii in una copia nuova fuori da Git occorrono gli ingressi privati di OPT-02, il kit dei moduli, gli archivi QK e `R` radice del progetto, `G` directory tools/raid1-opt-02/guest del checkout [11f62d7](https://github.com/LoreXaI/Revival-OS/tree/11f62d77d875f4bd9d5f309120771cd2bef9480f/tools/raid1-opt-02/guest) con la directory sorella raid1-opt-01 e `PY` interprete con pexpect. Il [launcher](guest.py) riusa quello OPT-02 ba616bf. Eseguire `nice -n 19 "$PY" -B guest.py fw:native:up:write rv:native:down:write` nella copia con R e G esportati. Lo script [services.sh](services.sh) è riservato al guest sintetico. Non lanciarlo sull'host. Il test di regressione verifica le ricevute pubblicate. In una nuova esecuzione è normale ottenere tempi diversi.
