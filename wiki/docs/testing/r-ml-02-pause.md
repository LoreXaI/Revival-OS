# Da dove arrivano le pause di circa 16 ms?

**Nel guest Linux 6.12.119 il primo aggiornamento persistente del check spiega meglio le repliche della firma rispetto ai timer da 3 ms.** Nelle quattro fasi su file la lettura più lenta è sempre la prima osservata da QEMU dopo la coppia di SYNCHRONIZE CACHE. Spostando le immagini su tmpfs la coda lunga scompare nei due ordini senza strace. Il risultato riguarda i dischi virtuali. Mancano eventi interni delle due letture originali da 16,278 e 16,328 ms, che restano nel [bilancio di selezione e nelle repliche](r-ml-02.md).

## Prima viene il worker o il dispositivo?

Nei [132 casi aggregati](evidence/r-ml-02/v1/read-recovery.json) il bilancio di settori di 72.704 consegne non richiede letture di recupero aggiuntive. Un retry interno invisibile ai contatori resta possibile. La ripetizione del file da 8 MiB è prevista dal protocollo. Le 31 letture oltre 5 ms del profilo intermittente si concentrano nei gruppi 1, 4 e 7 contando da uno. Spostando l'avvio di 125 ms cambia anche dove cade l'interferenza. [Fasi e valori assoluti](evidence/r-ml-02/v1/tails.json).

