# Serie C sul TS-419P+

Questa qualifica copre la diagnostica C0, il credito TX di C1 e il credito separato di refill di C2 sul Kirkwood reale. C2+C0 rimane il riferimento sperimentale, con impostazioni native RX 250 µs e TX 0 µs. I dati non giustificano una nuova impostazione predefinita. Il confronto delle taglie READ è documentato a parte. [Metodo offline della serie C](tools/ethernet/c-series-qualification.md) · [Matrice SMB in ARM926](smb-arm926-read.md)

## Identità, avvio e perimetro

| Immagine | SHA-256 della sezione `.notes` |
|---|---|
| r4 OFF ricostruita | `04cb150c538379d65dd46de961c9aaef2b87b7242089ff43d123776ae929b007` |
| r4+C0 | `f1bc8ad9115b6b528e38bdaf62f127ac6e8464aacbd87d6458194529494298b1` |
| C1+C0 | `d7484001188fbd7007d7e709b13f6b77dcb02e33621ce3b9288069fbd669a052` |
| C2+C0 | `7c25219c0186714a822db6d9b274cd7888ac63595f4d834e90472f2fcb5678e9` |

Le riletture NOR dopo ciascuna installazione hanno coinciso con il piano. I supporti erano fuori dal NAS durante il recupero e lo smoke test in RAM. Su C1 e C2 i trasferimenti di 4 MiB in entrambe le direzioni hanno verificato l’integrità. L’avvio ordinario da USB ha importato il RAID1 completo con ext4 in lettura-scrittura e zero errori registrati. Il banco sostenuto usa file sintetici separati e RAID inattivo. La diagnostica C0 è quella di base e gli snapshot MMIO sono spenti. C1 e C2 usano credito TX 64. C2 concede inoltre fino a 64 tentativi di refill per callback.

## C0 e uso quotidiano

Nel primo confronto OFF/C0, CPU per MiB è variata di −1,72% e −1,92% rispettivamente con NFS limitato e libero. Nel caso libero si osserva +10,5% di IRQ/MiB. Il campione dimostra la praticabilità dello strumento con questi carichi e lascia aperta una stima più precisa del suo costo.

Due sessioni leggere di circa 15 minuti hanno confrontato r4+C0 e C1+C0. La CPU impegnata è passata da 28,08% a 28,05%, gli IRQ/s da 59,85 a 58,69 e i poll da 58.330 a 57.964. Su C1 sono stati verificati tre streaming DLNA, quattro copie SMB, letture NFS e SFTP e i trasferimenti rTorrent fra peer LAN controllati. aMule si è connesso e ai due campioni segnava zero traffico. Una richiesta File Manager su C1 ha dato errore HTTP, senza codice conservato. Le due successive sono riuscite. Nessun IRQ non gestito, overrun o fallimento di refill negli intervalli. Le due istantanee di ciascuna sessione aggregano tutta la porta e non attribuiscono gli eventi ai singoli servizi.

## C1 e r4 con la stessa diagnostica

Stesso carico SMB cifrato, NFS, offerta e raccolta agli estremi. Due gruppi da tre finestre di 60 secondi. Tutte le copie osservate sono verificate. Per ciascuna immagine sono state raccolte 120 risposte dashboard valide. Nessun IRQ non gestito, overrun RX o fallimento di allocazione del refill osservato. I file e il listener isolato sono stati rimossi a fine prova. Il limite programmato delle finestre ha fermato SMB in tutte e dodici le prove. [Contatori e limiti della diagnostica](tools/ethernet/c0/README.md)

