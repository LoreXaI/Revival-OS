# Quanta parte del GET CTR resta da spiegare?

**Nel GET migliore il tempo eccedente la trasformazione isolata è 16,607 ms/MiB. Il residuo di circa 7,8 compare soltanto dopo aver sottratto una sovrapposizione ideale.** L'eccedenza di CPU del worker è 9,221 ms/MiB. Nessuna delle due differenze identifica il costo del TCP o del VFS.

Riduzione offline di C, Metodo Revival 1.1. Dati fisici TS-419P+ 512 MiB, origine OPT-01 su p1 2e6dee83 (1.91 LDMIA-U, a8ee03e), confronto RAM in listener separato prima della nuova composizione. GE0, 49 MiB, SMB cifrato, sei READ da 8 MiB e una da 1 MiB, QD1. Il nome CTR identifica la variante di preparazione S1. Le prove isolate S1V1 usano 49 trasformazioni da 1 MiB. Stesso ordine indica posizione nella terna di ciascun lotto, senza simultaneità fra lotti. Nessuna prova sulla nuova immagine, modifica del firmware o proposta di integrazione. La decisione OPT-01 resta invariata.

## Due contabilità che si incrociano

Tutti i tempi della tabella sono in ms per MiB utile. Il massimo sovrapponibile è un'ipotesi a domanda anticipata di S1-PIPE. A QD1 il payload N è già arrivato quando viene chiesto N+1. La colonna del modello usa lo stesso ordine della prova isolata, senza arrotondare le velocità.

| Ordine e profilo | GET | TX isolato | Differenza | CPU worker | CPU TX | Differenza CPU | Massimo sovrapponibile nel modello | Residuo modello |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 REF | 86,280 | 62,529 | 23,751 | 35,918 | 27,468 | 8,450 | 9,366 | 14,385 |
| 1 CTR | 80,405 | 58,659 | 21,746 | 33,878 | 24,126 | 9,752 | 9,910 | 11,836 |
| 1 U8 | 80,946 | 58,379 | 22,567 | 34,286 | 23,619 | 10,667 | 13,795 | 8,773 |
| 2 U8 | 76,717 | 57,445 | 19,271 | 34,490 | 23,665 | 10,825 | 8,795 | 10,476 |
| 2 CTR | 75,343 | 58,736 | 16,607 | 33,469 | 24,248 | 9,221 | 8,826 | 7,781 |
| 2 REF | 85,125 | 62,508 | 22,617 | 37,143 | 27,645 | 9,498 | 9,200 | 13,416 |

Le differenze usano i valori non arrotondati. Nel primo ordine il NAS conta 89, 452 e 499 ritrasmissioni. Nel secondo ne conta zero, con una ritrasmissione lato PC per U8. La prima U8 ha un transito di 300,84 ms nella quarta READ, che gonfia il massimo ipotetico. Nessuna attribuzione di un contatore aggregato a quella READ.

### Perché 7,88 è sensibile al riferimento

- Per la seconda CTR la somma delle fasi misurate chiude 3,691818074 s. Prima dell'header 63,754, transito 9,477, ricezione residua 1,644, altre fasi circa 0,469 ms/MiB. Restano 11,590 fuori dal tratto precedente all'header. Quel tratto include richieste, letture, preparazione, trasformazione e attese.
- S1-PIPE concede a ogni transito, escluso l'ultimo, al massimo la durata della successiva trasformazione, scalata dai tempi isolati medi. Si ipotizzano disponibilità immediata e nessun costo per alimentare TCP. Si sottraggono così 8,826 al GET per scendere a 66,517 ms/MiB (15,034 MiB/s). Il transito del proxy può comprendere costi locali del PC. Non è il tempo autonomo del MAC.
- Su questa stessa base, sottraendo 58,659 del primo TX si ottiene 7,858. Con la media dei due TX si ottiene 7,820 e col secondo 7,781. In quest'ultimo caso il residuo si ricostruisce da 5,017 di differenza prima dell'header, 0,651 di transito non occultato e 2,113 di ricezione e altri intervalli. Nessuna fase singola di 7,781 ms è stata osservata.
- Senza sovrapposizione ipotetica, 16,607 = 9,221 di differenza CPU + 7,385 di differenza fra i due residui tempo meno CPU. Quest'ultimo termine comprende anche diversi confini di misura e scheduling. Non misura direttamente le attese. Il modello ideale nasconde 1,441 ms/MiB in più di questo secondo termine. Se i costi rimanessero fissi, richiederebbe di sovrapporre lavoro conteggiato nella CPU o di cambiare l'organizzazione del lavoro. Non si può interpretarlo come sola rimozione di attesa mantenendo tutte le altre durate seriali.

## Cosa sappiamo della CPU

Delta dei contatori del worker, 10 ms a tick su 49 MiB. CTR rispetto a REF risparmia 9 e 11 tick utente e 1 e 7 a sistema. U8 rispetto a CTR risparmia 4 e 8 utente, ma aggiunge 6 e 13 a sistema. Il secondo confronto avviene senza ritrasmissioni NAS. Il segno è interessante, ma la contabilità per categoria a 100 Hz e due soli ordini non individuano la causa. Il limite di troncamento dei due contatori è inferiore a 0,4082 ms/MiB per singola sessione, senza includere la variabilità né i margini temporali.