Nel [percorso RAID1](https://github.com/gregkh/linux/blob/v6.12.119/drivers/md/raid1.c#L2675-L2740) anche l'ultima lettura riuscita di un blocco di sincronizzazione può condurlo in retry_list. Il worker estrae dal fondo, rilascia il lock, passa da sync_request_write a process_checks e restituisce il buffer. Riesamina le scritture pendenti fra le estrazioni. Il suo plug è distinto da quello di md_do_sync. La lista può svuotarsi in una sola permanenza sul core. Il replay S5/S7 del guest DIAG di A ritrova 668 completamenti in 293 intervalli completi, fino a 31 in 13,907 ms lordi. L'intervallo include possibili IRQ. Non equivale al solo confronto.

Le nuove [tracce del worker](evidence/r-ml-02/v1/latency.json) distinguono il credito 8/12 con lettore dall'avvio (work) dal limite nativo con lettore dopo un secondo (shift). Valori massimi tra i due ordini e i due helper. Le colonne possono appartenere a intervalli diversi.

| Serie e profilo | Permanenza massima osservata, ms | Completamenti massimi | Ultimo endio → ritorno pread, ms |
|---|---:|---:|---:|
| work B | 2,612 | 22 | 2,643 |
| work D | 2,744 | 24 | 3,028 |
| shift B | 5,014 | 31 | 1,819 |
| shift D | 2,931 | 31 | 1,760 |

Nel worker cond_resched restituisce 1 in 258/4.052 passaggi B e 299/4.032 D in work, in 1.359/3.996 e 1.273/3.970 in shift. Nel produttore le rispettive frequenze sono 73/4.268 e 76/4.268, poi 81/4.116 e 58/4.116. Un punto di ripianificazione non garantisce il servizio al lettore. Il sonno di un tick in raid1_sync_request richiede nr_waiting sul gruppo prima della barriera. Zero ingressi diretti E35 nelle 24 fasi con questa sonda. Il risultato non si estende al caso con scrittore. Un limite alle estrazioni sul modello del [budget NAPI](https://docs.kernel.org/6.12/networking/napi.html) richiederebbe una regola sicura di ripresa e rischierebbe di rallentare la restituzione dei buffer. Le punte qui localizzate non ne giustificano il costo.

Nelle 40 fasi con cronologia, 15/10.240 consegne raggiungono 10 ms. Al loro inizio risultano **64 o 320 blocchi chiusi**, ossia 4 o 20 MiB. Nelle otto fasi dispatch la traccia mostra quattro episodi su 2.048 con 14,835–14,902 ms dalla consegna al driver al completamento SCSI. Da 14,559 a 14,775 ms cadono con idle corrente. Fra emissione block ed ingresso nel driver bastano 1–2 µs, dal completamento SCSI al block circa 3 µs. Né idle né la durata nel driver misurano il servizio meccanico. Sono possibili IRQ, sospensione dell'emulatore e latenza del supporto.

## È un jiffy arrotondato?

La previsione è dimensionalmente corretta. A 100 Hz periodici, con PREEMPT_NONE senza timer ad alta risoluzione, 3 ms diventano un tick. Per il delayed work a j+1, [calc_index](https://github.com/gregkh/linux/blob/v6.12.119/kernel/time/timer.c#L568-L582) arrotonda al livello zero alla tacca seguente. La scadenza nominale può cadere fra 10 e 20 ms prima della latenza del worker. Le tre strade hanno però prerequisiti osservabili.

- [SCSI_QUEUE_DELAY](https://github.com/gregkh/linux/blob/v6.12.119/drivers/scsi/scsi_lib.c#L1776-L1812) richiede il mancato budget e ulteriori condizioni sul dispositivo.
- [BLK_MQ_RESOURCE_DELAY](https://github.com/gregkh/linux/blob/v6.12.119/block/blk-mq.c#L2190-L2215) riguarda il riavvio di una lista residua per risorse o budget se non prevale un rilancio immediato.
- [BLK_MQ_BUDGET_DELAY](https://github.com/gregkh/linux/blob/v6.12.119/block/blk-mq-sched.c#L132-L167) può intervenire anche dopo la restituzione di un budget senza una richiesta estratta.

Nelle otto fasi LDMIA B/D senza strace della [controprova sulle code](evidence/r-ml-02/v1/queues.json), **5.623 ritorni queuecommand** con esito zero e nessun rifiuto di dispatch, budget negato, requeue o richiesta di uno dei tre rinvii. Le 1.193 programmazioni hctx hanno tutte ritardo richiesto zero, nessun timer già pendente e 1.193 esecuzioni osservate. Massimo intervallo per contesto 1,632 ms. Un primo accesso D è iniziato prima della registrazione nel kernel. Resta nel massimo applicativo. Copertura interna 2.047/2.048. I contatori arrivano alla fine del ciclo di produzione, senza estensione implicita alla coda del check.

| Immagini e ordine | Profilo | Lettura più lenta da zero | Pausa ms | Ingresso driver dal tick ms | Tick attraversati | Ritorno queuecommand µs | SCSI ms | Primo flush membro 0 ms |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| File andata | B | 144 | 15,989 | 7,182 | 2 | 24 | 14,614 | 15,789 |
| File andata | D | 141 | 17,842 | 3,304 | 1 | 18 | 14,931 | 15,848 |
| File ritorno | D | 136 | 7,297 | 1,321 | 0 | 16 | 5,885 | 6,764 |
| File ritorno | B | 150 | 16,379 | 7,550 | 2 | 23 | 14,901 | 16,046 |
| RAM andata | B | 0 | 4,400 | 8,845 | 1 | 21 | 2,133 | 0,136 |
| RAM andata | D | 0 | 5,020 | 3,078 | 0 | 20 | 3,177 | 0,117 |
| RAM ritorno | D | 0 | 4,117 | 0,227 | 0 | 43 | 0,150 | 1,247 |
| RAM ritorno | B | 0 | 5,912 | 3,324 | 0 | 21 | 4,395 | 0,140 |

La fase usa il campione E99 precedente all'ingresso E82 e il ritorno immediatamente successivo E85 sul guest UP. L'episodio D da 17,842 ms attraversa un solo tick nel driver. Nessun segnale motiva ora una variante a 250 o 1.000 Hz, che cambierebbe anche il valore temporale dei crediti MD. Riaprire se compaiono ingressi nei rami di rinvio. In quel caso tenere separati 100 Hz, stesso obiettivo in millisecondi e stesso numero di tick.

## Che cosa succede ogni 4 MiB?

Nel [ciclo MD](https://github.com/gregkh/linux/blob/v6.12.119/drivers/md/md.c#L9337-L9364) basta superare un sedicesimo del volume. Su 130.944 settori la soglia è 8.184 settori. Il primo superamento osservato vale 8.192. MD drena, aggiorna curr_resync_completed, imposta MD_SB_CHANGE_CLEAN e notifica l'avanzamento. La [scrittura del superblocco](https://github.com/gregkh/linux/blob/v6.12.119/drivers/md/md.c#L1025-L1040) richiede PREFLUSH e FUA. Anche un check sano di dati identici può perciò comportare scritture di metadati. I 15 aggiornamenti osservati per fase distano tutti 4 MiB. Altri rami dipendono da tempo e limiti del tratto. L'intervallo non si trasferisce a un RAID di diversi TiB.

QEMU [gestisce SYNCHRONIZE CACHE](https://github.com/qemu/qemu/blob/v10.2.1/hw/scsi/scsi-disk.c#L2083-L2089) con un flush asincrono. Fra le implementazioni del [supporto file](https://github.com/qemu/qemu/blob/v10.2.1/block/file-posix.c#L1625-L1635) c'è fdatasync. Il [timer SCRIPTS](https://github.com/qemu/qemu/blob/v10.2.1/hw/scsi/lsi53c895a.c#L1083-L1119) è armato a 500 µs virtuali. I quattro avvii mostrano 72 partenze e 72 scadenze. Zero di entrambe fra la prima e l'ultima READ dei rispettivi otto flussi osservati. Nessun tb_flush registrato, senza escludere traduzioni a freddo.

Le [sequenze LBA e gli eventi](evidence/r-ml-02/v1/queue-samples.json.gz) allineano per avvio 1.024 letture senza check e due serie da 256 durante il check. Il massimo senza check è 1,964–3,852 ms. Nelle quattro fasi su file il primo flush del membro 0 inizia 0,785–1,011 ms prima dell'accesso peggiore. L'ordine host mostra la prima lettura del flusso successiva ai marcatori dei due flush esattamente agli indici 144, 141, 136 e 150. Sulle immagini temporanee in RAM la punta cade invece alla lettura iniziale, oltre 190 ms prima del primo aggiornamento. Il cambio di supporto riguarda tutti i membri e il kit. Restano le richieste di persistenza, cambia il costo di soddisfarle.

**Controllo perturbativo separato.** Con strace su file, fase D, il primo flush occupa 14,785 ms e un fdatasync nella stessa finestra host 13,917 ms. Attesa massima cumulata in runqueue per singolo thread QEMU 1,082 ms nei 64,065 ms intorno al marcatore. In RAM il flush D dura 0,274 ms e le due chiamate host 9 e 10 µs. La fase B su file offre il controesempio decisivo. Il massimo da 17,985 ms include 16,572 ms **dopo** endio e solo 0,311 ms nel driver. In RAM sotto strace anche B e D superano 11 ms, di cui 10,519 e 9,565 ms dopo endio. Si può creare un'altra coda misurando la prima. Il campionamento di schedstat usa tempo host, senza corrispondenza esatta con il clock guest. Non separa ogni arresto per ptrace dal costo del dispositivo. [Tentativo escluso per marcatore seriale troncato](evidence/r-ml-02/v1/queue-exclusion.json).

**Decisione.** Tenere i flush, le barriere, il worker e i ritardi globali invariati. Separare le distribuzioni su file e in RAM, conservando i massimi di entrambi. Prima di attribuire un picco sul Feroceon a R o al riuso distinguere sullo stesso tratto gli aggiornamenti di avanzamento, i comandi di sincronizzazione, l'attesa dopo endio e la contesa ordinaria. Una lettura lenta sul NAS può avere un'altra origine.
