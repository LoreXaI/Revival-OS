# Quale lavoro limita la ricezione del Kirkwood?

La candidata 1.91 del TS-419P+ usa H3, RX128 e [NFSv3 a 256 KiB](opt-02-phy.md).
La revisione parte da `a6c926c`, immagine `809b8018`, Linux 6.12.119,
SATA-01B, RAID1 LDMIA-U, Samba CTR e MC-14. La stabile 1.90 resta invariata.
Il [dossier del simulatore](https://github.com/LoreXaI/Revival-OS/blob/287551204b0400c9466209b3c3c659bc388af78f/wiki/docs/testing/asym01-selezione.md)
fissa le ipotesi prima del banco. [Indice dei collaudi](index.md).

La [qualificazione temporale HR-SOFTIRQ-01](hr-softirq-01.md#quale-ring-supera-i-due-ordini-su-ge1)
conferma RX128 su dodici ricezioni integre. RX160 perde il vantaggio
nell'ordine inverso. RX256 penalizza le raffiche in entrambi gli ordini.

## Quali altre finaliste possono entrare nella stessa immagine?

**RX-SYNC e RX-PAGE avranno un turno dedicato dopo il consolidamento della 1.91.**
Il confronto dei ring ha mantenuto H3 e la gestione originale delle pagine.
La sospensione di RX-SYNC riguarda la proprietà della memoria. Per RX-PAGE
restano due qualifiche distinte, con prove di integrità specifiche per ext4.
Le tre proposte conservano i risultati e le condizioni di ripresa riportati qui sotto.

Riesame al 30 dicembre sulla p1 N256, con il [kit consegnato da C](https://github.com/LoreXaI/Revival-OS/tree/287551204b0400c9466209b3c3c659bc388af78f/tools/kirkwood-sim/asym01) e il kernel di [DIAG v2](hr-softirq-01.md). Il [riscontro di compatibilità](evidence/asym-01-phy/v6/availability.json) confronta le funzioni richieste dagli oggetti ARM con i simboli pubblicati da ciascun kernel. Il replay ha ricostruito il bilancio Ethernet e i contrasti sul guest, superando anche le dieci controprove negative. Le percentuali NFS qui sotto sono variazioni della durata nel guest, rispetto al vettore unico se non diversamente indicato.

| Proposta | Evidenza | Decisione e prova che manca |
| --- | --- | --- |
| RX-SYNC | 524.288 combinazioni del controllo geometrico. Patch applicata e rimossa esattamente sul sorgente H3. | **Sospensione tecnica.** Il limite delle scritture DMA e la proprietà CPU dell'intero buffer dopo SKIP restano da provare prima di esporlo allo stack. Confrontare anche gli ACK e il costo aggiunto sui pacchetti pieni. Il driver è integrato nel kernel. |
| RX-ALIGN, modo 20 | Prima scrittura rispetto al modo 0, −6,575% e +0,825%. Il prefisso da 128 B ha riscontro sul NAS. | **Riferimento senza vantaggio autonomo ripetuto.** Conservare il vettore unico per discriminare la cessione, evitando di conteggiarlo due volte. |
| RX-PAGE tmpfs, modo 23 | Adozione di 4.096 pagine nuove, ultimi 37 B copiati. Prima scrittura −5,968% e −5,402%. Riscrittura +1,869% e +5,707%. Nel misto, 4.032 adozioni. | **Qualifica fisica rinviata.** Verificare su kernel predisposto reintegro RPC sotto pressione, isolamento del parametro globale, scrittori concorrenti, troncamento e ripresa dopo ENOSPC. Replicare il profilo N256 con primo popolamento e riscrittura separati. |
| Stop al primo riscontro, modo 24 | Perde tutte e 4.032 le opportunità del caso misto. | **Esclusione come politica generale** per l'effetto sul lavoro utile, anche se abbatte le offerte inutili sul file pieno. |
| RX-PAGE ext4, modo 25 | 4.031 e 3.966 pagine adottate su 4.096 in estensione. Durata −6,503% e −6,243%. Scrittura su pagine presenti +0,223% e −2,830%. Journal, delayed allocation e writeback originari. | **Qualifica d'integrità indipendente.** Ripetere errori reali, concorrenza, file sparsi, truncate, interruzione e recupero del journal prima di qualunque uso su dischi reali. La prova ENOSPC forzata ha recuperato il donatore prima del retry nativo. Il controllo dopo uno smontaggio pulito non copre il recupero dopo interruzione. |

In DIAG v2 NFSD, SUNRPC ed ext4 sono moduli. Shmem e il percorso di scrittura nelle pagine del kernel sono integrati. I due oggetti NFSD sperimentali importano `shmem_rx_register` e `shmem_rx_withdraw`. L'oggetto ext4 richiede anche `rxext_get_folio`. Queste funzioni sono esportate dai rispettivi kernel sperimentali e assenti nella tabella di DIAG v2. La sostituzione in RAM dei soli moduli lascerebbe riferimenti irrisolti. La raccolta fisica attuale si può usare per quantificare la copia e verificare la fixture originale. Non dimostra il rendimento delle pagine cedute sul Kirkwood.

Per SDMA128 restano da verificare compatibilità del burst e coerenza sul 6282. CB128 richiede una misura del costo di copia e del ritorno di proprietà al dispositivo. L'anticipo fisso del refill resta fuori dalla selezione per l'aumento della permanenza in RX. Conservare separatamente il regolatore di porta, MAP2 ed EJP in attesa di identificazione hardware. I dati su ACK, TxEnd e recuperi sono trasferiti a TX-RECLAIM-01. Questa valutazione lascia invariati i crediti H3.

Le [impronte](evidence/asym-01-phy/v6/SHA256SUMS.txt) collegano le verifiche di compatibilità al [metodo di riproduzione](evidence/asym-01-phy/v6/method.txt).

## Da dove vengono i 30 errori su GE1?

**Il primo RX128 ha scartato 30 descrittori con `ERROR_SUMMARY`.**
Nello stesso avvio la lettura cumulativa del MAC mostra 30 trame errate,
26 eventi CRC e 4 errori MAC. Zero overrun. L'insieme dei riscontri indica
errori in ricezione prima della consegna a TCP. Manca una fotografia MIB
iniziale per attribuire i sottotipi alla finestra. La causa fisica e
l'eventuale ruolo della prima apertura rimangono indeterminati.

### Quali contatori coprono le prove?

B ha eseguito una sola lettura [ethtool -S eth1](evidence/asym-01-phy/v5/ethtool-S-eth1.txt)
a 10.749,24–10.749,32 s di avvio, dopo entrambe le serie e il recupero dei
registri. La portante era già presente. Nessuna riattivazione, riavvio,
lettura MMIO diretta o nuova dose. L'impronta di avvio delle otto ricevute
coincide con quella della lettura. Stesso dispositivo `mv643xx_eth_port.1`,
ifindex 3 e contatori crescenti o stabili. Queste verifiche sostengono
la continuità del dispositivo senza osservare un indirizzo kernel.

| GE1 cumulativa | Trame o descrittori | Ottetti |
|---|---:|---:|
| MAC validi | 1.489.872 | 2.252.744.542 |
| MAC errati | 30 | 45.552 |
| Totale MAC RX | 1.489.902 | 2.252.790.094 |
| Driver RX | 1.489.846 | 2.252.785.714 |
| Differenza MAC meno driver | 56 | 4.380 |
| Driver nelle sei esposizioni iniziali | 1.116.646 | 1.688.914.204 |
| Driver nelle due esposizioni successive | 372.484 | 562.962.126 |
| Driver fuori dalle otto finestre | 716 | 909.384 |

Le sei finestre iniziali comprendono anche il trasferimento il cui controllo
finale ha fermato la serie. Il totale delle otto comprende 2 GiB utili.
Le differenze fra letture di porta e carico utile comprendono intestazioni,
FCS, ripetizioni e traffico di controllo. L'istogramma per dimensione
totalizza 1.517.810 trame, pari alle 1.489.902 RX più le 27.908 TX valide.
I volumi e la successione dei [contatori di inizio e fine](evidence/asym-01-phy/v5/frames.json)
sono coerenti con la copertura di entrambe le serie.

- `bad_crc_event` 26 e `mac_receive_error` 4 sommano a 30. I 45.552 ottetti
  errati danno 1.518,4 B in media, 12 B oltre l'ipotesi di 30 trame da
  1.518 B identiche. Mancano lunghezze e cause per singola trama.
- `rx_discard` 56 coincide con il residuo in trame. È un contatore
  hardware separato. Anche `multicast_frames_received` vale 56. Il solo
  conteggio non identifica le stesse trame. Le letture sono sequenziali.
- `rx_overrun`, `fragments_received`, `oversize_received`, `undersize_received`,
  `jabber_received`, `fc_sent`, `good_fc_received` e `bad_fc_received` sono a zero.
  Nessuna indicazione di overrun o PAUSE nei contatori disponibili.

In H3 `mv643xx_eth.c` (SHA-256 in frames.json), righe 543–593, il driver
conta il descrittore prima della validazione, include FCS ed esclude il
prefisso DMA da due byte. Nel ramo di scarto incrementa `rx_dropped` e,
solo con il bit di errore, `rx_errors`. I due incrementi di 30 riguardano
quindi gli stessi scarti. `rx_missed_errors` resta zero e il percorso di
statistica del driver non lo alimenta dai contatori hardware.

Alle righe 1294–1351, 1723–1747, 2552–2599 e 3282–3287, la pulizia
iniziale avviene al probe. `port_reset()` disabilita le code e azzera
`SERIAL_PORT_ENABLE` e i flag di forzatura del link. La chiusura esegue
`mib_counters_update()`, così come il timer a 30 s e la richiesta ethtool.
Queste operazioni accumulano le letture in memoria. I cambi ordinari del
ring non azzerano esplicitamente gli accumulatori. Le vecchie misure
ETH-06 appartengono ad altre finestre.

### Il primo e il secondo RX128

La prima dose libera, fra 9.396,84 e 9.401,00 s di avvio, precede ogni
riallocazione della serie. Il collegamento risultava già a 1 Gbit/s
full duplex. Gli errori e gli scarti del driver passano da 0 a 30 e vi
restano anche durante il secondo RX128, dopo 128 → 160 → 128, fra
9.436,07 e 9.439,87 s. L'istante della negoziazione non è disponibile.

Sul primo socket il mittente conta 185.975 segmenti dati e il ricevitore
185.945. Il divario di 30 coincide con 32 ritrasmissioni meno 2 duplicati
segnalati via DSACK. I 46.336 B ritrasmessi equivalgono a 32 MSS da 1.448 B.
Il NAS registra 1.158 segmenti fuori ordine sul socket e 100 accodamenti
OFO globali. I due contatori usano unità diverse. Negli altri sette
passaggi il divario fra segmenti dati è zero. Mancano sequenze e tempi
delle singole ritrasmissioni. La concordanza sostiene l'ipotesi di due
popolazioni senza assegnare ogni replica a una causa.

### Quale riserva RX scegliere?

**Conservare RX128.** Nella serie iniziale RX256 mostra il p99 più breve nella singola prova
libera, ma manca il ritorno previsto e già il secondo RX128 cambia rispetto
al primo. Nessun vantaggio ripetuto dimostrato a parità di domanda.
H3, TX512, crediti NAPI, offload e moderazione invariati. GE0 gestisce
il banco. Il portatile i3 è collegato direttamente a GE1.

| Indice | RX | Profilo | MiB/s | p99 ms | Max ms | Pause >2 ms | Ritrasmissioni / DSACK | Errori RX |
|---:|---:|---|---:|---:|---:|---:|---:|---:|
| 0 | 128 | Libero | 69,86 | 2,40 | 11,05 | 42 | 32 / 2 | 30 |
| 1 | 128 | Raffiche | 49,32 | 1,93 | 17,05 | 33 | 1 / 1 | 0 |
| 2 | 128 riaperto | Libero | 71,94 | 1,98 | 18,84 | 38 | 3 / 3 | 0 |
| 3 | 128 riaperto | Raffiche | 47,46 | 8,24 | 26,66 | 66 | 35 / 35 | 0 |
| 4 | 256 | Libero | 74,37 | 1,46 | 9,96 | 16 | 3 / 3 | 0 |
| 5 | 256 | Raffiche, diagnostico | 46,23 | 6,97 | 28,43 | 54 | 38 / 38 | 0 |
| 6 | 160 | Libero | 71,71 | 1,67 | 14,54 | 33 | 15 / 15 | 0 |
| 7 | 160 | Raffiche, diagnostico | 49,27 | 1,96 | 18,64 | 35 | 0 / 0 | 0 |

Ogni trasferimento FULL verifica 256 MiB. La velocità esclude il primo
blocco da 64 KiB. I percentili usano 4.095 intervalli in libera e 3.584
interni ai gruppi da otto nelle raffiche. I 511 confini imposti hanno una
riduzione separata. Il ritmo di 10 ms rimane visibile anche senza errori.
`time_squeeze` e gli scarti softnet restano a zero. La fase assoluta del
tick e l'ordine causale fra pause e ritrasmissioni restano aperti.

Due sessioni distinte sono terminate con il veto di protezione
`closing-token` dopo i trasferimenti 5 e 7. Sei conferme DRAINED,
otto verifiche integrali. Il primo tentativo di prosecuzione ha usato
il programma precedente sul portatile. La ricevuta iniziale riportava il
prefisso previsto senza conferma completa dell'operatore. Il protocollo
ha respinto la sessione prima dei dati. La prosecuzione ha richiesto il
prefisso realmente visualizzato. Ripristino a RX128, ritiro dell'indirizzo
temporaneo e verifica indipendente confermati. Gli indici 8–13 restano
non eseguiti. Nessuna promozione o replica automatica.

Se servirà distinguere le cause per descrittore, conservare S2.10 per
HR-SOFTIRQ-01, DIAG v2. Il prototipo storico `01728f3` registra `cmd_sts`,
`byte_cnt` e posizione dopo unmap. Valutare il filtro GE1 con
`ERROR_SUMMARY` prima della registrazione e verificare perdite e costo
OFF/ON/OFF. La decodifica Marvell storica dei bit di causa richiede
conferma sul 6282. Nessuna sonda installata.

### Come riprodurre il bilancio GE1

Salvare nella stessa directory la [prima serie](evidence/asym-01-phy/v5/first.json),
la [seconda serie](evidence/asym-01-phy/v5/tail.json), i contatori e i bordi
collegati sopra, il [calcolo MAC](evidence/asym-01-phy/v5/mac.py.txt),
il [calcolo delle pause](evidence/asym-01-phy/v5/replay.py.txt) e le
[impronte](evidence/asym-01-phy/v5/SHA256SUMS.txt). Usare Python 3 dalla directory.

```sh
sha256sum -c SHA256SUMS.txt
python3 -B mac.py.txt .
python3 -B replay.py.txt first.json tail.json
```

Estrattore `tools/asym-01-phy/ge1.py` a `6cfebb4`. Ogni riga conserva le
impronte del risultato NAS, dei due bordi e del risultato i3, in ordine.
I tempi relativi sono in ns, gli estremi di uptime in centesimi di secondo.
La verifica delle identità, dei log completi e del rientro richiede il
deposito privato di B. Il replay pubblico opera solo sui file locali.

## Cosa misura il ricevitore?

RX84 ricostruito coincide con l'eseguibile della consegna. Per distinguere il
lavoro del verificatore dalla consegna al processo si alternano quattro percorsi.
Solo `full` controlla ogni byte. `copy` conserva la copia utente,
`MSG_TRUNC` verifica che il buffer resti intatto e `splice` drena una pipe.
Le differenze fra coppie includono cambi di ritmo e di lavoro del kernel.
Sommare questi contributi sovrastimerebbe il beneficio conseguibile sul servizio.

Il derivato conserva TCP_INFO prima e dopo il ciclo. Il guest ARM926 ha restituito
248 byte in entrambe le letture per i quattro percorsi. In emulazione del solo
processo la chiamata è risultata indisponibile. Il mittente conserva anche lo
stato dopo la conferma del ricevitore. Separare i byte ritrasmessi, i DSACK,
gli arrivi fuori ordine e i timeout cumulativi del singolo socket. Le fotografie
della finestra e del timer non descrivono gli eventi intermedi. I contatori
di Loss Probe e finestre zero riguardano il sistema. Zero eventi in entrambi i
profili vale come controllo. Per attribuire un episodio alle famiglie di ETH-06
servono la sequenza e il contesto temporale dei segmenti.

## Il ring o la sincronizzazione DMA?

Due porte con 256 descrittori ciascuna costano circa 509 KiB nominali in più
di RX128. La taglia letta con ethtool non dimostra che tutti gli slot siano
stati riforniti. Su GE1 isolata il controllo 128 → 160 → 128 separa la riapertura
dal cambio di taglia. Il piano prevede 128 → 256 → 160 → 160 → 256 → 128 con tratto
centrale senza riallocazione. La gestione resta su GE0. Cambi solo a porta
amministrativamente disattivata, ripristino di taglia, indirizzo e stato
iniziali. Crediti, moderazione, offload e TX512 restano fissi.

**RX-SYNC resta sospesa.** Il prefisso sincronizzato potrebbe bastare per il
pacchetto. Occorre provare la copertura delle scritture DMA del 6282 e il
ritorno alla CPU del resto del buffer prima del riuso. In Linux 6.12.119
`tcp_try_coalesce` può arrivare a `skb_try_coalesce` e scrivere nello spazio
di coda. Il prototipo usa SKIP durante lo smontaggio della mappatura.
Il [calcolo degli intervalli L2](evidence/asym-01-phy/v1/cache.json)
distingue il costo potenziale dal tempo reale. Con il 2,178% dei segmenti
dati storici interessati e un risparmio ipotetico di 250 ns ciascuno, 5,57 ns
aggiunti agli altri annullerebbero il saldo. Gli ACK in ritorno durante TX
richiedono una verifica distinta. SDMA128 e CB128 restano prototipi.

## Cosa garantisce la cessione di pagine?

Il [controllo del servizio N256](evidence/asym-01-phy/v1/nfs.json)
in ARM926 copre una singola WRITE da 256 KiB e quattro scritture di 16 MiB
più 37 byte. File nuovo, troncamento sullo stesso inode, estensione e
riscrittura hanno prodotto 65 WRITE e un COMMIT ciascuno. Verifiche ai due
estremi, errore di stop e perdita del controllo tra casi esercitano il rientro.
Il guest usa loopback e sostituti per l'identità fisica e le protezioni del banco.

- [tmpfs in modalità 23](evidence/asym-01-phy/v1/tmpfs.json) conserva un
  prefisso di 131072 byte durante ENOSPC. Il ripristino usa troncamento e
  fsync dal client sullo stesso inode. Il numero di byte richiesti a NFSD
  da solo non certifica il contenuto. La [composizione H3 isolata](evidence/asym-01-phy/v1/h3-tmpfs.json)
  esclude la modifica ext4. Fra i 48 moduli della p1 cambiano solo NFSD e
  SUNRPC. Il kernel cambia e la compilazione da sola non qualifica l'avvio.
  Prima del banco servono il controllo della pressione di memoria durante
  il reintegro RPC e il confinamento della modalità, che ha portata globale.
- [ext4 in modalità 25](evidence/asym-01-phy/v1/ext4.json) adotta 4031 e 3966
  pagine su 4096 nei due ordini in emulazione, zero sulla riscrittura.
  Il caso ENOSPC iniettato esercita il recupero del donatore prima degli
  azzeramenti e un nuovo tentativo nativo. Il contenuto passa la verifica
  dopo smontaggio pulito, e2fsck e rimontaggio in sola lettura.
  Il [controllo per offset](evidence/asym-01-phy/v1/host.json) distingue
  anche scambi di pagine che un contenuto periodico potrebbe nascondere.

Restano da provare separatamente scrittori concorrenti, troncamenti in corsa,
buchi, errori dei dispositivi, interruzione durante writeback e riproduzione
del journal con verifica indipendente dopo recupero. Nessun uso sui dischi
reali. L'eventuale promozione Ethernet è indipendente da questa qualifica.

## Come verificare le prove offline

Scaricare gli estratti sopra insieme al [manifesto](evidence/asym-01-phy/v1/manifest.json),
alle [impronte](evidence/asym-01-phy/v1/SHA256SUMS.txt), al
[riduttore](evidence/asym-01-phy/v1/replay.py.txt) e al
[risultato](evidence/asym-01-phy/v1/results.json) nella stessa directory.
Eseguire `sha256sum -c SHA256SUMS.txt` e
`python3 -B replay.py.txt | cmp - results.json`. Le console integrali,
gli eseguibili e le identità restano nel deposito privato.

## Dove cade una ritrasmissione?

| Caso storico | Indizio temporale necessario |
|---|---|
| A, fine dati | Ultimi byte disponibili, coda vuota e credito residuo. Con MSS 1448 il resto di 64 KiB è 376 byte. |
| B, fine credito | Coda ancora alimentata e ultima sequenza sul margine della finestra, mobile al variare del credito. |
| C, buco interno | Salti di sequenza delimitati da dati ricevuti, SACK e riscontro dei riempimenti, come nella READ 47 del turno 94. |
| D, chiusura | Dati già riconosciuti, evento in chiusura senza byte ripetuti. In MEM-04B il guest passa da 36 casi su 40 a zero su 40 drenando prima della chiusura. |
| B2, GET del turno 92 | 526 repliche e 761648 byte su 49 MiB, un RTO e zero DSACK. I due bordi non associano gli eventi a una singola READ. |
| Indeterminato | Mancano sequenze o cronologia. Conservare il conteggio con la sua copertura. |

I [replay TCP](https://github.com/LoreXaI/Revival-OS/blob/c48b8be3833044170469a6a97f72a5aece0d8b64/wiki/docs/testing/tcp-replay.md)
e [SIM-07C](https://github.com/LoreXaI/Revival-OS/blob/c48b8be3833044170469a6a97f72a5aece0d8b64/wiki/docs/testing/sim07c.md)
mostrano perché il resto da 376 byte da solo non identifica una causa.
Nello [storico ETH-06](https://github.com/LoreXaI/Revival-OS/blob/c48b8be3833044170469a6a97f72a5aece0d8b64/wiki/docs/testing/eth06.md)
il turno 84a registra 112 e 212 repliche/GiB in RX singola su GE0 e GE1,
1252 e 1212 in simultanea, pari a 1232 sull'aggregato. L'i3 diretto conserva
la firma corta. Via R8000 il confronto PHY-01 con i3 a 4 MiB/s riguarda TX
con zero eventi. Serve lo stesso verso, peer, porta e domanda per isolare
l'effetto del router. La maggiore pressione con due porte da sola non
dimostra retroazione CPU–TCP.

## Perché due ricezioni su GE0 differiscono di 374 ms?

**Quasi tutto lo scarto si concentra in pochi intervalli lunghi.**
Il NAS ha ricevuto due dosi da 256 MiB in modalità `copy`, senza confrontare
il contenuto. A parità di H3 e RX128 il primo blocco richiede 1,625 e 1,744 ms.
La velocità a regime resta diversa, 103,69 e 90,06 MiB/s. Ciascun passaggio
comprende 4096 blocchi da 64 KiB. I due controlli `full` verificano l'intero
contenuto nelle proprie dosi. Il primo tentativo si ferma prima dei carichi
per ammissione non attestata. Nel successivo il controllo storage si ferma
prima della seconda `copy`. Il recupero dei soli due passaggi mancanti avviene
dopo il rientro e un'altra finestra di laboratorio. Il confronto non isola
l'effetto dell'ordine. Al rientro di entrambi i lotti sono assenti i processi
di prova e il RAID è sano.

| Percorso a domanda libera | Primo passaggio MiB/s | Secondo MiB/s | Ritrasmissioni per GiB trattato |
|---|---:|---:|---:|
| full | 72,20 | 74,70 | 24 e 60 |
| copy | 103,65 | 90,03 | 12 e 56 |
| MSG_TRUNC | 110,55 | 111,26 | 0 e 0 |
| splice | 111,56 | 111,63 | 0 e 0 |

Il costo CPU del processo in più con verifica è 4,44 e 4,14 ms/MiB.
Nelle due `copy` il processo passa da 8,76 a 8,39 ms/MiB. Le finestre globali
includono i controlli ai bordi e durano 2550 e 2930 ms. Il core è occupato
per 255/255 e 291/292 tick, 9,96 e 11,37 ms/MiB. La quota softirq cresce
da 4,38 a 5,39 ms/MiB, 260 ms dei 360 ms occupati in più. Non sommare
tempo del processo e tempo in softirq. Per MiB entrano 724,76 e 724,74
segmenti dati, con 50,55 e 51,63 IRQ di porta e 49,41 e 49,89 attivazioni
NET_RX. Scarti, errori e mancata ricezione nei contatori disponibili, drop
softnet, time_squeeze e drop del backlog TCP sono zero. Il riempimento
istantaneo del ring resta ignoto.

### Quali intervalli pesano di più?

Un intervallo è il tempo tra due completamenti consecutivi osservati dal
processo. Comprende lavoro e attese. Il primo blocco resta a parte.
Per ogni soglia s sui 4095 intervalli g si sommano sia i tempi interi quando
g > s, sia gli eccessi max(g − s, 0). L'ultima colonna divide la differenza
degli eccessi per il divario totale di 373,601 ms. Le righe sono alternative.

| Soglia superata | Numero primo / secondo | Somma ms primo / secondo | Eccesso in più ms | Quota |
|---|---:|---:|---:|---:|
| 1 ms | 41 / 85 | 222,73 / 692,66 | 425,93 | 114,0% |
| 2 ms | 28 / 70 | 206,46 / 672,10 | 381,64 | 102,2% |
| 4 ms | 18 / 57 | 177,91 / 636,45 | 302,54 | 81,0% |
| 6 ms | 17 / 47 | 172,82 / 590,61 | 237,79 | 63,6% |
| 8 ms | 15 / 37 | 157,11 / 520,67 | 187,56 | 50,2% |
| 10 ms | 8 / 26 | 92,15 / 420,03 | 147,88 | 39,6% |
| 16 ms | 0 / 10 | 0 / 238,35 | 78,35 | 21,0% |
| 32 ms | 0 / 1 | 0 / 32,46 | 0,46 | 0,1% |

A 2 ms il resto del tempo, primo blocco incluso, cala di 8,035 ms.
Questo spiega la quota sopra il 100%. La mediana scende da 0,531 a 0,519 ms,
il p95 sale da 0,701 a 0,714, il p99 da 1,007 a 7,405 e il massimo da 15,47
a 32,46 ms. Sul PC il p99 dell'accodamento sale da 1,307 a 7,540 ms.
Nel primo passaggio 17 dei 28 intervalli oltre 2 ms terminano fra 16 e
32 MiB e il PC ne registra 14 nella stessa fascia. Nel secondo sono 49 su
70 fra 96 e 144 MiB, con 49 anche sul PC. Le fasce di byte consentono un
confronto aggregato. I buffer separano accodamento, emissione e ricezione.

### Esiste una periodicità?

**Gli inizi degli intervalli lunghi si concentrano su un ciclo di 10 ms.**
L'inizio osservabile è l'ultimo completamento prima del vuoto. Il blocco
successivo può aver fatto progresso anche durante il vuoto. A partire
dallo zero locale di ciascuna dose, 28/28 e 69/70 inizi oltre 2 ms cadono
tra 6,57 e 7,57 ms modulo 10 ms. La fascia è scelta dopo aver visto i dati.
Fra inizi consecutivi, 27/27 e 65/69 distanze sono entro 0,5 ms da un
multiplo positivo di 10 ms. Di queste 10 e 26 sono vicine a 20 ms.
Le durate e gli istanti finali risultano molto più dispersi.

La concentrazione circolare R è il modulo della media dei vettori di fase
unitari. Vale 1 a fase unica. Non dipende dall'origine scelta per il tempo.
Questo controllo descrittivo non assume l'indipendenza dei blocchi.

| Periodo o controllo | Prima copy | Seconda copy |
|---|---:|---:|
| Inizi oltre 2 ms, periodo 9 ms | 0,032 | 0,092 |
| Inizi oltre 2 ms, periodo 10 ms | 0,993 | 0,970 |
| Inizi oltre 2 ms, periodo 11 ms | 0,049 | 0,046 |
| Fini oltre 2 ms, periodo 10 ms | 0,364 | 0,122 |
| Inizi degli altri intervalli, periodo 10 ms | 0,021 | 0,050 |
| Inizi oltre 2 ms sul mittente, periodo 10 ms | 0,979 | 0,956 |

Anche a 5 ms, armonica della stessa griglia, R supera 0,96. A 10 ms
sul NAS la concentrazione rimane alta con verifica (0,970 e 0,987)
e si attenua con MSG_TRUNC (0,319 e 0,234). Le due `copy` mostrano 4 e 10
distanze di 19 blocchi fra pause consecutive, 1,1875 MiB. Il secondo
passaggio ne ha anche 7 da 20 blocchi. Un blocco equivale a 45 MSS da
1448 byte più 376 byte. La griglia dei blocchi si riallinea a quella degli
MSS ogni 181 blocchi. Nessuna distanza fra pause consecutive è un multiplo
esatto di 181. Questa risoluzione non identifica il segmento coinvolto.

Il tick di 10 ms è compatibile con i dati. Mancano la fase assoluta del
tick, le tracce di scheduling e la cronologia dei lavori concorrenti.
Il controllo del ricevitore ogni MiB precede solo 1 e 2 intervalli lunghi
nelle due prove. Le fotografie TCP_INFO del NAS e i contatori di sistema
circondano il ciclo. Non emerge una lettura diagnostica interna a 100 Hz.
La concentrazione sul PC può riflettere la propagazione delle attese
attraverso il flusso TCP. Non localizza l'origine del fenomeno.

### Le consegne riprendono su una scadenza comune?

La fase media iniziale è 6,880 e 7,261 ms sul tempo relativo di ciascuna
ricezione. Per correlare fase e durata abbiamo centrato la fase sulla sua
media circolare e riportato le differenze entro mezzo giro. Il coefficiente
di Pearson è +0,341 e −0,086. Limitandosi a ±0,5 ms dalla media resta +0,341
su 28 punti e diventa −0,011 su 69. Non si ripete un'anticorrelazione.
Le fasi finali sono disperse anche a 2, 2,5, 5, 20, 30 e 40 ms.
Il tempo assoluto CLOCK_MONOTONIC non è nel JSON del NAS. Il programma sottrae
l'origine presa prima di ARMED. Il primo ritorno può essere parziale,
quindi si ricava il primo completamento da durata totale meno somma
degli intervalli. I centesimi di secondo di uptime ai bordi non bastano
a localizzare la fase assoluta del tick. Sul PC il clock monotono è disponibile.
Le fasi medie degli inizi oltre 2 ms sul PC sono 1,219 e 1,006 ms modulo
10 ms. Si conserva soltanto il resto dell'origine PC modulo 10 ms.
Questa vicinanza è compatibile anche con attività del mittente. I due
clock non sono sincronizzati per questo confronto.

L'indice i del sorgente parte da zero. Ogni intervallo termina sul blocco
i e comprende il controllo che eventualmente lo precede. Le posizioni da
0 a 15 modulo 16 hanno questi conteggi oltre 2 ms.

| Passaggio | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 | 12 | 13 | 14 | 15 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Primo | 1 | 0 | 1 | 0 | 3 | 1 | 3 | 0 | 3 | 2 | 0 | 3 | 2 | 3 | 3 | 3 |
| Secondo | 2 | 5 | 2 | 6 | 3 | 4 | 1 | 6 | 5 | 3 | 5 | 6 | 3 | 5 | 7 | 7 |

Il poll è all'indice 0 modulo 16. In ognuna delle due serie questa classe
ha 255 opportunità, le altre 256. A modulo 32 le classi occupate sono
17 e 30, a 64 sono 21 e 45, a 128 sono 25 e 55. Le distribuzioni complete
sono in `block_zero_based` con denominatori in `eligible_zero_based`.
Il PC prepara il numero di sequenza e il suo complemento per blocco e
controlla la scadenza per ogni send anche parziale. Il custode PC separato
attende fino a un secondo per ciclo. Non si vede un vincolo fisso a ogni MiB.
A 100 MiB/s un MiB richiede 10 ms in media, ma il ritmo fra pause varia.

### Le repliche precedono la pausa?

I contatori del mittente passano da 3 a 14 segmenti ritrasmessi, da
1896 a 15792 byte e da 3 a 14 DSACK. I totali sono già presenti alla
chiusura in scrittura, invariati a drenaggio completato. Mancano gli
abbinamenti individuali. Si contano zero RTO e zero arrivi fuori ordine
sul NAS. I Loss Probe globali del PC passano da 15 a 36. Il tempo limitato
dalla finestra del ricevitore diminuisce da 2201 a 1308 ms, quello limitato
dal buffer del mittente resta nullo. Con MSG_TRUNC si osservano intervalli
fino a 21,61 ms anche senza repliche. Il rallentamento del verificatore
non dimostra un effetto protettivo.

Per entrambe le `copy` il volume ripetuto è incompatibile con una miscela
dei soli tagli da 376 e 1448 byte, assumendo una taglia per segmento.
Le firme di fine dati e fine credito restano possibili. Mancano sequenze
e credito istantaneo per attribuire gli eventi. Le sole copie di chiusura
non spiegano i byte e manca la firma storica di B2. Si conserva quindi
la classificazione **indeterminata**.

Alla prossima finestra adatta sul PC multicore confrontare osservatore
spento, acceso e spento a domanda libera. Campionare TCP_INFO sul socket
già aperto attorno a scadenze monotone di 1 ms senza recuperi, misurare
la durata della lettura e i campioni mancanti. Conservare il prefisso
restituito in RAM fino al drenaggio e i tempi di ogni send, inclusi i
ritorni parziali. Un incremento è delimitato dall'inizio della lettura
precedente e dalla fine della successiva. Confrontare prima con le pause
locali sullo stesso clock. Se gli intervalli si sovrappongono o manca un
limite all'errore fra clock, lasciare aperto l'ordine. La lettura dello
stato del socket può modificare i tempi. Nessun campionamento interno al
NAS e nessun cambio dei crediti H3 per il confronto dei ring.

### Come riprodurre le due finestre?

Le [serie temporali](evidence/asym-01-phy/v2/traces.json) conservano il
tempo del primo blocco e tutti gli intervalli in ns sui due clock.
Nelle [pause](evidence/asym-01-phy/v2/pauses.json) ogni terna riporta
blocco finale numerato da 1, inizio e fine in ns. Nei
[contatori](evidence/asym-01-phy/v2/samples.json) le righe includono
le prove in RAM. Il [bilancio](evidence/asym-01-phy/v2/summary.json)
separa processo, sistema e riscontri di integrità. Scaricare anche
[i calcoli temporali](evidence/asym-01-phy/v2/pauses.py.txt),
[il calcolo dei costi](evidence/asym-01-phy/v2/report.py.txt),
[il manifesto dei grezzi privati](evidence/asym-01-phy/v2/manifest.json)
e [le impronte](evidence/asym-01-phy/v2/SHA256SUMS.txt).
La trasformazione dai due registri è in `tools/asym-01-phy` a `1363c1c`.

```sh
sha256sum -c SHA256SUMS.txt
python3 -B pauses.py.txt traces.json | cmp - pauses.json
python3 -B report.py.txt samples.json | cmp - summary.json
```

## Quanto costa scrivere su NFSv3 N256?

**La riscrittura su RAM arriva a 74,33 MiB/s. La prima scrittura su file
vuoto arriva a 65,51 MiB/s.** Il NAS usa la candidata ordinaria, due worker,
export temporaneo isolato e sincrono. Ogni caso ha una sola osservazione.
Il primo tentativo si è fermato prima del mount del client perché il
controllo delle ricevute rifiutava anche il tmpfs previsto. La correzione
riconosce il mount di prova verificato e il suo ritiro, provati in ARM926.
Nel secondo turno il client e il server hanno verificato tutti e cinque i
contenuti. Il servizio ordinario N256 è tornato attivo e l'area è stata
rimossa. Nessun test di persistenza su dischi reali.

| Stato prima della scrittura | Dose | Dal primo pwrite alla fine di fsync, ms | In fsync, ms | MiB/s |
|---|---|---:|---:|---:|
| Vuoto, controllo prefisso | 256 KiB | 4,733 | 4,691 | 52,82 |
| Nuovo | 16 MiB + 37 B | 244,241 | 242,927 | 65,51 |
| Stesso inode troncato | 16 MiB + 37 B | 239,123 | 237,737 | 66,91 |
| Estensione dopo 256 KiB | 16 MiB + 37 B | 234,239 | 232,858 | 68,31 |
| Già popolato | 16 MiB + 37 B | 215,253 | 213,982 | 74,33 |

Il controllo singolo registra 262276 byte inviati in una WRITE, senza
COMMIT. Tolti i dati e i quattro byte del marcatore TCP restano **128 byte
di prefisso RPC/XDR**. Il conteggio sul client è compatibile con le 65 WRITE
e il COMMIT di ciascuna dose lunga. Il client ha atteso in fsync oltre il 99%
del tempo di ogni dose lunga. Questa attesa comprende il trasferimento
dei dati ancora in sospeso. Non è la durata del solo COMMIT. Le finestre
CPU comprendono altre attività, tra cui la verifica. Non isolano NFSD.

La media dei due tempi unitari di TCP senza verificatore è 10,378 ms/MiB.
NFS impiega 15,265 sul nuovo e 13,453 sulla riscrittura. In NFS-04 la
riscrittura da 1 MiB + 37 B seguiva una lettura, con chiamate e ordine
diversi. Per stimare il costo fisso e la pendenza servono più dosi omogenee
nello stesso stato. Anche la prova da 256 KiB cambia il contratto di commit.

Nel microbenchmark con la primitiva ARM H3 e indirizzi riutilizzati
la seconda copia con prefisso 128 costa 0,803 e 0,811 ms/MiB. Con pagine
allineate costa 0,791 e 0,785. Il primo stadio del modello a frammenti non
mostra un risparmio con RX-ALIGN. Anche eliminando la seconda copia su una
pagina ammissibile resterebbero circa 3,1 microsecondi lordi per pagina
da 4 KiB prima di sottrarre adozione e reintegro. Il bilancio netto non
è misurato sul Feroceon. La riscrittura usa pagine già presenti, per le
quali il prototipo prevede il percorso ordinario.

### Come verificare le scritture?

Scaricare [metodo](evidence/asym-01-phy/v3/nfs02-method.txt),
[estratto](evidence/asym-01-phy/v3/nfs02-samples.json),
[risultati](evidence/asym-01-phy/v3/nfs02-results.json),
[riduttore](evidence/asym-01-phy/v3/nfs02-replay.py.txt),
[manifesto](evidence/asym-01-phy/v3/nfs02-manifest.json) e
[impronte](evidence/asym-01-phy/v3/SHA256SUMS.txt) nella stessa directory.

```sh
sha256sum -c SHA256SUMS.txt
python3 -B nfs02-replay.py.txt | cmp - nfs02-results.json
```

## Come distinguere controllo di custodia e tick?

I due derivati offline in `tools/asym-01-phy` conservano nel risultato
l'origine monotona già acquisita. Uno mantiene la cadenza originale,
l'altro controlla il canale ogni 13 blocchi, passando da 256 a 316
controlli su 256 MiB. Il riferimento ARM è stato riprodotto identico.
Il test host ha superato 54 casi positivi, 12 veti e quattro prove
dell'orologio. Nel tratto ARM esaminato la variante a 16 blocchi conserva
203 istruzioni statiche, quella a 13 ne conta 207. Per separare tempo e
volume occorre verificare se gli inizi seguono l'orologio assoluto o
si spostano con l'indice del blocco. La seconda variante introduce
più lavoro. Nessuna delle due sostituisce il ricevitore del lotto GE1.

## Il tick spiega le pause?

**La fase degli inizi è concentrata. Manca l'evento di riferimento per attribuirla al tick.**
La H3 di Linux 6.12.119 ha timer periodico a 100 Hz, PREEMPT_NONE e
nessun timer ad alta risoluzione. Timer0 di Orion fornisce il tempo,
Timer1 genera gli eventi. L'origine monotona assoluta serve ad allineare
le sonde, ma non dà la fase del secondo timer.

| GE0 COPY su 256 MiB | 06 | 11 |
|---|---:|---:|
| IRQ 30 | 12.941 | 13.216 |
| Attivazioni NET_RX | 12.649 | 12.772 |
| Tick CPU in tutte le softirq | 112 | 138 |
| Tick CPU occupati / totali | 255/255 | 291/292 |
| CPU processo ricevente, ms/MiB | 8,763 | 8,388 |

Le cornici comprendono le operazioni di misura ai bordi. Le attivazioni
NET_RX aumentano dello 0,97%, il tempo contabile di tutte le softirq del
23,2%. Il secondo dato non è attribuibile per intero a NET_RX. In tutte
le otto dosi TCP, delta zero per scarti e time_squeeze nelle colonne 2 e 3
di softnet_stat e per NET_TX. Il driver serve anche TX nel poll combinato.
Il ricevitore controlla la custodia ogni MiB, il mittente anche sui ritorni
parziali. Il supervisore PC attende fino a un secondo e i contatori NAS
sono presi ai bordi. Non emerge una sonda periodica NAS da 10 ms nel kit.
Mancano TIMER, SCHED, i cambi di contesto del ricevitore e il dettaglio
di ksoftirqd/0. Il risultato di getrusage conserva solo i tempi CPU.

### Cosa può accadere anche con time_squeeze a zero?

- In `kernel/softirq.c` (488–501, 536–541, 598–602) i 2 ms diventano un
  jiffy. Il tempo fino alla scadenza varia indicativamente fra 0 e 10 ms.
  Dopo le azioni, se rimane lavoro, contano anche need_resched e il limite
  di dieci giri. È possibile risvegliare ksoftirqd. La scadenza non
  interrompe l'azione già in corso.
- In `net/core/hotdata.c` e `sysctl_net_core.c` i valori iniziali sono 300
  e 20.000 µs, due jiffy. Il controllo dopo il poll può superare i circa
  10–20 ms disponibili. In `net/core/dev.c` (6954–7024, 7120–7180) un
  singolo NAPI può esaurire il proprio peso di 64, finire nella lista di
  ripetizione e riattivare NET_RX senza esaurire il budget globale.
  H3 conserva crediti TX e refill di 64 e quanti di 16. Il recupero RX
  per memoria esaurita a 100 ms, il watchdog a 2 s e i MIB a 30 s
  hanno altre condizioni di intervento.
- Il valore iniziale di tcp_backlog_ack_defer è 1. Il percorso di
  svuotamento può cedere la CPU ogni 16 skb e differire un ACK fino
  al rilascio del socket. Non impone una pausa fissa di 10 ms.
  I valori effettivi dei tre sysctl e la moderazione non sono stati
  letti nel turno. L'inventario ETH-06 riportava RX 250 e TX 0 µs
  sulle due porte, riferimento storico.

### Quanto rimane visibile in ETH-06 84a?

Su GE0 singola con verifica, 84a raggiunge 71,61 MiB/s fra primo e
ultimo blocco completo, contro 72,23 e 74,73 nelle due FULL. Conserva
il massimo da 64 KiB di 16,685 ms, ma solo 256 marcatori da 1 MiB.
Nei 255 intervalli fra marcatori, 27 superano 16 ms con concentrazione
circolare degli inizi R10 pari a 0,471 (zero per fasi uniformi in
media, uno fase identica). Le 28 ritrasmissioni e i 28 DSACK sono totali.

La controprova usa solo finestre da 1 MiB che contengono davvero un
intervallo da 64 KiB oltre 2 ms. Sui casi 05, 06, 11 e 12 le rispettive
23, 25, 57 e 33 finestre danno R10 pari a 0,246, 0,193, 0,104 e 0,136.
Alla granularità originale gli inizi superano 0,97 su tutti e quattro.
La decimazione può quindi nascondere la fase. Da 84a non si può
stabilire se il fenomeno fosse già presente.

Riprodurre con `python3 phase.py.txt` nella directory v4 mantenendo
v2 accanto. [Marcatori e impronta della riduzione](evidence/asym-01-phy/v4/coarse.json),
[calcolo](evidence/asym-01-phy/v4/phase.py.txt) e
[impronte](evidence/asym-01-phy/v4/SHA256SUMS.txt). Le origini private
sono le quattro coppie plateau-84a e i quattro flussi FULL e COPY di v2.

### Come separare esecuzione e attesa?

Prima recuperare i due contatori di cambio contesto già restituiti da
getrusage e i contatori aggregati ai bordi. S7 (01728f3, maschera 64)
è una sonda diagnostica storica, assente dalla H3 ordinaria. Per
riqualificarla servono controlli spento/acceso/spento, intervalli chiusi,
identità del thread e nessuna perdita. I cambi di processo, risvegli e
ingressi e uscite del vettore 3 distinguono tempo eseguibile, esecuzione
e softirq su ksoftirqd. Da soli non identificano l'attesa sul socket.
Con il limite di 65.535 eventi in 4 MiB e 30 s, le sole coppie di
ingresso e uscita NET_RX richiederebbero circa 25–33 mila eventi per dose.
Nessuna variazione di HZ, scheduler, moderazione o budget.