| Indicatore, mediana di tre finestre | NFS a 8 MiB/s r4+C0 → C1+C0 | NFS libero r4+C0 → C1+C0 |
| --- | ---: | ---: |
| Poll/MiB utile | 80,04 → 87,17 | 74,16 → 86,85 |
| IRQ/MiB utile | 64,92 → 74,90 | 58,41 → 73,98 |
| Descrittori TX/frame MAC | 2,159 → 2,186 | 2,177 → 2,217 |
| Frame MAC TX/IRQ | 11,50 → 9,88 | 12,67 → 10,03 |
| Frame MAC TX/poll | 9,33 → 8,50 | 9,97 → 8,55 |
| Poll/IRQ | 1,233 → 1,164 | 1,270 → 1,174 |
| Richieste di completamento NAPI/MiB | 64,93 → 74,90 | 58,41 → 73,99 |
| CPU s/milione di frame MAC TX | 137,70 → 138,21 | 56,65 → 57,86 |
| CPU totale ms/MiB utile | 102,33 → 102,29 | 41,98 → 42,92 |
| Softirq ms/MiB utile | 5,25 → 5,56 | 5,50 → 5,52 |
| Descrittori TX recuperati/poll | 20,14 → 18,60 | 21,74 → 19,00 |
| Poll senza lavoro | 1,12% → 1,13% | 0,90% → 0,95% |
| Ritorni a budget pieno | 18,88% → 14,08% | 21,24% → 14,81% |
| SMB, MiB/s | 2,27 → 2,40 | 1,07 → 1,07 |
| Throughput aggregato, MiB/s | 10,20 → 10,30 | 24,83 → 24,13 |
| Pausa massima SMB, s | 8,9 → 8,5 | 13,7 → 13,7 |
| Dashboard p95, s | 1,76 → 1,79 | 2,35 → 2,52 |
| Dashboard p99, s | 2,03 → 1,99 | 2,42 → 2,60 |

Gli IRQ e i poll per MiB aumentano in ciascuno dei sei confronti appaiati. I ritorni a budget pieno scendono da 97.360 a 78.848, mentre le richieste di completamento salgono da 382.692 a 454.698. Il minor numero di ripoll per credito si accompagna quindi a più callback complessive nel carico osservato. La sequenza locale di riconoscimento e riarmo resta quella della r4, ma la cadenza può cambiare. I contatori registrano richieste di completamento. La durata delle callback e la causa precisa del maggior numero di ingressi restano da qualificare.

A NFS libero, la mediana dei frame MAC buoni per SKB accettato scende da 21,46 a 18,91 e il rapporto poll/SKB resta vicino a due (2,162 → 2,134). Anche il contatore globale TCP delle ritrasmissioni è più alto in tutte le finestre C1. Queste differenze richiedono un’analisi per connessione prima di attribuire il maggior numero di IRQ per MiB alla sola cadenza NAPI.

`rx_discard` passa da 104 a 154 sugli stessi sei intervalli. La direzione per singola finestra varia. Lo scarto è un contatore aggregato del MAC e si riporta a parte da refill e overrun. Le serie sono sequenziali. Nella seconda finestra, la r4 aveva cinque pagine NFS già residenti su 196.608, contro zero su C1. Escludendo quella coppia, gli aumenti di poll e IRQ per MiB restano presenti nelle due repliche a NFS libero.

## C2 a valori nativi

C2 combina il credito TX 64 di C1 e il credito separato per i tentativi di refill RX. Il confronto con C1 e r4 usa lo stesso C0 di base, snapshot MMIO spenti, coalescenza RX 250 µs e TX 0 µs verificata su C1 e C2, e sei finestre da 60 secondi per immagine. Le serie sono state acquisite in sequenza.