Nella seconda CTR le due letture del worker abbracciano circa 3,699 s contro 3,692 s per il GET. I 17 tick softirq globali equivalgono a 3,469 ms/MiB su una finestra di 5,95 s che inizia circa 335 ms prima e finisce oltre 1,91 s dopo. La CPU globale comprende anche il lavoro del worker. Il dato non va sommato al worker o ai tick di altre finestre. L'intervallo globale comprende osservatori, servizi e attività diverse da TCP. Non si sottrae il tempo di processo isolato dalla CPU di sistema del worker per stimare il kernel.

### Riscontri Ethernet e copie

| TCP RAM 84a, 256 MiB | MiB/s | Durata ms/MiB | Processo ms/MiB | Globale ms/MiB | Softirq compresi |
|---|---:|---:|---:|---:|---:|
| TX GE0 | 112,148 | 8,917 | 2,134 | 7,031 | 3,906 |
| TX GE1 | 112,319 | 8,903 | 1,585 | 5,234 | 3,828 |
| RX GE0 | 71,586 | 13,969 | 12,566 | 13,984 | 5,313 |
| RX GE1 | 63,064 | 15,857 | 12,840 | 15,859 | 5,508 |

Quasi uguale durata TX sulle due porte con 1,797 ms/MiB di differenza CPU globale. Il tempo di serializzazione ideale del solo payload Gigabit è 8,389 ms/MiB. Anche a parità di volume, lo stesso intervallo può contenere lavoro del core e avanzamento di rete. Sui doppi 152,898 TX e 69,557 RX, senza sommare finestre CPU sovrapposte. Le differenze di peer, rete e porta non sono isolate. In RX GE0, sommare 12,566 di processo e 5,313 di softirq supererebbe perfino i 13,984 globali. Le contabilità non sono componenti disgiunte.

- BUS-01. Le tre copie da 512 MiB danno mediane 2,108 CPU e 2,145 trascorsi per MiB, 466,113 MiB/s. La prima vale 2,797 punti di CPU alla banda del secondo CTR se trasferibile. Il controllo libc MEM-02 a 4096 B allineati vale 0,510–0,511 in riuso e 2,048–2,071 su area estesa. Non sono misure di copy_to_user o copy_from_user.
- S1 Direct ha già eliminato parte della raccolta. I 2,144 ms CPU/MiB sono una proiezione storica appaiata di sei mediane per 8 MiB e un caso per 1 MiB. Il beneficio non si riapplica al residuo. La variante di disposizione alternativa fornisce 2,690. Sulla vecchia Direct la mediana da 8 MiB rispetto all'unico MiB terminale suggerisce una variazione di −0,787 CPU e −0,333 trascorsi per MiB normalizzata a 49 MiB. È solo sensibilità storica, non una correzione per CTR.
- F6 Direct120, modello per risposte riuscite. Passando da 49×1 a 6×8 + 1 MiB le operazioni CBC+ECB scendono da 882 a 846, i byte di raccolta da 6.017.984 a 859.712, quelli azzerati da 6.022.688 a 860.384 e quelli copiati in AF_ALG da 102.772.208 a 102.762.128. Le copie interne sono già entro TX. La geometria del servizio differisce anche se i byte utili non cambiano. Gli IRQ CESA del servizio riguardano una finestra più ampia.
- Gli 8 MiB cifrati non usano sendfile nel percorso esaminato. In Samba 4.22.11 smb2_read.c 357–366, 552–607 e 682 si distinguono AIO, ripiego di lettura e passaggio di proprietà con talloc_steal. Quest'ultimo non dimostra una copia né un azzeramento integrale. L'eventuale lettura tmpfs passa per copy_page_to_iter in Linux 6.12.119 mm/shmem.c 3264–3273. smb2_server.c 4904–4910 usa sendmsg senza MSG_ZEROCOPY. net/ipv4/tcp.c 1222 contiene la copia verso pagine dello SKB. Gli invii parziali avanzano i vettori e non implicano di ricopiare il prefisso. Senza eventi interni non si contano qui le chiamate effettive.
- Come confronto dimensionale, 2,134 di processo TCP più 2,108 di una copia ipotetica VFS valgono 4,242 ms/MiB. Il processo TCP storico comprende già il suo passaggio verso il socket. Aggiungere una seconda copia in uscita a quel valore rischia di contarla due volte. I 4,242 non sono lavoro dimostrato né un minimo garantito. Nessuno dei due percorsi è misurato separatamente nello stesso GET.

**Decisione.** Primo discriminante futuro, solo se si riaprirà il tema, confrontare TX con identiche sei risposte da 8 MiB e coda da 1 MiB e attribuire CPU di lettura, trasformazione e invii sullo stesso worker. Conservare separatamente byte effettivi e parziali, softirq e completamenti, con controllo di disturbo. Prima di ipotizzare una patch comune ai servizi verificare chi utilizza davvero quel percorso. Nessuna prova o nuova campagna avviata.

## Riproduzione

Python 3.10+ standard. Dalla directory del rapporto eseguire `sha256sum -c SHA256SUMS`, `python3 -B replay.py | cmp - result.json` e `python3 -B -m unittest`. inputs.json include le proiezioni numeriche e le impronte delle sorgenti. extract.py richiede il deposito privato originale in out, R impostato alla radice del progetto e il simulatore e6eb483. Verifica gli input storici contro c18f8df, riusa review84.physical, mem02.cost.unpack e ram.evidence.reduce. Rilegge i contatori TCP e globali con i manifesti di B e riproduce il modello S1-PIPE. Le prime tre verifiche sono autonome. Riferimento main locale 55dcc629, Metodo 1.1. Il ramo sperimentale pubblica gli estratti e i riduttori. Restano privati gli archivi completi. Nessuna nuova misura o modifica ai replay storici.
