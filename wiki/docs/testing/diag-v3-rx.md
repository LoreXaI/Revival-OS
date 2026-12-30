# DIAG-V3-RX · Conviene cedere le pagine di una WRITE?

**Su tmpfs nuovo il guest ha copiato solo i 37 byte finali nel secondo passaggio.**
Su riscrittura completa non è stata ceduta alcuna pagina. Portare a revisione
il confronto REF, allineamento e cessione su tmpfs. Nessuna promozione o
autorizzazione di installazione. Il costo sulla CPU del NAS resta da misurare.

Revival OS 1.91 sperimentale, Kirkwood 88F6282, Linux 6.12.119 H3.
Base candidata `1fb35a12`, aggiornamento documentale `2e8c41d`.
[Metodo 1.1](https://github.com/LoreXaI/Revival-OS/blob/cde24dfb2c6046bbd2210ba141eaf0aff283e4ce/wiki/docs/testing/metodo-laboratorio.md).
[Codice e replica](https://github.com/LoreXaI/Revival-OS/tree/08b48232634e6bf36dd48619dfdaa4d9fb53154a/tools/diag-v3-rx)
e [simulatore](https://github.com/LoreXaI/Revival-OS/blob/ed5657d4cabb05bca1d1e76bd13b06fa9e379d13/wiki/docs/testing/diag-v3.md).
Il kernel non incorpora guard TX, crescita selettiva o modifiche al MAC.
BBL resta separata in attesa di integrazione. Nessun cambiamento alla stabile.

## Qual è la coppia verificata?

Due compilazioni incrementali ARM in directory indipendenti dalla stessa base
H3. Configurazione e oggetto Ethernet invariati, RX128/TX512, RX250/TX0,
crediti 64 e quanti 16, tick 100 Hz, SATA-01B e LDMIA-U.
I due kit coincidono sui dieci file. La [ricevuta](evidence/diag-v3-rx/v1/receipt.json)
riporta le impronte intere e i margini. La prova copre 50 moduli
confrontati e 49 catalogati in p1. Cambiano SUNRPC e NFSD. I moduli
del soccorso sono distinti. Verificare che non siano residenti quelli NFS
prima del passaggio a p1. Il percorso a secco risolve le dipendenze in
entrambi i versi. Controllati CRC, prefissi, e2fsck e 19 negativi.

| Coppia | Kit o kernel | Note | p1 |
|---|---|---|---|
| RX | a3136448, andata 40f183e8 | f3f7358b | c95d20df |
| H3 con OPT-03 | ec53dde3 | ae6beb31 | 15f48fd4 |

RootFS1 217a0435, spazio residuo del prefisso 168.716 B. La p1 RX è
derivata da OPT-03 con LCD-EVENT, supervisore C, N256, CTR e MC-14.
La sola sostituzione del kernel lascerebbe moduli NFS errati.
Nessuna transizione diretta ammessa da TX-RA senza nuovi controlli su
origine, installati, soccorso, writer e ritorno. Rientro ordinario autonomo
da concordare con A e B se nel frattempo cambia la candidata.

## Come funziona il controllo?

Il file di controllo privato richiede privilegi, apertura esclusiva e un
descrittore di sola lettura su tmpfs. Il programma ARM richiede zero
thread NFSD, respinge doppia apertura, modi 24 e 25 e descrittori
incompatibili. Parte in REF. Il modo 20 riconosce una forma di WRITE
NFSv3 TCP AUTH_SYS, separa il prefisso e mantiene la decodifica ordinaria.
Il filtro riguarda tutto il ricevitore RPC armato. Isolare i client.
Il modo 23 aggiunge la cessione sul solo inode vincolato. Chiudendo il
controllore si bloccano nuove offerte e si attendono quelle registrate.
I frammenti avviati mantengono la propria geometria. Il rilascio del
controllo da solo non certifica la fine delle RPC.

L’offerta dura per la scrittura sincrona di quel task, file e iteratore.
Solo su assenza nella ricerca nativa shmem si prova un donatore privato,
lineare, intero, allineato e non mappato. Si prende un riferimento,
si svuota lo slot RPC e si mantiene la sorgente durante il tentativo.
Solo l’identità del folio restituito permette di avanzare senza copia.
Restano flush, write_end e reintegro ordinario al giro successivo.
La verifica vale per questa configurazione e per shmem. Un filesystem
con write_end corto richiede un’altra dimostrazione di proprietà.
La [distinta ARM](evidence/diag-v3-rx/v1/arm.txt) identifica il controllore
e il disassemblato privato. NFSD chiama registrazione, vfs_iter_write
e ritiro. Nel kernel generic_perform_write è a c007c02c e __memcpy
a c03290e0 con PLD. Anche in REF restano verifiche compilate.

## Quanto lavoro viene evitato?

[Otto avvii ARM926](evidence/diag-v3-rx/v1/guest.json), loopback,
due worker, 16 MiB più 37 B, N256, fsync e chiusura inclusi. Controllo
del contenuto fuori misura da server e client. Ordine 0/20/23/23/20/0.
Conteggi da avvii strumentati separati, tempi in ms dal guest ordinario.

| Profilo | Tratti e byte della seconda copia iniziale | Prima scrittura | Riscrittura |
|---|---|---|---|
| 0 | 8.193 e 16.777.253 | 461,49 / 440,55 | 341,36 / 333,71 |
| 20 | 4.097 e 16.777.253 | 426,02 / 418,45 | 333,52 / 339,54 |
| 23 | 1 e 37 | 408,35 / 384,84 | 340,66 / 340,18 |

Il 23 rispetto al 20 risparmia il 4,15% e l’8,03% sul primo invio.
La penalità sulle riscritture è 2,14% e 0,19%. Ordini insufficienti
per stimare una distribuzione. Il tempo include anche il client emulato.
Le scritture corte residue restano nel percorso ordinario. La copia TCP
rimane. Prefissi di 112 e 128 B rilevati nei guest. Il replay host della
patch di separazione ha superato 425 casi e 278.528 controlli del filtro
con sanitizzatori. Non costituisce una prova di disconnessione reale.

Nel JSON stats segue eleggibili, adottate, residenti, errori, slot
inidonei. I vettori tcp e second riportano chiamate, segmenti, byte,
pagine intere, piccoli, allineamenti 4/8/32, inizio pagina sorgente
e destinazione. rpc_slots include anche il fabbisogno ordinario.
I tick sono delta di proc stat. Non sommarli ai tempi di parete.

* Con una pagina presente ogni 64 sono rimaste 4.032 adozioni. Fermarsi
  al primo hit di ogni RPC le avrebbe perse tutte.
* Su ENOSPC il prefisso di 32 pagine è integro, con due errori registrati.
  Provati reset, disallineamento, due scrittori su regioni distinte,
  file estraneo, lettore, troncamento e rimozione.
* Alla morte del controllore durante il trasferimento il conteggio si è
  arrestato a 2.944. Dati integri anche nel successivo REF.
  Non è dimostrato che il segnale sia caduto dentro il lock.
* Restano aperti esaurimento reale dell’allocatore, pressione prolungata,
  sovrascritture concorrenti sovrapposte
  e costo inattivo sul silicio. Nessuna deduzione di assenza di perdite
  di memoria a lungo termine.

## Quali profili restano separati?

[ext4](evidence/diag-v3-rx/v1/ext4.json) rimane confinata al guest.
Confronto 20 e 25 su RAID1 sintetico, arresto di QEMU dopo fsync più
262.161 B senza fsync. In entrambi i riavvii il journal ha ripristinato
16.777.253 B confermati. I dati della coda non erano garantiti.
Verificati separatamente i membri prima del resync. Il solo replay host
ha lasciato conteggi obsoleti, assenti al reboot del kernel. Rimangono
necessari isolamento del volume, EIO differiti, prove degradate e
rollback del donatore sulla composizione finale dopo ENOSPC.

[DMA](evidence/diag-v3-rx/v1/dma.json) resta separata. Il vecchio SKB
estendibile dopo sync parziale resta escluso. CB128 copia su uno SKB
indipendente, conserva il mapping originale e risincronizza tutta l’area
per il dispositivo. FULL e PREFIX differiscono solo sul lato CPU.
29.907 descrittori per variante e 14.061 prove ARM per helper.
Servono ancora MAC reale, barriere, reset, link, MTU e costo in contesa.
Nessuna immagine di questo lotto abilita CB128.

## Quale prova proporre a B?

A rivede la coppia e verifica ripristino, pin interi e controlli negativi.
B solo al banco. Prima dell’ammissione completare le prove di errore
residue e verificare la sequenza di soccorso. Nessuna installazione
automatica. Salvare il riferimento H3 e verificare dopo il boot note,
moduli caricati, p1, servizi e profilo zero. Confrontare H3 e zero
prima di attribuire qualsiasi costo ai modi attivi.

Riutilizzare [GE0](asym-01-phy.md), [NFS su RAM](hr-softirq-01.md)
e [OPT-03](opt-03.md). I 66,39 MiB/s con fsync su 64 MiB più 37 B
riguardano una riscrittura. Il divario con TCP COPY non stima il guadagno.
Usare due worker su tmpfs dedicata e file nuovo, riscrivere lo stesso
inode, poi drenare, smontare il client, fermare NFSD, disarmare e
ricontrollare zero. Rispettare il limite del controllore di 120 secondi.
A/A poi ordine del guest, con dose identica, verifica separata, stato
coerente e nessuna sovrapposizione con altre qualifiche.

Acquisire tempi per MiB e fsync, CPU globale e processi, IRQ, softirq,
NAPI se disponibile, MAC, DSACK, TLP, RTO, memoria, fault e contatori
NFSD. Separare le sonde dalle prove di servizio. Rifiutare anomalie,
mancato rientro e dati divergenti. Richiedere in entrambi gli ordini
un guadagno di CPU o servizio superiore alla dispersione A/A senza
regressioni oltre la stessa dispersione su banda, riscrittura o p99
del secondo servizio. Nessuna promozione da QEMU. Ripristinare la coppia
ordinaria e verificare moduli, storage e servizi. Non attendere RX
per chiudere una precedente finestra.

[Manifesto](evidence/diag-v3-rx/v1/manifest.json) e
[impronte](evidence/diag-v3-rx/v1/SHA256SUMS.txt).

## Cosa succede se mancano pagine o la risposta si perde?

Due ulteriori avvii ARM926 con la stessa zImage del guest e moduli
di prova confinati a loopback. La [replica dei guasti](https://github.com/LoreXaI/Revival-OS/tree/8bb0c52c1a4498ac0eafe5c076d7eb17afaa86d2/tools/diag-v3-rx/guest)
non cambia i moduli del kit Kirkwood. Profili 20 e
23 per il reintegro, solo 23 per la ripetizione TCP. I tempi strumentati
non entrano nel confronto prestazionale.

* Dopo 64 cessioni il vettore aveva 64 buchi. La prima allocazione
  limitata ha completato il prefisso di nove slot incluso il primo
  già disponibile. La chiamata successiva ha simulato avanzamento nullo.
  Il ciclo ordinario di SUNRPC ha ripristinato 67 slot su 67 prima del
  riuso. Non è una misura del comportamento in esaurimento prolungato.
  Una prima esecuzione con log a visibilità ridotta è esclusa dalla
  dimostrazione di ingresso nel ramo.
* La prima disconnessione è avvenuta dopo il salvataggio di un record
  parziale di 4.224 B, composti da 128 B di prefisso e 4.096 B di dati.
  La seconda è stata provocata simulando EPIPE prima della trasmissione
  della risposta di una WRITE con pagina già ceduta. Il client ha completato
  130 WRITE in 146 trasmissioni senza timeout maggiori. Sono stati osservati
  un nuovo invio con lo stesso XID e due risposte dalla cache dei duplicati.
  Il conteggio degli hit è aggregato. Non è possibile associarli entrambi
  alla singola risposta perduta.
* In entrambi i guest, in modo 23, prima scrittura con 4.096 adozioni
  e riscrittura con zero ulteriori adozioni, 4.096 pagine residenti.
  Nessuno scarto del contenuto sul client o sul server, controllo ripetuto
  al disarmo. Nessuna conclusione sulla persistenza di tmpfs dopo un riavvio.

[Contatori e impronte dei moduli](evidence/diag-v3-rx/faults/faults.json),
[manifesto](evidence/diag-v3-rx/faults/manifest.json) e
[impronte degli allegati](evidence/diag-v3-rx/faults/SHA256SUMS.txt).