| Mediana di tre finestre | NFS 8 MiB/s r4 → C1 → C2 | NFS libero r4 → C1 → C2 |
|---|---:|---:|
| IRQ/MiB | 64,92 → 74,90 → 65,94 | 58,41 → 73,98 → 53,36 |
| Poll/MiB | 80,04 → 87,17 → 80,82 | 74,16 → 86,85 → 72,29 |
| Frame MAC TX/IRQ | 11,50 → 9,88 → 11,20 | 12,66 → 10,03 → 13,86 |
| CPU totale, ms/MiB | 102,33 → 102,29 → 101,54 | 41,98 → 42,92 → 41,91 |
| Softirq, ms/MiB | 5,25 → 5,56 → 5,06 | 5,50 → 5,52 → 5,67 |
| SMB, MiB/s | 2,27 → 2,40 → 2,40 | 1,07 → 1,07 → 1,07 |
| Throughput aggregato, MiB/s | 10,20 → 10,30 → 10,27 | 24,83 → 24,13 → 24,85 |
| Pausa massima SMB, s | 8,9 → 8,5 → 8,5 | 13,7 → 13,7 → 13,5 |
| Dashboard p95, s | 1,76 → 1,79 → 1,90 | 2,35 → 2,52 → 2,32 |
| Dashboard p99, s | 2,03 → 1,99 → 1,98 | 2,42 → 2,60 → 2,55 |

In confronto a C1, C2 registra meno IRQ e meno poll per MiB in tutte le sei coppie. Con NFS libero le mediane si riducono del 27,9% e del 16,8% rispettivamente. Rispetto a r4, il calo IRQ a NFS libero si ripete in tre coppie, anche escludendo la coppia con lieve differenza nella cache. Il costo CPU per MiB è sostanzialmente equivalente alla r4. Il vantaggio sugli IRQ non si traduce in un aumento misurato del throughput SMB e il p95 della dashboard peggiora rispetto a r4 in tutte le finestre a NFS limitato.

Sei finestre C2 valide, tutte le copie integre, 120 risposte dashboard valide. Nessun errore RX/TX, overrun RX, IRQ non gestito o fallimento di refill osservato. Scarti MAC RX grezzi 104 su r4, 154 su C1 e 56 su C2. I contatori e il carico orientato alla trasmissione non misurano il deficit di refill massimo fra i due estremi.

[Dati per finestra](smb-server-data/ethernet-c-series/native-windows.tsv) · [C1 rispetto a r4](smb-server-data/ethernet-c-series/c1-vs-r4.csv) · [C2 rispetto a C1](smb-server-data/ethernet-c-series/c2-vs-c1.csv) · [C2 rispetto a r4](smb-server-data/ethernet-c-series/c2-vs-r4.csv) · [Sensibilità alla cache](smb-server-data/ethernet-c-series/c2-vs-r4-strict-cache.csv)

## Coalescenza temporanea

TS-419P+, stessa immagine C2+C0 e SMB READ 8 MiB. Si varia una direzione per volta. Ogni serie completa contiene tre finestre da 60 secondi per offerta NFS a 8 MiB/s e tre per offerta libera. SMB usa il listener cifrato di laboratorio. Le acquisizioni TCP accoppiano per cookie due letture intermedie dei socket SMB e NFS, circa al quinto e al cinquantacinquesimo secondo. Frame MAC, poll, IRQ, CPU e softirq coprono la finestra completa. La prova non include un check RAID fisico. [Guardia del banco](tools/ethernet/guard/README.md)

L’ordine effettivo è 250/0, 250/64, 250/32, 250/128, 125/0, 500/0, 64/0 e controllo 250/0. Non sono state modificate immagini, politiche permanenti o impostazioni del client. Lo stato 250/0 è stato riletto attraverso una nuova connessione dopo ogni intervento. Le tre finestre della stessa offerta sono sottocampioni di una serie sequenziale. Il controllo finale misura la variazione fra gli estremi della campagna. Le stime p99 per finestra usano 20 campioni ed equivalgono al massimo campionato.

### Arresti del banco

