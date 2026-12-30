# Kirkwood 1.91 · Che cosa sappiamo dei tempi sulla H3?

**Il supervisore C è già stato osservato durante RX e a riposo.** Le sei
ricezioni GE0 di OPT-03 e i due giri a riposo appartengono a DIAG v2 con
sostituzione in RAM. La misura globale a riposo sulla candidata ordinaria
con BBL attiva è arrivata dopo il congelamento di questa edizione.
[SIM-09](sim09.md) aggiunge 692 tick occupati su 12.045. Il simulatore conserva
i tempi sul Feroceon senza ritoccare i coefficienti delle campagne precedenti.

[Contesto della 1.91](https://github.com/LoreXaI/Revival-OS/blob/cde24dfb2c6046bbd2210ba141eaf0aff283e4ce/wiki/docs/testing/index.md)
· [Profili DIAG v3](diag-v3.md) · [Letture RAID1](raid1-read-01.md)
· [Misure Ethernet precedenti](eth06.md)

## Quale macchina descrive il dataset?

Il [profilo](evidence/h3-timing/v1/profile.json) fissa la candidata
`ff653518`, runtime `8a5b391b`, Linux 6.12.119 H3, p1 `bfbc1f3f`,
SATA-01B, BBL predisposta e vuota sui due membri alla verifica,
MD128, N256, HZ100, RX128/TX512 e moderazione 250/0 µs.
Il monitor LCD lavora a eventi e il supervisore è in C. I confronti
storici su DIAG v2 usano p1 `809b8018`, con monitor e supervisore
precedenti salvo le sostituzioni dichiarate.

| Immagine ancora da qualificare | p1 della prova | RootFS1 | p1 del ritorno documentato |
|---|---|---|---|
| TX-RA-512 `bc4eb77a` | `809b8018` | `217a0435` | `809b8018` |
| RX2-BBL `06382653` | `736fc776` | `3723d9ec` | `16245267` |

I due percorsi storici riportano H3 `ec53dde3`. **Nessuno dei due ritorni
attesta la p1 oggi in esercizio.** Prima di un confronto servono la verifica
di A e B sulla coppia effettiva, l'inventario dei moduli e la prova di rientro.
Per RX2 cambiano anche ext4 al boot e RootFS1. Servono soccorso indipendente
e verifica delle interruzioni su entrambe le regioni NOR. L'attivazione
della BBL sui dischi sopravvive al cambio della p1.

## Quali misure abbiamo dopo il passaggio a C?

[GE0 e GE1, flussi e riscrittura NFS](evidence/h3-timing/v1/receive.json)
· [Metodo OPT-03](https://github.com/LoreXaI/Revival-OS/blob/ff6535189231f2512b7b38a7a6cff19425bc1d5a/wiki/docs/testing/evidence/opt-03/load-v1/method.txt)

GE0, 256 MiB, intervalli fra consegne da 64 KiB. La banda a regime esclude
il primo blocco. Il tempo di processo riguarda il solo ricevitore. La cornice globale include gli osservatori ed è più ampia
della consegna. Evitare di sommare le due colonne CPU.

| Supervisione in RAM | Prova | MiB/s a regime | CPU processo ms/MiB | CPU cornice ms/MiB | Pause oltre 2 ms | Giri interi del supervisore |
|---|---|---:|---:|---:|---:|---:|
| C | COPY | 111,43 | 8,48 | 9,45 | 13 | 0 |
| C | COPY con sonde | 110,43 | 8,61 | 9,38 | 15 | 1 |
| C | FULL | 77,11 | 12,65 | 13,32 | 18 | 0 |
| C e LCD-EVENT | COPY | 110,39 | 8,47 | 9,41 | 14 | 1 |
| C e LCD-EVENT | COPY con sonde | 103,36 | 8,72 | 10,08 | 28 | 1 |
| C e LCD-EVENT | FULL | 75,08 | 12,69 | 13,63 | 20 | 0 |

Soltanto FULL confronta il contenuto durante la ricezione. Il ciclo sano con
il timer occupa 10,86 e 11,43 ms residui nelle due COPY osservate. La fase
del timer cambia fra le dosi. Manca una seconda COPY senza sonde per ciascuna
configurazione. Non si può attribuire lo scarto di banda al solo monitor o
alle sole sonde. Gli otto trasferimenti iniziali ASYM con COPY a 103,65 e
90,03 MiB/s comprendono anche TRUNC e SPLICE. Queste due modalità mancano
nella successione con supervisore C.

### Che cosa significa riposo?

[Tempi dei processi, RA-02 e guest](evidence/h3-timing/v1/background.json)
· [CPU globale](evidence/h3-timing/v1/idle.json)

Su DIAG v2 due finestre S7 da 20 s per variante mostrano 70 creazioni
per giro della shell e una con C. Il residuo del giro fino al timer passa
da 423,43 e 427,21 ms a 10,59 e 10,72 ms. Comprende gli IRQ non separabili.
Il monitor a eventi elimina le 125 distanze fra 308 e 312 ms rilevate nei
due controlli. Le famiglie sono misurate separatamente. La riduzione del
97,5% riguarda il giro sano del supervisore.

La P4 derivata a dashboard chiusa registra 2.727 tick occupati su 30.000
(9,09%, 4.444 creazioni). La composizione 96 con Panoramica aperta ne
registra 1.533 su 15.093 (10,16%, 2.376 creazioni). Cambiano immagine,
servizi, durata e osservazione. La differenza non misura il prezzo della
dashboard. Per H3 ordinaria [SIM-09](sim09.md) integra la vista chiusa, cinque bordi
a circa 30 s, standby naturale, zero I/O e identità del supervisore verificata.
Il replay sottrae idle e iowait dal totale degli otto contatori di
`/proc/stat`. I valori mancanti restano nulli. Non aggiungere un fondo
stimato ai tempi già osservati sotto carico.

## Quali tempi Ethernet erano prima ignoti?

Otto registrazioni ABI 2 senza perdite contengono 297.118 eventi. Il
simulatore chiude ogni ciclo di softirq all'ultimo controllo, conservando
i restart nello stesso ciclo. Il tempo è monotono in ns, comprensivo dei
costi delle sonde e degli interventi annidati. I cicli software non
forniscono conteggi PMU del processore. Le maschere 704 osservano le azioni
NET_RX, ma lasciano sconosciuti poll e controlli della coda.

| COPY osservata | Eventi | Cicli softirq | Restart | Azioni NET_RX | p99 azione µs | Durata delle pause >2 ms | Di cui dentro NET_RX |
|---|---:|---:|---:|---:|---:|---:|---:|
| C | 39.859 | 12.692 | 53 | 12.547 | 191,225 | 77,989 ms | 25,728 ms |
| C e LCD-EVENT | 40.549 | 12.773 | 81 | 12.554 | 191,955 | 205,945 ms | 35,141 ms |

L'intersezione usa l'intervallo tra prima e ultima consegna sul clock del
NAS. La sovrapposizione include tutta la pausa, compresi i primi 2 ms.
Il tempo fuori da NET_RX comprende anche le attese. Nel secondo caso solo
il 17,1% del tempo delle pause cade in NET_RX. Per la sensibilità a un
processo pronto in un istante uniforme, il modello integra il tempo residuo
fino all'uscita dall'intervallo NET_RX corrente. Per intervalli interi di
durata d il contributo è d²/(2T) su una finestra T. Ai bordi limita gli
arrivi alla finestra conservando la fine osservata. Risultano 30,05 e
28,76 µs medi. Il modello non predice la latenza completa dello scheduler.

**Unica sonda 963, GE0 COPY da 16 MiB.** Il lotto è escluso dal confronto
prestazionale per stderr. La traccia integra consente la scomposizione
seguente sull'intera registrazione. Le classi si basano sul lavoro compiuto
dal poll, indipendentemente dalla causa che lo ha attivato.

| Descrittori RX e recuperi TX | Poll | Mediana µs | p99 µs |
|---|---:|---:|---:|
| Solo RX | 560 | 111,075 | 177,585 |
| Solo recupero TX | 324 | 5,385 | 9,465 |
| Entrambi | 83 | 135,545 | 441,150 |
| Nessuno dei due | 4 | 0,760 | 1,155 |

Le 925 azioni NET_RX durano 73,922 ms. Includono 971 poll per 71,853 ms,
che includono a loro volta 408 `txq_kick()` per 230,925 µs complessivi
(mediana 555 ns). Rimangono 2,069 ms fuori dai poll. Le 971 entrate IRQ
hanno un conteggio uguale ai poll per questa traccia. Manca la durata
autonoma di ogni IRQ. I 915 IRQ della cornice dei contatori appartengono
a bordi diversi. I 324 poll con solo recupero TX non sono un conteggio di
IRQ eliminabili.

Per TX guard misurare con e senza sonde il costo totale, i riavvii effettivi,
la coda residua e il progresso TCP. TX64 resta una controprova separata.
GE0 TX libero ha raggiunto 112,147 MiB/s con 14.140 ritorni senza dati.
Mancano la classificazione degli ACK puri e il costo RX isolato durante TX.
I dodici FULL GE1 a ordini incrociati registrano 279 ritrasmissioni,
279 DSACK, 311 LossProbes globali del mittente e zero RTO. La sequenza
dei singoli eventi resta ignota. La coppia GE1 precedente conserva il
veto successivo alla seconda dose.

## Quali misure RAID1 cambiano la previsione?

[Contatori, tick e tempi per dose](evidence/h3-timing/v1/storage.json)
· [Metodo e risultati del banco](https://github.com/LoreXaI/Revival-OS/blob/ff6535189231f2512b7b38a7a6cff19425bc1d5a/wiki/docs/testing/raid1-read-phy.md)

1. **RA-02 fisico.** Sei letture da 128 MiB. A settori invariati RA256
   dimezza le richieste da 1.024 a 512. Una prova RA128 conta 1.032 IRQ
   per 1.024 richieste. Il riduttore conserva separati i contatori.
2. **RAID1-READ-01 ARM926.** A MD128, MD512 e MD1024 con membri a 128 KiB
   si osservano 2.179/2.189, 609/643 e 339/385 letture. La geometria SCSI e
   il tempo CPU del guest rimangono in una serie distinta.
3. **RAID1-READ fisico su DIAG v2.** Sedici letture locali, comprese le
   interruzioni a 16 MiB, e dodici NFS. Riferimento MD128, sonde spente,
   servizi N256 precedenti all'integrazione di LCD-EVENT e supervisore C.

Differenze MD512 meno MD128 nei due ordini, su 264 MiB del flusso principale.
Il profilo tandem aggiunge un altro MiB e un elenco. Per la banda e le
quote CPU il denominatore rimane il flusso principale.

| Carico | MiB/s | IRQ 7042 | NET_RX | NET_TX | Tick softirq |
|---|---:|---:|---:|---:|---:|
| Locale | +24,26 / +24,12 | −1.582 / −1.584 | −16 / −4 | 0 / 0 | −1 / 0 |
| NFS singolo | −9,69 / −5,64 | −1.582 / −1.583 | +1.287 / +1.599 | +811 / +479 | −36 / −16 |
| NFS tandem | −7,31 / +5,81 | −1.589 / −1.588 | +1.546 / +372 | +531 / +825 | −28 / −40 |

**Più attivazioni di rete e meno tick softirq possono coesistere.** I tick
riguardano tutte le softirq. Il confronto non assegna il costo alle singole
cause Ethernet. Il NAS comprende controlli, montaggio, hash e attesa NFSD.
La CPU del lettore locale è parte della CPU globale. Nel profilo NFS il
lettore è su un altro host. Le finestre non misurano il riposo. Nel singolo
il p99 aumenta di 201,45 e 10,87 ms oltre il margine A/A di 6,96 ms.
Solo il primo calo di banda supera la dispersione A/A. Nel tandem entrambe
le variazioni di banda rimangono entro la dispersione di 7,58 MiB/s.

Il singolo conta 2.113 READ, una nuova allocazione e 2.112 hit di file
cache per dose. La media è 128 KiB per READ e il massimo configurato è
256 KiB. La sequenzialità interna, le concessioni e la sovrapposizione
temporale dei membri non si ricavano dai totali. Le letture locali lunghe
passano tutte dal primo membro, le NFS mostrano anche ripartizioni diverse.

### Si può ricavare il riposo dalle pause dopo RAID1-READ?

Ogni dose conserva in `post` la differenza fra fine e conferma di stabilità
sul NAS. Per NFS si usano il secondo e il terzo bordo. Su tutti i 28
intervalli da 107 a 119 tick gli IRQ 7042 restano fermi. La CPU occupata
varia da 6 a 65 tick. Le attivazioni NET_RX sommano a 283. I controlli
proseguono e manca una condizione di standby equivalente a P4.
Il replay esclude questi intervalli sia dal tempo di consegna sia dal
riferimento di riposo.

### Quale profilo rimane da confrontare?

**Conservare MD128 globale.** Allo stop locale da 16 MiB si leggono 192,
960 e 1.984 KiB extra rispettivamente a MD128, 512 e 1024. Per GROW512
servono le concessioni per inode, il punto di prima crescita e gli stop,
oltre al confronto con la stessa geometria di servizio. GROW1024,
tetto 128/256 e sospensione restano variabili distinte. Per SCHED-01
conservare il secondo lettore, i tempi di coda e la pressione reale. Un
contatore di richieste più basso da solo non seleziona il profilo.

## Cosa resta da attribuire a RX2?

[Controlli ASYM, geometrie di copia, tmpfs, CB128 e pressione](evidence/h3-timing/v1/rx_controls.json)
· [Kit e limiti di RX2](https://github.com/LoreXaI/Revival-OS/blob/f277578916f8d14a10e753af4225c963b1e5c620/wiki/docs/testing/diag-v3-rx.md)

NFS02 su RAM misura 65,51 MiB/s per il file nuovo e 74,33 per la riscrittura
da 16 MiB più 37 byte. Il controllo singolo dà 128 byte di prefisso XDR.
Le 36 misure di copia con indirizzi riutilizzati indicano 0,803/0,811
ms CPU per MiB per la seconda copia con quel prefisso, circa 3,1 µs
lordi per pagina. Restano da sottrarre offerta, adozione e reintegro.
La riscrittura HR da 64 MiB più 37 byte vale 66,39 MiB/s e ha 257 WRITE.
L'attesa in fsync include dati in transito. Mantenere separati RX-ALIGN,
tmpfs su file nuovo, riscrittura e misto. Misurare anche allocstall e
recupero diretto. Nel guest a 169 MiB impegnati gli allocstall del modo 23
superano il riferimento in entrambi gli ordini (319 contro 186 e 258 contro
146). Non si trasferisce questa frequenza al Feroceon.

Per CB128 l'host conta 9.316 idonei e 8.989 copie su 29.907 descrittori
per profilo attivo. I 6.659 mapping delle transizioni hanno altrettanti
rilasci. Prima FULL contro riferimento disarmato, poi PREFIX contro FULL
a parità di pacchetti brevi. Il costo DMA, il comportamento della cache
e l'avanzamento sul MAC richiedono il silicio. Ext4 resta subordinata alla
qualifica di integrità dedicata su area isolata.

## Come riprodurre la riduzione?

Il [manifesto](evidence/h3-timing/v1/manifest.json) fissa sorgenti, SHA-256
e identificativo del dataset. [Impronte](evidence/h3-timing/v1/SHA256SUMS.txt)
· [Codice](https://github.com/LoreXaI/Revival-OS/tree/c577b30a70321862de0cf342e6c4944e9763dba5/tools/kirkwood-sim/diagv3)
· [Contratto del dataset](https://github.com/LoreXaI/Revival-OS/blob/c577b30a70321862de0cf342e6c4944e9763dba5/tools/kirkwood-sim/dataset/README.md)

Dalla radice pulita del ramo sperimentale, con gli oggetti Git del manifesto
disponibili localmente, senza accesso al NAS e senza avviare i guest

```sh
out=$(mktemp -d)
cd tools/kirkwood-sim
python3 -B runner.py h3 "$out"
python3 -B runner.py validate "$out/dataset"
diff -qr ../../wiki/docs/testing/evidence/h3-timing/v1 "$out/v1"
python3 -B -m unittest discover
python3 -B runner.py validate examples/sample
```

La serie comprende 136 righe fisiche, di cui cinque escluse. Le sei
direzioni TX e bidirezionali descrivono quattro turni. Le righe non
sono repliche indipendenti. Il materiale già esaminato resta nello
split di sviluppo con `fit_allowed=false`. Le proiezioni di attesa,
il guest e le prove host restano fuori dalle misure fisiche. Il replay
ricostruisce le riduzioni dagli estratti pubblici. Per verificare la
custodia e gli originali servono gli archivi privati di A e B.
