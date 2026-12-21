# MEM-03 · Quali modifiche entrano nella 1.91?

**Nessuna in questo turno.** La candidata resta a [8caabe2](https://github.com/LoreXaI/Revival-OS/commit/8caabe228351774008f58f93c66f67821f08e9f4). Sul TS-419P+ il controllo Samba è troppo variabile anche senza ritrasmissioni. La seconda richiesta DMA accelera la parità da 256 KiB ma il lavoro aggiuntivo del lettore resta sotto il 5% concordato. Nel [confronto con XOR nativo](#esito-fisico-del-confronto-nativo-a-4-kib) a 4 KiB, DMA QD1 riduce del 21,08% il lavoro del lettore. La verifica di parità 0011 non cambia il percorso effettivo della r5.

[Collaudi](index.md) · [Replay del simulatore](#quanto-lavoro-rimane-al-lettore) · [QK-01 e turni precedenti](qk01.md#mem-03-quanto-lavoro-recuperano-i-servizi) · [Protocollo congelato](evidence/mem03-close/v1/protocol-v1.json) · [Base, impronte e patch](evidence/mem03-close/v1/base.json)

| Intervento e sorgente | Cosa raggiunge | Beneficio e decisione | Rientro |
|---|---|---|---|
| CESA S1 direct · `1bdc775` | Lotti interi del messaggio, senza raccolta intermedia | 50.521.072 B di copia evitati per GET. Costo applicativo aperto, **mantenere sperimentale** | Invertire s1-direct.patch |
| Riuso socket AF_ALG · `6ee0259` | Due contesti per messaggio, indipendenti dal TCP | 846 → 14 accept4 su host. Costo applicativo aperto, **mantenere sperimentale** | Invertire socket.patch |
| Direct + socket · `6ee0259` dopo direct | Entrambi i percorsi | Risparmi funzionali confermati. Incremento sulla singola migliore ignoto, **mantenere sperimentale** | Invertire both.patch, poi direct |
| Parità XOR3 con due richieste in volo · `e498a9e` | Sonda X0D su DMA0 | Progresso rispetto a QD1 insufficiente, **mantenere sperimentale** | Sigillare sonda e ripristinare H3 |
| 0011 verifica P su CPU · `54ee4f0` | RAID5 con Async TX DMA sulla build dedicata | H3 già sincrono, RAID1 in servizio. **Archiviare** | Nessuna patch su H3 |

## Perché il confronto Samba è sospeso?

La r5 H3 deriva da `6e86468`. La verifica sulla candidata comprende il demone, la libreria e il selettore installati, oltre ai file modificati fra le due revisioni. Le tre varianti si applicano e si invertono separatamente sulla base. I quattro [GET diagnostici sul NAS](evidence/qk01/mem03-qual-v1/s1.json) hanno confermato Marvell per 7/7 risposte ciascuno, integrità e zero ripieghi. Il [replay host](evidence/mem03-close/v1/host.json) distingue le 846 send e recv per variante dalle aperture. Verificati 16 fork, otto cancellazioni, 48 errori EIO con scarto e 48 messaggi successivi integri, senza perdita di descrittori. Queste prove non misurano il costo delle nuove varianti sul NAS.

Il [pilota diagnostico](evidence/mem03-close/v1/pilot-result.json) ha completato 49 MiB in 4,700 s senza ritrasmissioni. Il nuovo controllo A/A usa lo stesso file sintetico in RAM e sei READ da 8 MiB più una da 1 MiB per GET sul listener isolato. Sonde server disabilitate, provider per finestra ignoto, TCP ai due estremi, dashboard periodica aggiunta rispetto al pilota. Tutti i 12 digest, la copertura e la pulizia sono validi. La dashboard ha prodotto 4–6 campioni per GET, quindi il p95 coincide con il massimo.

| Metrica | Massimo scarto assoluto su sei coppie | Tetto |
|---|---:|---:|
| CPU occupata NAS | 4,110 s | 0,667 s |
| Durata GET | 3,739 s | 1,046 s |
| Prima risposta a offset zero | 1,732 s | 1 s |
| Massima durata READ | 1,432 s | 1 s |
| Massima pausa di consegna | 1,404 s | 1 s |
| p95 dashboard | 1,152 s | 0,500 s |

CPU worker e memoria rispettano i margini. Il costo primario del NAS va da 110,2 a 199,8 ms/MiB. Anche ignorando a fini diagnostici il veto TCP, sei metriche superano il tetto. **Nessun confronto valido fra patch**. Quartetti bilanciati, controllo finale, NFS limitato e libero, due client sul NAS e nuova coppia di aggiornamenti restano fuori da questo turno. Al prossimo confronto misurare anche le regressioni di frequenza per singola patch e ordine. Ripartire da una serie nuova dopo aver verificato la ripetibilità.

[Controlli per GET](evidence/mem03-close/v1/aa.json) · [Margini, coppie e deriva](evidence/mem03-close/v1/stock.json)

## Dove varia la CPU?

Occupato da user, nice, system, IRQ e softirq di Linux. Differenze secondo GET meno primo, in secondi. Il residuo stima la parte esterna al worker sottraendo i suoi tick, con estremi leggermente diversi. Non identifica un processo o un driver.

| Coppia | Ritrasmissioni | Δ occupato | Δ worker | Δ residuo | Δ system globale | Δ system worker |
|---|---:|---:|---:|---:|---:|---:|
| 01 | 31 / 31 | −4,11 | +0,03 | −4,14 | −2,92 | −0,05 |
| 02 | 14 / 13 | +0,45 | −0,05 | +0,50 | +0,19 | −0,13 |
| 03 | 30 / 14 | +0,55 | −0,04 | +0,59 | +0,46 | +0,02 |
| 04 | 36 / 0 | −0,27 | −0,02 | −0,25 | −0,28 | −0,01 |
| 05 | 0 / 0 | +1,55 | +0,03 | +1,52 | +1,55 | +0,21 |
| 06 | 9 / 0 | +2,92 | +0,03 | +2,89 | +2,29 | −0,05 |

**Coppia 05.** La pausa tra il quarto e il quinto blocco consegnato passa da 2,037 a 3,206 s. Vale l’83% dei 1,412 s aggiuntivi. La READ 5 era già pendente. Il client richiede la 6 entro 1,4 ms dalla quarta consegna in entrambi i GET. Stessi 35.498 segmenti dati, 14 tick sul client, zero DSACK e timeout osservati. Il tempo busy TCP sul NAS scende da 670 a 610 ms. Nel worker i +210 ms system si accompagnano a −180 ms user. Restano circa 1,34 s system esterni. Sull’intero NAS user sale di un tick e softirq scende di uno. A 100 Hz senza contabilità IRQ dedicata i tick hardirq nulli non garantiscono costo nullo. Mancano campioni interni per localizzare il lavoro kernel nella pausa.

Nelle 12 prove il worker usa 1,92–2,04 s, con 12.577–12.580 fault minori, zero maggiori e RSS di picco 29.212–29.728 KiB. MemAvailable ai controlli esterni è almeno 416.424 KiB. Restano ignoti i minimi durante il GET, reclaim e writeback. Nella 05 le stime del numero di interrupt Ethernet si sovrappongono, 2.284–2.469 e 2.179–2.554. Il monitor non misura il tempo IRQ.

**Osservazione da isolare prima di riprovare.** Il secondo intervallo 4→5 della 05 è interamente coperto da una richiesta di salute in corso. Le chiamate dashboard vi ricadono per 2,70 s. Le durate includono attese sovrapposte. Un GET più lungo dà anche più occasioni di osservazione. Conservare nel simulatore gli intervalli come domanda concorrente con costo ignoto. Per discriminare l’effetto usare stock AB/BA con sole fasi iniziali della dashboard +150 e +650 ms, guardie e frequenza invariate. Misurare tick propri e dei figli conclusi di guardie e telemetria, separare PID riusati e figli ancora attivi. Questo controllo è proposto, non eseguito.

[Intervalli relativi e memoria](evidence/mem03-close/v1/exposure.json) · [Contabilità e scarti riproducibili](evidence/mem03-close/v1/accounts.json)

## Le ritrasmissioni precedono il nuovo driver?

**Sì.** Sulla r4 originale il campionatore seguiva solo SMB in due prove distinte. I 257 segmenti appartengono a SMB con NFS concorrente. Gli ACK corrispondono ai byte del ricevente sul tratto osservato, circa 59 s per socket. Mancano i campioni terminali dopo la chiusura. I prefissi applicativi di 176 e 64 MiB hanno digest corretto. I conteggi per MiB TCP usano i delta confermati nello stesso intervallo. Il numero di segmenti dati inviati manca nello storico.

| Riferimento e flusso | Segmenti ritrasmessi | Byte confermati TCP | Segmenti/MiB confermato |
|---|---:|---:|---:|
| r4 originale SMB isolato | 650 | 186.133.526 | 3,66 |
| r4 originale SMB con NFS | 257 | 68.363.504 | 3,94 |
| r4 C2+C0, P0, otto finestre SMB | 3.682 | 1.335.838.084 | 2,89 |
| r4 C2+C0, P0, stesse finestre NFS | 8.080 | 3.375.203.864 | 2,51 |

Nel [lotto P0 separato per protocollo](https://github.com/LoreXaI/Revival-OS/blob/138d4fc84636ec1a53ae347e3f36a475d4835ae0/tools/smb-datapath/qualification-8m/sim06/p0-reference-01/tcp.jsonl) tutte le 16 osservazioni hanno ritrasmissioni. La r4 C2 a READ 120 KiB ne registra anche con Nettle software, 28, 589 e 428. Per C1 si dispone di contatori globali misti. Nessun confronto a carico costante tra le generazioni.

Le [1.883 ritrasmissioni storiche](evidence/mem03-close/v1/transport.json) sono la somma dei delta di total_retrans per singolo socket TCP SMB trasmittente sul NAS. Cookie e identità del worker continui entro ogni GET, contatori crescenti, traffico SSH escluso, nessun carico NFS richiesto. Sono 2.726.584 B su 392 MiB di file, 4,804 segmenti/MiB utile. La media è 1.448 B in ciascun GET e nelle due prove r4. Il vecchio controllo si fermò all’ottavo GET per eccesso temporale di copertura worker, 614,57 e 633,26 ms sui due lati contro 600. Integrità 8/8, sette finestre complete, una interrotta e quattro assenti.

Nel nuovo controllo il mittente ha MSS 1.448 B. Otto GET su dodici con ritrasmissioni, 178/426.154 segmenti dati (0,0418%), 257.744 B su 588 MiB utili. Il client registra 3.401 pacchetti fuori ordine nelle otto finestre interessate. DSACK e RTO non aumentano. La differenza fra segmenti dati spediti e ricevuti è 179, con estremi non simultanei. I numeri non provano perdite sul filo. **Fenomeno TCP accertato, causa indeterminata**. Le vecchie e le nuove misure usano strumenti e carichi diversi.

### Passaggio a GE0/GE1

La sezione TX 669–1133 di mv643xx_eth in Linux 6.12.119 H3 coincide con la r4. Ricostruzione dalla [serie C1/C2/H1–H3](https://github.com/LoreXaI/Revival-OS/tree/fa90289ee1a8e3f9b2740d2200a73ada5cd8c0e5/tools/rc-int-01/ethernet/patches), SHA-256 finale `1898d6741ad3be5a6d1d08d7750cec2e9ea6f0c15a7a70fe94de29a90bcb86dd`. Verificati limite [checksum jumbo](https://lists.debian.org/debian-arm/2009/11/msg00111.html) di 1.600 B nel DTB, [limiti TSO, stop e risveglio, rilascio DMA](https://lists.openwall.net/netdev/2014/05/30/121), [allineamento e pubblicazione differita](https://lists.openwall.net/netdev/2015/10/18/19) e [indice dei piccoli frammenti](https://lists.openwall.net/netdev/2016/01/26/51). Resta il TODO di cleanup su errore di mapping TSO. Nessuna evidenza che l’errore sia avvenuto o che i GET abbiano usato TSO. Le [segnalazioni di corruzione](https://lists.openwall.net/netdev/2014/11/01/20) non descrivono l’esito di questi digest.

Per la prossima campagna confrontare prima Ryzen e notebook Gigabit in entrambe le direzioni, poi QNAP verso i due client e direzione inversa. Un flusso, stessa MTU, domanda pareggiata e poi libera, iperf3, HTTP, NFS e SMB isolati. Registrare alle estremità RSS, softirq, code, errori MAC/PHY, progressione TCP e offload effettivi. Nessun cambio preventivo alle impostazioni.

Gli otto contatori globali sono disponibili su entrambi gli host alla lettura separata, senza delta contemporanei utilizzabili. Raccogliere TCPSpuriousRtxHostQueues, TCPSpuriousRTOs, TCPFastRetrans, TCPTimeouts, TCPLossProbes, TCPDSACKRecv, TCPBacklogDrop e Tcp InCsumErrors. Tenere separati i [tentativi evitati per dati ancora accodati](https://docs.kernel.org/networking/snmp_counter.html) e le ritrasmissioni effettivamente conteggiate sul socket.

[Serie storiche, provenienza e campi assenti](evidence/mem03-close/v1/history.json)

## Parità e progresso applicativo

Su X0D il lettore verifica unità da 128 KiB su 8 MiB residenti. Il produttore calcola 16 MiB di parità con otto slot riusati e lo stesso numero di operazioni per ciascuna taglia. Le tre rotazioni bilanciano la posizione di CPU scalare, DMA0 QD1 e DMA0 QD2. Sono 18 finestre complete. Il riferimento CPU della sonda è un ciclo scalare. Il confronto con il kernel richiede una misura dedicata.

| Taglia | Percorso | Unità in 500 ms | Durata XOR (ms) | p95 intervallo lettore (ms) |
|---|---|---:|---:|---:|
| 16 KiB | Scalare | 543 | 419,29 | 0,635 |
| 16 KiB | QD1 | 764 | 152,33 | 1,857 |
| 16 KiB | QD2 | 766 | 150,97 | 1,260 |
| 256 KiB | Scalare | 485 | 423,30 | 0,688 |
| 256 KiB | QD1 | 675 | 112,20 | 1,229 |
| 256 KiB | QD2 | 715 | 104,54 | 1,562 |

I valori sono mediane per percorso. Il guadagno si calcola per rotazione prima della mediana. Con QD1 rispetto allo scalare il lettore guadagna il 37,75% a 16 KiB e il 41,97% a 256 KiB. A 16 KiB il p95 sale di oltre 1 ms in ogni coppia. Con QD2 rispetto allo scalare il guadagno sale al 46,46% e al 47,84%.

| QD2 rispetto a QD1 | Differenze di unità | Mediana appaiata | Differenze p95 (ms) |
|---|---|---:|---|
| 16 KiB | +2, +50, −15 | +0,262% | −0,448, −0,718, −0,597 |
| 256 KiB | +40, +32, +5 | +4,8265% | +0,333, +0,291, +0,375 |

**QD2 resta sperimentale.** A 16 KiB c'è un'inversione. A 256 KiB la direzione è concorde, ma il guadagno mediano resta sotto il 5% richiesto. Restano rispettati i limiti relativi alla durata XOR (+10%) e al p95 (maggiore tra 1 ms e 10%). Due callback ancora pendenti al ritorno della seconda richiesta, in tutte le ondate misurate, descrivono lo stato del software. Non misurano il numero di motori attivi.

### Quanto lavoro cade nella finestra

L'orizzonte principale parte dall'inizio interno del calcolo. Si contano i completamenti in (inizio, fine] e si conserva l'intero intervallo del completamento a cavallo dell'inizio. La finestra da 500 ms include il tempo rimasto al lettore dopo il calcolo e può includere verifiche e rilascio. A 256 KiB la coda esterna è circa 161–170 ms. Gli intervalli esterni prima e dopo, i primi 50 ms comuni e l'orizzonte di 1 s rimangono separati. [Intervalli relativi compressi](evidence/mem03-close/v1/reader.json.gz), [misure](evidence/mem03-close/v1/measured.json) e [confronto esplorativo QD1](evidence/mem03-close/v1/qd1.json) consentono il ricalcolo.

| Taglia | Percorso | Prima (MiB/s) | Primi 50 ms (MiB/s) | Durante XOR (MiB/s) | Dopo (MiB/s) |
|---|---|---:|---:|---:|---:|
| 16 KiB | Scalare | 243,33 | 145,0 | 121,04 | 235,83 |
| 16 KiB | QD1 | 240,83 | 72,5 | 91,90 | 239,17 |
| 16 KiB | QD2 | 232,50 | 97,5 | 104,72 | 235,00 |
| 256 KiB | Scalare | 245,00 | 110,0 | 121,32 | 245,83 |
| 256 KiB | QD1 | 234,17 | 142,5 | 131,67 | 230,00 |
| 256 KiB | QD2 | 244,17 | 127,5 | 135,11 | 239,17 |

A 16 KiB il lettore procede più lentamente durante XOR con QD1 che con il ciclo scalare. Il vantaggio a 500 ms comprende il tempo guadagnato finendo prima. A 256 KiB già nei primi 50 ms comuni il lettore progredisce di più con QD1. Il tempo di esecuzione della parità cambia fra percorsi, quindi solo le colonne a intervallo fisso hanno durata identica.

### Errore del pronostico congelato

Scarti mediani osservato meno previsto, nell'ordine scalare / QD1 / QD2.

| Taglia | Durata XOR (ms) | Lavoro lettore (MiB) | p95 (ms) |
|---|---|---|---|
| 16 KiB | +21,525 / +58,646 / +72,932 | −7,25 / −18,25 / −18,00 | −4,723 / +0,922 / +0,148 |
| 256 KiB | +12,658 / +34,600 / +40,618 | −12,625 / −31,750 / −27,250 | −3,035 / +0,191 / +1,023 |

Il [pronostico](evidence/mem03-close/v1/prior.json) usa un quanto fisso di 500 µs, una quota CPU ipotizzata e priorità al produttore. I [residui](evidence/mem03-close/v1/residuals.json) indicano un eccesso di ottimismo sul lavoro concorrente. Gli effetti di cache, memoria condivisa, risvegli e coda finale restano congiunti. I dati non vengono usati per correggere retroattivamente la previsione.


## Decisione separata su Async TX DMA

**La candidata conserva `CONFIG_ASYNC_TX_DMA=n` dopo il [confronto nativo](#esito-fisico-del-confronto-nativo-a-4-kib).** Su H3 il motore Marvell è disponibile. La build separata dei moduli RAID rende disponibile RAID456 anche quando la configurazione di base lo esclude. Nel modulo Async TX della root verificata la ricerca senza dipendenza restituisce un canale nullo. MD inizia il controllo P senza dipendenza. Il ripiego sincrono usa `xor_blocks()`. Il RAID1 presente sul banco non calcola la parità P.

Il riferimento progettuale è Linux 6.12.119. In [raid5.c](https://github.com/gregkh/linux/blob/v6.12.119/drivers/md/raid5.c#L2241-L2250) MD chiede la verifica. [mv_xor.c](https://github.com/gregkh/linux/blob/v6.12.119/drivers/dma/mv_xor.c) offre XOR e copia, senza verifica XOR nativa. Con un canale ammesso, nel [ripiego della verifica P](https://github.com/gregkh/linux/blob/v6.12.119/crypto/async_tx/async_xor.c#L376-L381) l'operazione può quindi passare all'acceleratore, seguita da `async_tx_quiesce()` e scansione CPU del risultato. [dma_sync_wait()](https://github.com/gregkh/linux/blob/v6.12.119/drivers/dma/dmaengine.c#L526-L545) può consumare CPU durante l'attesa. Il tempo disponibile per un lettore dipende da quanto rimane da attendere e da come termina l'operazione. Le altre operazioni MD possono seguire percorsi diversi.

### Evidenze acquisite prima del confronto

| Diagnostica del driver | X0D, Async TX disabilitato | X1D, Async TX abilitato | Δ fino a riposo osservato |
|---|---:|---:|---:|
| N | 87,75703 ms | 88,29924 ms | +0,54221 ms |
| Y | 88,36073 ms | 88,74381 ms | +0,38308 ms |

N e Y indicano la strumentazione, con 0011 assente. I [dati dei check RAID5](evidence/qk01/mem03-notify-v1/cost-raid.tsv) riguardano tre loop in RAM con 7.808 settori per membro e otto tick occupati in ogni finestra. In Y si passa da 0 a 1.024 XOR multisorgente, con 4 MiB di risultato. In N i contatori mancanti restano ignoti. Il controllo dello stato dell'array include un'attesa di 20 ms fra sonde. Lo scarto submillisecondo non risolve il costo del percorso. Manca il lettore simultaneo.

La [sonda diretta a 4 KiB](evidence/qk01/mem03-xor-turn-v1/qd.json) misura blocchi riusati e una CPU scalare. Il modulo kernel seleziona la routine XOR all'inizializzazione. Va registrato il nome della routine effettivamente scelta. Un confronto tra le due vecchie serie non può sostituire una coppia a lavoro identico.


### Che cosa ha già isolato la patch 0011

Su X1D lo stesso kernel ha eseguito il check P con il selettore 0011 prima disattivato e poi attivo su avvii diversi. I [quattro check](evidence/qk01/mem03-xor-turn-v1/check.json) includono una ripetizione diagnostica per ciascun avvio. In quella ripetizione si passa da 1.024 a zero operazioni DMA e da zero a 1.024 passaggi CPU nel solo intervallo di check. I tempi osservati fino a riposo passano da 86,583 a 88,029 ms. Senza contatori diagnostici passano da 87,027 a 86,517 ms. Cambia il segno e restano otto tick occupati per prova, con due tick da softirq a system. Alternare il selettore modifica il percorso. Queste prove non identificano un guadagno CPU o applicativo.

La prima attivazione, interrotta per parametro rimasto disabilitato prima dei loop, resta esclusa. La [regressione host](evidence/mem03-close/v1/mismatch.json) applica e inverte la patch e verifica cinque casi da 1.024 pagine. Pagina pulita, errore al primo byte, tre pagine errate, più errori sulla stessa pagina ed errori che si compensano per XOR producono rispettivamente 0, 8, 24, 8 e 0 settori discordanti. È una verifica del conteggio e del limite della parità, senza riparazione. 0011 viene archiviata. La 0010 rimane fuori finché il carico non attraversa biofill.

I [due avvii X1D conclusi](evidence/mem03-close/v1/kernel-templates.json) selezionano entrambi **arm4regs**. I 1.471 e 1.469 MB/s decimali si riferiscono a `do_2` con due buffer ripetuti da 4 KiB e preemption disabilitata. Nel [codice di calibrazione e dispatch](https://github.com/gregkh/linux/blob/v6.12.119/crypto/xor.c) la chiamata con due sorgenti esplicite usa invece `do_3`. Nel check a tre membri P è la destinazione iniziale e il percorso sincrono elimina P dall'elenco delle sorgenti esplicite. Usare il numero di avvio come banda del check falserebbe il confronto.

### Quanto pesa il modo di attendere?

L'[analisi di sensibilità](evidence/mem03-close/v1/native.json) parte dalle tre rotazioni della sonda X0D a 4 KiB. Per operazione si osservano 42,62–50,09 µs scalari e 35,36–36,79 µs DMA. Il modello divide ciascuna durata DMA tra lavoro CPU e intervallo potenzialmente autonomo. Solo la frazione di quest'ultimo libera da polling può servire il lettore. A entrambi i bracci si aggiungono ripristino e verifica integrale. I tempi della vecchia sonda comprendono già i suoi controlli interni, non separabili dal resto. Le quote aggiunte esplorano un costo incrementale ipotetico. Dividendo il tempo CPU residuo in 500 ms per 500 µs si ottiene un limite ideale in unità da 128 KiB. Si assume un lettore sempre pronto. Non si stima il p95 con questo calcolo.

Esempio ipotetico con routine nativa 1,5 volte più veloce dello scalare, 10% del tratto invio→callback attribuito alla CPU, verifica da 4 µs, ripristino da 8 µs e pressione aggiuntiva nulla.

| Quota del tratto autonomo consumata in polling | Δ mediano unità lettore QD1 vs nativo | Velocità nativa al pareggio CPU, mediana rispetto allo scalare |
|---|---:|---:|
| 0% | +5,60% | 2,32× |
| 50% | +1,83% | 1,70× |
| 100% | −1,83% | 1,34× |

La sonda diretta può sospendere il chiamante. Nel check MD l'estremo di polling completo è pertinente per il lavoro ancora pendente all'ingresso in attesa. La frazione reale resta ignota. Nelle 1.296 combinazioni, 432 per quota, il guadagno mediano raggiunge il 5% in 106, 58 e 18 casi rispettivamente. La griglia esplora velocità native da 1× a 16×, quote CPU del 10 e 40%, pressione da 0 a 50%, scansioni da 0 a 10 µs e ripristini da 0 a 16 µs. Gli zeri sono controlli ideali. I conteggi dipendono dalla griglia e non sono probabilità di successo. Il risultato cambia segno anche mantenendo fissa la velocità nativa. Questo basta per richiedere la prova appaiata prima di intervenire sul firmware.


### Esito fisico del confronto nativo a 4 KiB

**Mantenere Async TX DMA disabilitato sulla r5.** Nello stesso avvio X0D il kernel ha selezionato `arm4regs`. Il lettore completa meno lavoro con DMA0 QD1 in tutte le coppie. La differenza mediana appaiata è **−21,08%** a fronte del +5% richiesto. Anche il tempo di parità supera il limite del +10% in ogni coppia. Il p95 rimane entro il margine. Questo confronto sostituisce il riferimento scalare per la decisione sul check P a 4 KiB. La generazione di parità in scrittura, la ricostruzione in modalità degradata e il calcolo P+Q richiedono evidenze proprie.

Ognuna delle otto prove controlla 2.048 pagine, per 8 MiB di risultato. Le unità del lettore sono blocchi da 128 KiB verificati nei primi 500 ms dall'inizio della parità. I numeri nelle colonne sono sempre CPU → DMA, anche quando si è iniziato con il DMA.

| Ordine | Unità del lettore | Δ lavoro | Durata parità (ms) | Δ p95 (ms) |
|---|---:|---:|---:|---:|
| 1 AB | 840 → 701 | −16,55% | 106,02 → 237,67 | −0,015 |
| 2 BA | 858 → 665 | −22,49% | 121,77 → 237,56 | +0,061 |
| 3 BA | 889 → 658 | −25,98% | 100,77 → 230,16 | +0,086 |
| 4 AB | 880 → 707 | −19,66% | 100,70 → 234,33 | +0,009 |

**Costo del percorso completo.** Mediane sui quattro casi per braccio. Ogni fase ha una propria mediana. Il tempo del produttore misura il task, mentre le altre durate includono anche la prelazione.

| Voce | CPU nativa (ms) | DMA QD1 (ms) |
|---|---:|---:|
| Ripristino della pagina | 8,18 | 8,08 |
| Scansione del risultato di tutte le pagine | 17,71 | 22,33 |
| Corpo completo della parità | 103,39 | 235,94 |
| Richiesta esterna con preparazione e verifica finale | 106,42 | 241,66 |
| CPU del produttore | 50,01 | 104,59 |

La chiamata XOR nativa occupa 24,45 ms di tempo trascorso cumulato. Sul ramo DMA si osservano 18,70 ms per il mapping e 5,71 ms per il rilascio, 8.192 associazioni e altrettanti rilasci per finestra. Ogni finestra DMA ha 2.048 callback successive al ritorno di submit, 2.048 IRQ sul primo motore, zero sul secondo e 2.048 cambi di contesto volontari del produttore. I 171,35 ms del drenaggio comprendono attesa, risveglio e interrogazione di stato. I 39,61 ms tra invio e callback si sovrappongono a queste fasi. La sottrazione non isola il costo dello scheduler.

Le mediane del lettore passano da 43 a 40,5 unità nei primi 50 ms, da 869 a 683 a 500 ms e da 1.853 a 1.639,5 a 1 s. Il risultato a 500 ms è persino inferiore al minimo della griglia di sensibilità (−20,91%). La griglia era un limite ideale su una geometria precedente, senza previsione statistica. Conserviamo il dato per valutare i costi per richiesta e il lavoro realmente disponibile dopo il risveglio. Nessun aggiornamento dei coefficienti.

I quattro controlli preliminari, esclusi dal confronto, rilevano zero errori con parità corretta e tutte le 768 richieste alterate previste per entrambi i percorsi. A e B concordano sui dati grezzi. Nessun ulteriore turno MD per questa ipotesi. La sonda usa attesa su completamento e destinazione DMA separata. Il check MD con polling rimane un percorso diverso. Il RAID1 in servizio non è stato usato nella prova.

[Controlli](evidence/mem03-close/native-v1/controls.json) · [Intervalli e contatori anonimi](evidence/mem03-close/native-v1/reader.json.gz) · [Riduzione appaiata](evidence/mem03-close/native-v1/result.json) · [Manifesto](evidence/mem03-close/native-v1/manifest.json) · [SHA-256](evidence/mem03-close/native-v1/SHA256SUMS.txt)

### Protocollo originale e criteri di prosecuzione

Il [piano congelato](evidence/mem03-close/v1/native-plan.json) precede il turno fisico separato X0D. Il primo stadio è completato. Lo stadio di conferma MD resta fuori dal turno.

La [sonda X0D e le prove riproducibili](https://github.com/LoreXaI/Revival-OS/tree/78c164543291c533e4d3a19eb9c4cd2d73cb9037/tools/kirkwood-sim/qk01/mem03/closure/native-probe) e il [lettore con riduttore](https://github.com/LoreXaI/Revival-OS/blob/78c164543291c533e4d3a19eb9c4cd2d73cb9037/tools/kirkwood-sim/qk01/mem03/closure/native_reader.py) sono quelli verificati prima del turno. Due build X0D identiche. Il guest ARM926 ha verificato il ramo CPU e rilevato tutte le 768 richieste alterate attese su 2.048 a 4 KiB. L'estratto ARM di arm4regs e la fixture host superano anche callback anticipata, nove guasti simulati e nove ingressi rifiutati. La prova fisica del lettore è riportata nella tabella precedente.

1. **Confronto diretto.** Otto finestre su X0D in quattro coppie AB, BA, BA, AB. A usa `xor_blocks(2, 4096, P, [D0,D1])` in forma schematica. B calcola lo stesso residuo con DMA0 QD1 da P, D0 e D1 in uscita distinta. Otto slot allineati riusati e 2.048 operazioni da 4 KiB per finestra. Ripristinare gli stessi input prima del riuso. Includere il ripristino e la scansione integrale dei 4 KiB dopo ciascun completamento nella misura. Rendere esplicito il costo dell'uscita distinta. Verificare su entrambi un controllo positivo e un errore deliberato su dati sintetici prima delle finestre.
2. **Tempi e progresso.** Conservare inizio, fine, mapping, invio, completamento, attesa effettiva del chiamante, rilascio, scansione, CPU del produttore e del sistema, IRQ e memoria. Evitare di sommare segmenti sovrapposti. Il lettore residente deve progredire sullo stesso core con identico carico, priorità e orizzonti. Latenza p95 degli intervalli tra completamenti con almeno 20 campioni nell'orizzonte principale, conteggio unità integre a 500 ms e completamento dell'intero lavoro di parità entro quel confine. Osservare anche i primi 50 ms, la coda e 1 s. Le durate senza separazione fra attesa attiva e sospensione restano tali.
3. **Conferma MD obbligatoria per l'abilitazione.** Se la sonda giustifica il seguito, confrontare X0D e X1D con la sola opzione Async TX differente, 0011 disattivata, RAID5 su tre loop temporanei in RAM. Ripristinare gli stessi dati, attendere il termine del resync, separare scritture complete e parziali dal controllo P. Quattro blocchi corrispondenti per profilo con lettore. Annotare l'ordine degli avvii. Una sola permanenza per profilo confonde effetto del kernel ed effetto del boot. Prima di decidere, ottenere il controllo in ordine inverso in un turno compatibile. Usare estremi di check verificabili nel kernel o dimostrare la risoluzione necessaria. Verificare 1.024 controlli logici di pagina. I 7.808 settori per membro sono una misura storica del traffico, distinta dagli 8.192 settori logici coperti dal check per membro. Registrare per fase avanzamento, mismatch, submit e completamenti, CPU e intervalli realmente sovrapposti.
4. **Criterio proposto prima delle prove.** Richiedere direzione positiva in ogni coppia e guadagno mediano di almeno il 5% sul lettore. In ogni coppia, durata della parità entro +10% e p95 entro il maggiore fra +1 ms e +10%. Integrità, guardie, ritorno a riposo e pulizia obbligatori. Dati incompleti o risoluzione insufficiente sospendono il giudizio. Il superamento della sonda consente solo la conferma MD. L'opzione coinvolge anche altre operazioni Async TX. Prima di abilitarla servono controlli RAID1, RAID5, RAID6, percorsi copia, avvio e recupero sul profilo candidato. Il motore non offre P+Q nativo e il vantaggio su P non si trasferisce automaticamente a RAID6.

## Quanto lavoro rimane al lettore?

**QK-01, simulazione sperimentale sim-v1.** A 4 KiB il confronto dipende dalla routine CPU scelta. La sonda nativa usa `arm4regs/do_3`. In ciascuna delle quattro finestre DMA abbiamo sommato mapping e rilascio, poi calcolato la mediana. Il risultato è **24,409 ms**, vicinissimo ai **24,453 ms** delle chiamate XOR native nelle finestre di controllo. Sono tempi trascorsi. Il controllo scalare da 16 e 256 KiB usa un'altra routine, altre dimensioni e un altro carico.

### In quale intervallo si accumula il divario?

Ogni coppia ha gli stessi tagli temporali nei due bracci, a partire dall'inizio della parità. La tabella riporta le unità da 128 KiB completate in più o in meno con DMA QD1 rispetto all'XOR nativo. Il completamento conta una sola volta, anche quando il lavoro inizia nell'intervallo precedente.

| Coppia | Fino alla prima fine del calcolo | Da lì fino all'ultimo ritorno dalla chiamata | Dopo entrambi i ritorni fino a 500 ms | Totale a 500 ms | Solo fra 500 e 1.000 ms |
|---|---:|---:|---:|---:|---:|
| 1 AB | −9 | −143 | +13 | −139 | +39 |
| 2 BA | −11 | −147 | −35 | −193 | −66 |
| 3 BA | −17 | −170 | −44 | −231 | −79 |
| 4 AB | −13 | −160 | 0 | −173 | +11 |

Il divario maggiore si apre quando il calcolo CPU è già finito e la prova DMA è ancora in corso. L'intervallo include anche le verifiche di fine richiesta. Il segno variabile nella seconda metà del secondo sconsiglia di attribuirla a un effetto residuo del motore. Per finestra DMA la somma di submit e drenaggio, meno il tempo fra submit e callback, dà un limite inferiore cumulato di 127,61–135,05 ms fra timestamp della callback e fine drenaggio. Comprende anche codice della callback e controllo dello stato. Il costo dei soli risvegli rimane ignoto.

### Quali ipotesi cambiano il risultato?

Il modello a eventi conserva un solo core e un solo motore. Usa tre prove isolate da 4 KiB antecedenti alla controprova, un lettore sempre pronto e la stessa domanda di parità. La base assegna alla routine nativa una velocità ipotetica quadrupla rispetto al ciclo scalare. Le righe modificano una condizione alla volta, poi le combinano con pressione aggiuntiva su mapping, motore e rilascio. Mediane simulate a 500 ms con sospensione del produttore.

| Ipotesi | Parità DMA (ms) | Unità lette | Δ rispetto al ciclo scalare | Δ rispetto a do_3 ipotetico |
|---|---:|---:|---:|---:|
| Sovrapposizione completa | 97,20 | 866 | +14,68% | −3,88% |
| Ripresa ritardata di 50 µs per pagina, core disponibile | 199,60 | 866 | +14,68% | −3,88% |
| 10 µs di CPU in più per sospensione e ripresa | 117,68 | 825 | +9,26% | −8,43% |
| Lettore in stallo per metà del tempo del motore | 97,20 | 836 | +10,58% | −7,32% |
| Effetti combinati con pressione aggiuntiva del 50% | 245,75 | 759 | +0,40% | −15,85% |

**Un ritardo che lascia il core disponibile può allungare la parità senza ridurre il lavoro a 500 ms.** La simulazione distingue questo caso dal servizio CPU aggiuntivo, dall'attesa attiva e dagli stalli del lettore. Anche lo scenario combinato rimane più ottimista del −21,08% fisico. La vicinanza di una singola durata non identifica i coefficienti. Le previsioni originali restano congelate e consultabili con i loro [errori](evidence/mem03-close/v1/residuals.json). Per valutare una nuova previsione servirà una serie indipendente.

Il catalogo separa 86 casi con osservazioni, 18 senza misura e 4 con lavoro specifico evitato. Una geometria diversa, compresa la cache dichiarata calda, richiede evidenze proprie. Anche il replay dei 12 GET H3 mantiene distinto il tempo delle sonde dalla CPU. Nella coppia 05, attribuire ipoteticamente 50 ms a ogni richiesta completa di dashboard o salute produce un incremento di 61,83 ms fra i GET. Attribuire il 10% di un core a ciascuna sonda durante la richiesta produce invece 372,33 ms. Nessuna delle due ipotesi misura il costo effettivo. Il confronto direct e socket resta sospeso in attesa di ETH-06 su GE0/GE1 e di un riferimento ripetibile.

Da `tools/kirkwood-sim/qk01` eseguire `python3 -B -m mem03.closure.consolidate --verify`. [Metodo e codice](https://github.com/LoreXaI/Revival-OS/tree/6f45b468837eb78a5cef64f3903234e3387b088e/tools/kirkwood-sim/qk01/mem03/closure) · [Intervalli appaiati](evidence/mem03-close/sim-v1/service.json) · [Scenari CPU e DMA](evidence/mem03-close/sim-v1/handoff.json) · [Percorsi coperti](evidence/mem03-close/sim-v1/transfer.json) · [Controllo Samba](evidence/mem03-close/sim-v1/observer.json) · [Manifesto](evidence/mem03-close/sim-v1/manifest.json) · [SHA-256](evidence/mem03-close/sim-v1/SHA256SUMS.txt)

## Chiusura del banco

Rientro al kernel H3 originale e alla root r5 con Samba S1 predefinito. Doppia rilettura NOR conforme, 4 MiB integri in ciascun verso dalla RAM di soccorso. Con supporti reinseriti sono stati verificati RAID1 completo a riposo, ext4 in lettura e scrittura senza errori, NFS, rTorrent, SSH, cron, dashboard e assenza di listener di prova e sonde. TFTP temporaneo rimosso. I riferimenti di recupero restano nel deposito privato. Nessun aggiornamento della candidata, di main o dei canali di distribuzione.

Il [piano delle 18 finestre](evidence/mem03-close/v1/plan.json) e la previsione restano separati dalle misure. I nove lotti K5 precedenti, il pilota Samba, le 12 finestre A/A e le 18 finestre di parità restano esclusi dalla calibrazione. Nessun nuovo campione è stato riclassificato come riserva indipendente.

[Manifesto](evidence/mem03-close/v1/manifest.json) · [SHA-256](evidence/mem03-close/v1/SHA256SUMS.txt) · [Riproduzione e sorgenti](https://github.com/LoreXaI/Revival-OS/tree/d616ec11a46d703a941c9a4083ca0d81b80d4a48/tools/kirkwood-sim/qk01/mem03/closure)