- **250/128, primo tentativo.** La prima finestra libera si è interrotta per scadenza del segnale di controllo, senza anomalia IRQ registrata. La replica ha completato tutte le sei finestre con la stessa guardia. Il primo tentativo è escluso dai riepiloghi.
- **64/0.** Due finestre integre. La seconda finestra libera si è interrotta per aumento di `unhandled` e variazione di `last_unhandled`. Il campione del kernel riporta 45 e circa 2.225 IRQ/s. Il valore esposto in `/proc/irq/N/spurious` è relativo alle osservazioni recenti del kernel. La serie è sospesa e le finestre parziali sono escluse dal confronto delle mediane.
- **250/0, primo controllo finale.** Il guardiano ha rilevato l’azzeramento di `unhandled` da 45 a 0 nella prima finestra libera, con `last_unhandled` invariato. Il primo tentativo resta escluso dal confronto. Nuovo controllo completo avviato con contatore a zero e guardia identica.

Per tutti gli arresti sono stati verificati rimozione delle fixture, ripristino 250/0, RAID integro e servizi attivi.

### Esito sul ferro

Sette serie complete, 42 finestre integre, 840 risposte dashboard valide e 84 coppie TCP univoche. Nelle finestre ammesse nessun nuovo IRQ non gestito, overrun RX o errore netdev. Il valore SMB per NFS libero è 1,07 MiB/s in ogni serie. Con NFS a 8 MiB/s la mediana SMB è 2,13 MiB/s in ogni serie. Le velocità sono misurate sul progresso utile nei 60 secondi, senza sommare le code TCP o i byte ritrasmessi.

| RX/TX µs, NFS libero | IRQ/MiB | Frame MAC TX/IRQ | CPU ms/MiB | Softirq ms/MiB | Dashboard p99, s | Ritrasmissioni segmenti per MiB TCP, SMB / NFS |
|---|---:|---:|---:|---:|---:|---:|
| 250/0 iniziale | 54,27 | 13,61 | 41,81 | 5,51 | 2,77 | 0,000 / 0,061 |
| 250/32 | 66,07 | 11,18 | 42,60 | 5,72 | 2,53 | 0,906 / 1,243 |
| 250/64 | 66,89 | 11,07 | 42,13 | 5,48 | 2,51 | 2,571 / 1,735 |
| 250/128 | 69,87 | 10,60 | 42,96 | 5,88 | 2,60 | 3,238 / 1,337 |
| 125/0 | 76,85 | 9,63 | 42,51 | 5,48 | 2,40 | 1,482 / 2,147 |
| 500/0 | 54,30 | 13,62 | 43,04 | 6,08 | 2,53 | 3,777 / 2,448 |
| 250/0 finale | 68,02 | 10,88 | 42,70 | 5,43 | 2,33 | 2,850 / 2,640 |

Lo stesso 250/0 passa da 54,27 a 68,02 IRQ/MiB e da 2,77 a 2,33 s di p99 a NFS libero. La variazione fra i controlli comprende i risultati TX 32 e 64 per gli IRQ/MiB e tutti i risultati alternativi per il p99. Il controllo finale mostra anche ritrasmissioni maggiori di quello iniziale su entrambi i socket. Una singola serie per variante non attribuisce queste differenze ai parametri del driver.

RX 500 accorpa più frame per IRQ rispetto al controllo finale con NFS libero. La CPU totale e la quota softirq per MiB crescono. Il throughput SMB resta uguale. RX 125 ha gli IRQ/MiB più alti e il suo p99 resta sopra il controllo finale. Il risultato mantiene RX/TX 250/0 come riferimento sperimentale. RX 64 rimane sospeso e nessuna coalescenza alternativa è stata resa persistente.

La serie finale si è chiusa con 250/0 confermato da una nuova connessione, C2+C0 avviata, RAID1 completo e in `idle`, ext4 in lettura-scrittura con zero errori e servizi operativi. Nessuna pubblicazione o ulteriore scrittura della NOR durante la matrice.

[Mediane e copertura](smb-server-data/ethernet-c-series/coalescence-matrix.tsv) · [Misure per finestra](smb-server-data/ethernet-c-series/coalescence-windows.tsv) · [Delta TCP anonimizzati](smb-server-data/ethernet-c-series/tcp-windows.tsv) · [Riduttore Python](tools/ethernet/reduce-c-series-coalescence.py)
