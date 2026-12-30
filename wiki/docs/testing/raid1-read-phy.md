# Come si distribuiscono le letture del RAID1?

**RAID1-READ-01/02 · Candidata 1.91 · DIAG v2.** **Conserviamo
128 KiB su md0.** Sul file sintetico da 5 GiB, nelle sedici letture
locali delle due serie complete, ha lavorato solo rd0. Con 512 KiB
le letture lunghe guadagnano circa 24 MiB/s nei due ordini, ma dopo
un’interruzione a 16 MiB il disco legge 768 KiB in più rispetto a MD128.
Sul disco via NFS, MD512 riduce le operazioni ma allunga il tempo
del primo MiB e il p99 nei due ordini con un lettore. Con due lettori
il primo MiB resta più lento e il vantaggio di banda cambia segno.
La stabile 1.90 è invariata.

[Indice dei collaudi](index.md) · [Controllo precedente](opt-02-phy.md#quante-operazioni-arrivano-al-7042) ·
[DIAG v2](hr-softirq-01.md) · [Ottimizzazioni residenti](opt-03.md)

## Cosa distingue il confronto?

Sul TS-419P+ il controllo precedente a 128 e 256 KiB aveva dimezzato
le letture completate e gli interrupt del 7042. In tutti i passaggi
aveva letto soltanto rd0. Una richiesta più grande può quindi costare
meno lavoro al sistema anche quando il secondo disco resta inattivo.

Le previsioni [READ-01](https://github.com/LoreXaI/Revival-OS/blob/9c279ea23a8aca876a2f6b2d6824b059c1317ab6/wiki/docs/testing/raid1-read-01.md)
e [READ-02](https://github.com/LoreXaI/Revival-OS/blob/9c279ea23a8aca876a2f6b2d6824b059c1317ab6/wiki/docs/testing/raid1-read-02.md)
derivano dal guest ARM926. Sul Kirkwood, con RX128, softirq originali
e NFSv3 TCP N256, si varia soltanto l’anticipo del volume. I controlli
a 128 KiB precedono i due ordini 128 → 512 → 1.024 e 1.024 → 512 → 128.
La geometria locale prevede letture da 128 KiB sullo stesso tratto di
264 MiB a partire da 1 GiB di un file sintetico da 5 GiB. La verifica
delle pagine residenti riguarda la cache del sistema operativo.
La cache interna dei dischi resta ignota.

## Quali tempi vede il kernel?

Per ogni dose si conservano le statistiche dei membri prima della
lettura, alla fine e dopo il drenaggio. MD e dischi interi servono
a controllare i totali. Le quote si calcolano sui soli settori di
rd0 e rd1. Se uno dei due non completa alcuna lettura nell’intera
finestra isolata e drenata, manca il contributo di quel membro.
Quando entrambi contribuiscono, gli stessi totali sono compatibili
con richieste alternate e con richieste contemporanee.

Il campo 9 di `stat` indica le operazioni in corso all’istante del
campione. Il campo 10 contabilizza l’attività con un tick di 10 ms.
I campi 4 e 11 accumulano tempi di richieste che possono sovrapporsi
anche sullo stesso dispositivo. L’IRQ del 7042 è comune al controller.
Dividere la somma di questi tempi per la durata della lettura darebbe
un’indicazione fuorviante del parallelismo.

Le [sonde della DIAG v2](https://github.com/LoreXaI/Revival-OS/blob/2d720e8f43df65148a85bc1719ab9c9977767f2a/kernel/hr-softirq-01/events.patch)
coprono rete, scheduler, tick e softirq. Il kernel installato non
espone gli eventi di invio e completamento delle richieste a blocchi.
Solo se la distinzione cambia la decisione serve una finestra separata,
con identificativo della richiesta, dispositivo, intervallo di settori,
invio, eventuale riaccodamento e completamento sullo stesso orologio.
Si intersecherebbero le unioni degli intervalli per disco, controllando
copertura, perdite e costo della sonda. Anche questo misurerebbe richieste
in volo, senza rivelare i movimenti delle testine.

Sono disponibili il [metodo e le versioni](evidence/raid1-read-phy/members-v1/METHOD.txt),
il [riduttore](evidence/raid1-read-phy/members-v1/members.py),
i [test sintetici](evidence/raid1-read-phy/members-v1/test_members.py)
e le [impronte](evidence/raid1-read-phy/members-v1/SHA256SUMS.txt).

## Quali controlli precedono la misura?

Il 30 dicembre 2026 la lettura dei metadati dei due membri RAID1 1.0 sul
TS-419P+ ha dato lo stesso esito. **Il registro MD dei blocchi difettosi
(BBL) è assente su entrambi.** Un registro configurato e vuoto costituirebbe
un esito distinto. La mappa delle funzionalità è 0x0, mdadm 4.3 dichiara
esplicitamente l’assenza del registro e gli offset dati sono nulli. Il
kernel riporta `in_sync` e zero byte per `bad_blocks` e
`unacknowledged_bad_blocks`. Queste osservazioni descrivono i metadati
e lo stato esposto dal kernel. La verifica della superficie dei dischi
resta fuori dal loro perimetro.

Il primo riduttore richiedeva la dimensione utilizzata del membro. La
versione installata di mdadm esponeva la dimensione disponibile in settori
e quella dell’array in KiB. Sui dati originali abbiamo verificato che
la prima corrisponde al doppio della seconda, con 256 settori residui
prima del superblocco. La verifica delle due forme evita di classificare
come vuoto un registro mai configurato.

La preparazione fisica ha scritto e riletto integralmente il file da
5 GiB, con dodici estensioni allocate e scritte. Il primo controllo
indipendente ha trovato MD ancora in stato `active`. Abbiamo conservato
l’esclusione di quel controllo. A riposo il riscontro successivo ha
confermato `clean`, lo stesso inode, l’identità del file e la disponibilità
del blocco di custodia. La scrittura e la verifica integrale precedono
il cronometro delle letture.

Nel guest ARM926, con file e dosi ridotti, il custode ha completato i
due controlli a 128 e i sei passaggi nei due ordini. La perdita del
canale, la scadenza del controllo e un errore della verifica durante il
passaggio a 512 KiB hanno riportato l’anticipo a 128 KiB in tutti e tre
i casi. L’esito riguarda il recupero funzionale nel guest.

Vedi [condizioni e limiti](evidence/raid1-read-phy/prep-v1/METHOD.txt),
[estratto e manifesto delle fonti](evidence/raid1-read-phy/prep-v1/observed.json),
[replay con casi negativi](evidence/raid1-read-phy/prep-v1/replay.py)
e [impronte](evidence/raid1-read-phy/prep-v1/SHA256SUMS.txt).

## Quanto migliora la lettura locale?

Il 30 dicembre 2026 le otto letture lunghe hanno usato **soltanto rd0**.
Con MD512 la taglia media su quel membro è passata da circa 128 a
511 KiB. Con MD1024 è salita a 962–972 KiB. Nelle sei prove incrociate
il numero di richieste è sceso di circa il 75% e l’87% rispettivamente.
Abbiamo contato separatamente le letture e gli interrupt del 7042.
I due valori coincidono in ogni riga. L’altro controller ha registrato
zero interrupt nella finestra. Le letture in più su rd0 comprendono
anche eventuali metadati.

| Ordine | MD, KiB | Letture rd0 | IRQ 7042 | KiB oltre 264 MiB | MiB/s | p99, ms | CPU lettore, ms/MiB |
|---|---:|---:|---:|---:|---:|---:|---:|
| A/A 1 | 128 | 2.113 | 2.113 | 128 | 79,41 | 25,14 | 5,02 |
| A/A 2 | 128 | 2.113 | 2.113 | 128 | 98,29 | 12,82 | 4,99 |
| Crescente | 128 | 2.113 | 2.113 | 128 | 75,10 | 28,24 | 5,07 |
| Crescente | 512 | 531 | 531 | 896 | 99,36 | 12,73 | 4,08 |
| Crescente | 1.024 | 283 | 283 | 1.920 | 101,51 | 12,85 | 4,08 |
| Decrescente | 1.024 | 280 | 280 | 1.920 | 102,39 | 14,20 | 4,04 |
| Decrescente | 512 | 531 | 531 | 896 | 102,60 | 16,24 | 4,14 |
| Decrescente | 128 | 2.115 | 2.115 | 140 | 78,48 | 32,96 | 5,21 |

Il confronto usa il riferimento dello stesso ordine. Il margine di
banda derivato dai due controlli identici è 18,88 MiB/s. MD512 guadagna
24,26 e 24,12 MiB/s. MD1024 guadagna 26,41 e 23,90 MiB/s. Anche il p99
dei tempi per MiB dopo il primo cala oltre il margine di 12,32 ms in
entrambi gli ordini. I due riferimenti A/A impiegano 423 e 36 ms
per il primo MiB. Il campione comprende una sola sessione fisica
sullo stesso tratto e non stabilisce un guadagno indipendente dalla zona.

Il tempo CPU del lettore cala in entrambi gli ordini. La metrica
primaria locale, CPU globale per MiB, comprende anche l’osservazione.
La riduzione non supera il margine in entrambi gli ordini per nessuna
variante. Inoltre cambiano i settori letti. Il confronto non dimostra
quindi un risparmio globale a parità di traffico disco. La memoria
disponibile alle istantanee resta almeno 459.728 KiB per queste otto
dosi. I picchi tra le istantanee restano ignoti.

**MD512 è il termine di confronto per il servizio.** Rispetto a MD512,
MD1024 aggiunge 1 MiB di traffico per lettura lunga ed è più veloce
in un solo ordine. I trasferimenti sono stati verificati per lunghezza,
esito e chiusura. Il digest riguarda la rilettura separata dell’intero
file immutato. Nessun digest è stato calcolato sul flusso cronometrato.

## Come evitiamo di ripetere una prova non ammissibile?

La disponibilità di una pubblicazione recente sullo stato dei dischi
non implica che tutti gli attributi siano recenti. Al primo tentativo
A/A il custode si è fermato prima dell'avvio. Al successivo controllo
mirato, la pubblicazione aveva 32 s e gli attributi di entrambi i dischi
618 s. Il controllo spiega un motivo sufficiente di esclusione al momento
della verifica. L’esatta condizione del primo arresto resta sconosciuta.

Per i lotti successivi il banco ha calcolato prima della preparazione
il tempo che restava al più vecchio dei due campioni rispetto al limite
di 300 s. Ha sottratto il tempo già trascorso e riservato l'intera
durata attiva autorizzata. I controlli sul NAS sono rimasti invariati.
Questo ha permesso di utilizzare una finestra breve per i controlli
dell’interruzione senza impegnarla in una prova troppo lunga. I rinnovi
sono avvenuti mediante la telemetria di sistema. Le letture preparatorie
da 4 KiB, su dischi già in rotazione, sono fuori dalle misure.

Il primo tentativo del confronto breve è terminato prima di consegnare
dati. Dopo il rilascio mirato delle pagine del file ne rimanevano
959 su 64.654 residenti. Il custode ha verificato il ritorno a 128 KiB.
Per la nuova finestra, prima di armare il custode, è stata ripetuta
la sola preparazione del file autorizzato. Le 959 pagine sono scese
a zero e una seconda verifica ha confermato zero. Ogni dose mantiene
i propri controlli di cache. Nessuno svuotamento globale.

Nella seconda finestra breve anche la verifica ordinaria ha confermato
zero pagine. Il controllo prima della prima lettura ha restituito
`READBACK_ERROR`, senza distinguere il singolo predicato. Non sono state
eseguite letture cronometrate o variazioni del parametro. Il rientro
a 128 KiB è stato verificato anche da un controllo indipendente.

Il riscontro mirato successivo ha trovato disponibili i blocchi di
custodia, i vincoli di identità e il valore atteso. Tutti e cinque i
contatori delle operazioni in corso erano nulli. Questo riscontro vale
per quell’istante. Per la prova successiva il controllo registra anche
il punto dell’eventuale interruzione, conservando lo stesso ordine e
gli stessi criteri.

## Cosa succede dopo 16 MiB?

Il controllo interrompe la lettura dopo 256 richieste da 64 KiB.
Il bilancio confronta i settori da 512 B letti dai membri a contatori
stabili con i 32.768 settori richiesti. Le due prove identiche con MD128
hanno dato entrambe 192 KiB in più. Il margine di misura è di quattro
settori complessivi, pari a 2 KiB.



Nel lotto breve 04 il primo ordine ha dato 130, 36 e 25 letture su rd0,
zero su rd1 e rispettivamente 192, 960 e 1.984 KiB oltre i dati richiesti.
Il conteggio degli IRQ del 7042 ha coinciso con quello delle letture.
Prima della quarta dose il controllo `ra_lock` ha restituito errore.
La funzione verifica anche le identità dei file di lock. Il messaggio
da solo non identifica un altro processo come causa. Il custode ha
ripristinato MD128 e la verifica indipendente ha confermato il rientro.
Il manifesto conserva le tre osservazioni separate dalla serie appaiata.

Per completare il secondo ordine abbiamo corretto la gestione del
primo lock nella sola verifica che precede la dose. Se il tentativo
immediato restituisce 1 senza diagnostica, il custode aspetta 250 ms
senza detenere i due lock di servizio e riprova una sola volta.
Il secondo lock resta a presa immediata. Seguono le verifiche di
identità, stato, anticipo effettivo e assenza di I/O pendente.
Il tentativo di proteggere l’attesa con `timeout` è stato scartato
prima del banco. Su PC con BusyBox 1.37.0 il processo di sorveglianza
poteva tenere aperto il descrittore dopo l’uscita di `flock`, impedendo
una nuova acquisizione immediata. Questo riscontro riguarda la
correzione scartata. La causa del rifiuto del lotto 04 rimane aperta.

Il lotto 05 ha completato sei letture a cache del file vuota. La tabella
usa gli stessi due controlli MD128 del lotto A/A e riporta il conteggio
a contatori stabili. In ogni riga gli IRQ 7042 coincidono con le letture
su rd0. I settori di md0 coincidono con quelli di rd0, senza letture su
rd1, scritture o settori aggiunti dopo il campione di fine dose.

| Ordine | MD, KiB | Letture rd0 | Settori rd0 | KiB oltre 16 MiB | Pagine finali da 4 KiB |
|---|---:|---:|---:|---:|---:|
| A/A 1 e 2 | 128 | 130 | 33.152 | 192 | 4.144 |
| Crescente | 128 | 130 | 33.152 | 192 | 4.144 |
| Crescente | 512 | 36 | 34.688 | 960 | 4.336 |
| Crescente | 1.024 | 29 | 36.736 | 1.984 | 4.592 |
| Decrescente | 1.024 | 38 | 36.736 | 1.984 | 4.592 |
| Decrescente | 512 | 36 | 34.688 | 960 | 4.336 |
| Decrescente | 128 | 130 | 33.152 | 192 | 4.144 |

Tra la chiusura e la conferma di quiete sono trascorsi 1,53–1,73 s,
compresa la verifica di stabilità di un secondo. La memoria disponibile
minima campionata è 447.192 KiB. La prima lettura MD512 ha registrato
un intervallo di 440,22 ms per un MiB. Il massimo nel verso opposto è
23,82 ms. La durata dell’episodio isolato non determina il verdetto.

## Quale anticipo resta nella candidata?

**MD128 resta il valore globale.** Il criterio fissato prima del
confronto esclude un aumento se l’eccesso dopo l’interruzione cresce
oltre il margine in entrambi gli ordini. MD512 aggiunge 768 KiB e
MD1024 aggiunge 1.792 KiB rispetto a MD128, con margine di 2 KiB.
Le medesime differenze si osservano nella residenza finale del file.
Il vantaggio di MD512 sui trasferimenti lunghi rimane un obiettivo
per la crescita selettiva per file. Il costo dopo la chiusura resta
il vincolo da rispettare.

La prova NFS precedente in RAM ha verificato il trasporto. Le misure
seguenti includono ext4 e i dischi. DIAG v2 rimane installata. La composizione
ordinaria con LCD a eventi e supervisore nativo attende la sua qualifica.

## Quanto costa davvero anticipare a 512 KiB?

**I 2 KiB sono il margine per distinguere un cambiamento nei settori.**
Il costo operativo dipende dalla quantità di dati effettivamente
consumata, dal lavoro risparmiato e dall’effetto sugli altri lettori.
Nella tabella, ogni differenza è MD512 meno MD128 nello stesso ordine.
I due valori di ogni riga corrispondono all’ordine crescente e decrescente.

| Differenza | Lettura di 264 MiB | Chiusura a 16 MiB |
|---|---:|---:|
| Traffico aggiuntivo | 768 / 756 KiB | 768 / 768 KiB |
| Rispetto ai byte utili | 0,284 / 0,280% | 4,688 / 4,688% |
| Letture dei membri | −1.582 / −1.584 | −94 / −94 |
| Interrupt 7042 | −1.582 / −1.584 | −94 / −94 |
| CPU del lettore | −260,48 / −282,24 ms | −16,52 / −20,90 ms |
| Tempo di consegna | −858,34 / −790,68 ms | +437,98 / +20,44 ms |

Nelle letture lunghe la CPU globale occupata scende di 5,11 e 6,82 ms/MiB.
Solo il secondo scarto supera il margine di 6,76 ms/MiB. Nelle brevi
entrambi gli scarti restano entro l’incertezza della finestra che
include i controlli. La CPU del lettore fa parte del costo globale.
Sommare le due riduzioni conterebbe due volte parte del lavoro.

Il trasferimento breve risparmia richieste anche quando carica pagine
poi inutilizzate. Il picco isolato da 440 ms spiega gran parte del
primo scarto di durata. Queste prove non quantificano il tempo meccanico
del traffico aggiuntivo, il consumo energetico o l’effetto netto sul
carico di un utente. Per questo **MD512 è il riferimento competitivo**
del confronto NFS e MD128 resta la base ordinaria.

## Il vantaggio locale arriva al client NFS?

**Con un lettore il risultato si inverte.** NFSv3 TCP N256 consegna
264 MiB verificati per apertura. Ogni lettura inizia a 1 GiB sul file
da 5 GiB. La tabella riporta il tempo del primo MiB e il p99 degli
altri 263 intervalli. Le operazioni dei membri e gli interrupt del 7042
hanno lo stesso valore numerico in ciascuna finestra.

| Fase | MD KiB | MiB/s | Primo MiB, ms | p99, ms | Letture membri | KiB in più sui membri |
|---|---:|---:|---:|---:|---:|---:|
| A/A 1 | 128 | 68,16 | 15,29 | 30,70 | 2.116 | 320 |
| A/A 2 | 128 | 76,82 | 15,73 | 23,75 | 2.115 | 320 |
| Andata | 128 | 67,42 | 16,28 | 31,16 | 2.116 | 320 |
| Andata | 512 | 57,74 | 19,37 | 232,61 | 534 | 832 |
| Ritorno | 512 | 61,19 | 21,28 | 43,53 | 532 | 960 |
| Ritorno | 128 | 66,83 | 16,41 | 32,66 | 2.115 | 320 |

Il calo di banda supera lo scarto A/A di 8,66 MiB/s solo all’andata.
Il ritardo del primo MiB e il p99 superano i rispettivi margini
di 0,44 e 6,96 ms in entrambi gli ordini. La variazione di CPU globale
cambia segno e rientra nell’incertezza della finestra estesa. I risparmi
di circa 1.580 richieste e altrettanti interrupt per dose sono reali,
ma non bastano a prevedere la continuità lato client.

Nel primo controllo rd0 e rd1 hanno letto rispettivamente 338.816 e
202.496 settori da 512 B. I contatori non provano sovrapposizione
temporale. Nel secondo controllo e nei quattro confronti legge solo rd0.
Ogni apertura mostra due FSINFO, 2.113 READ senza ripetizioni RPC e
128 KiB in più per il server rispetto ai byte consegnati. La cache
file di NFSD inizialmente vuota, un’allocazione e 2.112 accessi riusciti
in cache sono compatibili con una nuova apertura e il successivo riuso.
Rimane ignoto lo stato interno di anticipo della singola apertura.

## Come risponde un secondo lettore?

Con MD128 abbiamo due riferimenti separati dai precedenti. Il client
apre il file da 1 MiB su un inode diverso. La lettura parte quando il
flusso principale ha ricevuto 16 MiB. Dopo 32 MiB parte l’elenco della
directory. Entrambe le operazioni ricadono nel trasferimento principale.

| Controllo | Flusso principale, MiB/s | p99, ms | Lettore breve, ms | Elenco, ms | Settori rd0 | Settori rd1 |
|---|---:|---:|---:|---:|---:|---:|
| A/A 1 | 65,78 | 229,46 | 442,94 | 8,96 | 541.568 | 1.792 |
| A/A 2 | 73,36 | 22,32 | 419,05 | 5,37 | 541.312 | 2.048 |
| Andata 128 | 59,46 | 50,39 | 25,10 | 4,18 | 335.360 | 208.000 |
| Andata 512 | 52,14 | 227,26 | 29,97 | 3,06 | 37.760 | 506.880 |
| Ritorno 512 | 65,45 | 27,95 | 23,81 | 4,00 | 542.592 | 2.048 |
| Ritorno 128 | 59,65 | 230,20 | 1.641,08 | 5,18 | 434.944 | 108.416 |

Il tempo del lettore breve differisce di 23,89 ms fra controlli e quello
dell’elenco di 3,58 ms. La forte dispersione del p99 del flusso principale
richiede un margine di 207,14 ms. La cache file inizialmente vuota mostra
due allocazioni e 2.119 accessi riusciti su 2.121 READ in entrambe le
prove. I totali non identificano quale file abbia letto ciascun disco.

**Cosa cambia con due lettori?** Per MD512 rispetto al controllo adiacente
il primo MiB richiede 3,80 e 1,19 ms in più. La mediana dei successivi
intervalli cresce di 1,85 e 1,53 ms. La banda cambia di −7,31 e +5,81 MiB/s,
entro la differenza di 7,58 MiB/s dei due controlli. Anche gli scarti
del p99 rimangono entro la dispersione iniziale. I tempi dell’elenco
migliorano di 1,12 e 1,18 ms, entro il margine di 3,58 ms. Il singolo
ritardo di 1,64 s del secondo lettore a MD128 merita attenzione. L’altro
ordine ha uno scarto di appena 4,86 ms a favore di MD128. Queste quattro
letture non bastano per attribuire quel ritardo alla finestra di anticipo.

| Ordine e KiB | Letture membri | IRQ 7042 | KiB oltre 265 MiB | CPU globale ms/MiB | RetransSegs |
|---|---:|---:|---:|---:|---:|
| Andata 128 | 2.125 | 2.125 | 320 | 19,55 | 953 |
| Andata 512 | 536 | 536 | 960 | 18,52 | 1.131 |
| Ritorno 512 | 536 | 536 | 960 | 15,87 | 934 |
| Ritorno 128 | 2.124 | 2.124 | 320 | 19,47 | 1.450 |

MD512 risparmia circa tre richieste su quattro al costo di 640 KiB
aggiuntivi osservati sui membri, inclusi eventuali metadati. I 2 KiB
del margine strumentale distinguono il traffico aggiuntivo. La riduzione
della CPU globale per MiB del flusso principale resta entro l’incertezza
della finestra estesa, che comprende anche i controlli. Le ritrasmissioni
TCP dell’intero NAS cambiano segno fra gli ordini. Non si osservano
ripetizioni RPC nelle letture NFS dei montaggi privati. Il risparmio di
interrupt si ripete, ma il servizio non migliora in modo ripetibile.
Conserviamo MD128 e usiamo MD512 come riferimento per GROW512.

Dopo le quattro letture B ha verificato la chiusura dei montaggi,
il ritorno a 128 KiB e il ritiro dei due file sintetici con controlli
distinti. La custodia si basa su registri e blocchi in RAM che si perdono
al riavvio. Il nuovo confronto richiede file identificati sul nuovo avvio
e controlli A/A propri. Le serie dei due kernel restano separate.

Prima del riferimento valido abbiamo escluso quattro sessioni. La prima
si è fermata prima dell’allocazione in RAM. La seconda e la terza hanno
completato una sola lettura ciascuna e si sono fermate rispettivamente
al controllo del valore e alla preparazione del secondo client.
La quarta si è fermata prima del primo trasferimento sul controllo dei
blocchi. Il programma di prova ora attende una sola volta in caso di
contesa riconosciuta, senza trattenere i due blocchi. Poi ripete
l’acquisizione e i controlli prima della misura. Il confronto non usa
le letture parziali. Nessun cambiamento del firmware per queste prove.

Per riprodurre le dodici letture NFS vedi il
[metodo](evidence/raid1-read-phy/nfs-v1/METHOD.txt),
la [tabella per lettura](evidence/raid1-read-phy/nfs-v1/doses.tsv),
i dati [singoli](evidence/raid1-read-phy/nfs-v1/single.json)
e [concorrenti](evidence/raid1-read-phy/nfs-v1/tandem.json),
il [manifesto](evidence/raid1-read-phy/nfs-v1/manifest.json),
il [replay](evidence/raid1-read-phy/nfs-v1/replay.py),
l’[esportazione](evidence/raid1-read-phy/nfs-v1/export.py) e le
[impronte](evidence/raid1-read-phy/nfs-v1/SHA256SUMS.txt).

## Quando avrebbe senso crescere per file?

Un’analisi successiva delle stesse letture lunghe separa il tempo dopo
i primi 16 MiB. Con MD512 fisso i restanti 248 MiB impiegano 435 e
731 ms in meno rispetto a MD128, con uno scarto fra controlli di 252 ms.
Spostando il taglio a 32 MiB i vantaggi residui diventano 259 e 630 ms.
Sono due viste dello stesso trasferimento. La cache si era già formata
con il rispettivo anticipo fisso. Non conosciamo il tempo che avrebbe
richiesto un cambio di finestra a lettura avviata.

Per una qualifica separata proponiamo come primo punto **16 MiB di
progressione fra marcatori consecutivi attesi sulla stessa apertura**.
Questo preserva il controllo breve e lascia gran parte del flusso lungo
da accelerare. Un salto interrompe la sequenza. La distanza si misura
dal primo marcatore valido, indipendentemente dall’offset assoluto del
file. Il marcatore attesta un accesso, senza dimostrare il consumo di
ogni byte intermedio. Con NFSD occorre anche verificare che si ottengano
concessioni effettive e che l’apertura non sia riutilizzata impropriamente.

La [variante TX-RA verificata da C](https://github.com/LoreXaI/Revival-OS/blob/258e5d8422b94901dc077da18a8e95a4d0bef497/tools/kirkwood-sim/diagv3/ra/README.md)
con impronta di composizione `9ed16e98` concede soltanto 1.024 KiB
partendo da MD128. Il [percorso di crescita](https://github.com/LoreXaI/Revival-OS/blob/258e5d8422b94901dc077da18a8e95a4d0bef497/tools/kirkwood-sim/diagv3/ra/ra.patch)
richiede un file di almeno 32 MiB e richieste interne fino a 32 pagine.

La [variante separata GROW512](https://github.com/LoreXaI/Revival-OS/blob/4375b8206a488d9dcd664ae8567a089a6b4fb52a/wiki/docs/testing/diag-v3.md)
(`bc4eb77a`, modalità 3) mantiene MD128 e concede 128 pagine da 4 KiB
alla volta, con coda da 32 pagine. Abbiamo ricontrollato l’immagine,
il ritorno H3 identico e i [tre avvii ARM926](https://github.com/LoreXaI/Revival-OS/blob/4375b8206a488d9dcd664ae8567a089a6b4fb52a/wiki/docs/testing/evidence/diag-v3/grow512/guest.json).
Con 160 pagine residue il contatore aumenta di uno. Con 159 resta fermo.

| Percorso simulato | Concessioni a 16 MiB | A 36 MiB | Primo marcatore con concessione |
|---|---:|---:|---:|
| Locale | 0 | 40 | pagina 4.128, 16,125 MiB |
| NFSv3 TCP N256 | 0 | 22 | pagina 6.528, 25,5 MiB |

I 16 MiB sono un requisito di sequenzialità. L’attivazione effettiva
dipende dai marcatori osservati. Per attribuire un effetto sul NAS
servono la prima concessione, il numero di concessioni, gli accessi ai
marcatori e le interruzioni della sequenza. Una lettura senza concessioni
documenta solo il percorso di base. La prova fisica su DIAG v2 conserva
le finestre fisse e resta separata da questa variante.

Vedi il [bilancio per ordine](evidence/raid1-read-phy/local-v1/cost.json)
e il [calcolo dalle letture originali](evidence/raid1-read-phy/local-v1/cost.py).

## Come riprodurre i risultati?

Vedi [condizioni, unità e comandi](evidence/raid1-read-phy/local-v1/METHOD.txt),
[tabella per dose](evidence/raid1-read-phy/local-v1/doses.tsv),
[letture locali](evidence/raid1-read-phy/local-v1/local.json),
[interruzioni](evidence/raid1-read-phy/local-v1/stop16x64.json),
[manifesto dei lotti ed esclusioni](evidence/raid1-read-phy/local-v1/manifest.json),
[riduttore con test negativi](evidence/raid1-read-phy/local-v1/replay.py)
e [impronte](evidence/raid1-read-phy/local-v1/SHA256SUMS.txt).

## Come coordinare il ritorno ordinario?

La [correzione RAID1-BBL-01](https://github.com/LoreXaI/Revival-OS/blob/6c6458aff1f6f43839f5ce0285a31bc949374076/wiki/docs/testing/raid1-bbl-01.md)
resta in qualifica separata. Dopo RAID1-READ e le diagnostiche selezionate,
il rientro ordinario H3 usa la composizione definitiva. Ogni ulteriore
intervento promosso conserva una verifica distinta. G13 resta obbligatoria
sulla composizione risultante, con guasti limitati ai dischi sintetici.
Sul QNAP si verifica la compatibilità con i membri privi di registro BBL,
senza modificare i metadati. Prima di firmare le coppie per il dispositivo,
confrontare la p1 di ripristino con la p1 riletta sul NAS. La base usata
per costruire il pacchetto può differire dalla p1 installata.
