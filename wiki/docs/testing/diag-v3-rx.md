# DIAG-V3-RX · Conviene cedere le pagine di una WRITE?

## Scelta per DIAG-V3-FINAL

**Proposta ad A e B del 1 gennaio 2027 per la 1.91 H3 BBL-02.**
Usare RXRA512 se superano la revisione indipendente sia il pacchetto
sia il percorso di recupero. RX2R rimane l'alternativa per il solo RX.
Entrambi conservano ext4 e RootFS1 originali. Le precedenti RX1 e
RX2 estesa restano distinte. Nessuna autorizzazione al banco.

| Immagine | Manifesto | Note | Coppia NOR | p1 | Margine prefisso |
|---|---|---|---|---|---:|
| RXRA512 | a838e544 | 24c2bbed | a57a0ecf | ffc2a5b8 | 167684 B |
| RX2R | 0b33a75c | f2e2fa4a | 2f45427c | ffc2a5b8 | 168220 B |
| Rientro H3 | ordinario | ae6beb31 | ec53dde3 | bfbc1f3f | riferimento |

Due build per profilo, due confezionamenti indipendenti. L'unificato
costa 536 B di uImage e 32 B residenti in più rispetto a RX2R. Cambiano
solo SUNRPC e NFSD fra 50 moduli. Tre simboli GPL aggiunti. Verificare
le note del kernel e dei moduli, catalogo, p1, GPT e ritorno. Rifiutare
le coppie intermedie. RootFS1 217a0435 identica nelle immagini finali
richiede comunque ripristino completo dopo il passaggio vendor TFTP.
I controlli su copie non qualificano il writer reale.

Nel kit unico esistono `/proc/revival_ra` e `/proc/revival_rx2r` disarmati.
Sono assenti `/proc/revival_hr` e `/proc/revival_v3`. Verificare passivamente
prima di aprire un controllo. Un solo custode alla volta. RA accetta
solo 0 e 3. RX ammette 0, 20, 23, 31 e 32. Prima REF, ALIGN e tmpfs.
Per CB128 qualificare FULL prima di PREFIX, separando copia e manutenzione
cache. Restano esclusi il vecchio RX-SYNC e la cessione a ext4.
Rilasciare anche i descrittori duplicati e attendere il drenaggio
indipendente prima di cambiare profilo. Nessun cambio a RAID1.

I due guest superano ciascuno dieci casi comprendenti integrità, riscrittura,
file misto, pressione, sovrapposizioni, arresto anomalo e ripresa.
Il guest unificato verifica anche esclusione reciproca e ultimo close.
G13 verifica la p1 comune con il kernel Virtio-SCSI del laboratorio.
I 14061 casi di copia ARM e le 6659 coppie map/unmap del modello
non dimostrano la coerenza fisica sul Feroceon. La sequenza GROW512
del guest lungo si interrompe dopo circa 117 MiB. Vedere
[discontinuità e verifica fisica](https://github.com/LoreXaI/Revival-OS/blob/5960c6d3a4bf040732bc73f93204359e8d761b7b/wiki/docs/testing/diag-v3.md).
Misurare la durata separatamente dalle prestazioni.

[Riproduzione](https://github.com/LoreXaI/Revival-OS/tree/4aca7fb1548f019a783bf138128936eb5928cdda/tools/diag-v3-rx/unified) ·
[Ricevuta RXRA512](evidence/diag-v3-rx/final-v1/one-receipt.json) ·
[ARM926 unificato](evidence/diag-v3-rx/final-v1/one-arm926.json) ·
[DMA unificato](evidence/diag-v3-rx/final-v1/one-dma-host.json) ·
[Ricevuta RX2R](evidence/diag-v3-rx/final-v1/rx-receipt.json) ·
[ARM926 RX2R](evidence/diag-v3-rx/final-v1/rx-arm926.json) ·
[DMA RX2R](evidence/diag-v3-rx/final-v1/rx-dma-host.json) ·
[Esclusione](evidence/diag-v3-rx/final-v1/isolation.txt) ·
[G13](evidence/diag-v3-rx/final-v1/g13.json) ·
[Manifesto](evidence/diag-v3-rx/final-v1/manifest.json) ·
[Impronte](evidence/diag-v3-rx/final-v1/SHA256SUMS.txt)

## Consegna storica RX2 estesa

**RX2-BBL è pronta per la revisione indipendente del pacchetto.** Il
primo confronto sul banco proposto a B resta NFSv3 su tmpfs, con i modi
0, 20 e 23. La nuova immagine include anche il profilo ext4 su volume
isolato e due varianti CB128 per porta. Tutte le ottimizzazioni sono
disarmate all'avvio. Nessuna installazione o promozione fisica.
[Il kit RX1 rimane intatto](#riferimento-rx1).

## Quando scegliere RX2?

Sviluppo sperimentale 1.91 su Linux 6.12.119 H3, Kirkwood 88F6282.
La candidata f1eec6b7 mantiene kernel e buildroot di 1fb35a12.
La terna di laboratorio incorpora separatamente la p1 di RAID1-BBL-01
6c6458af. Conserva LDMIA-U, SATA-01B, N256, CTR, MC-14, LCD-EVENT,
supervisore C, MD128, RX128/TX512, RX250/TX0, crediti H3 e tick
originali. Nessun guard TX o readahead selettivo.
[Codice, replica e scheda per A e B](https://github.com/LoreXaI/Revival-OS/tree/ed46aeed129156736f33157fc18abc4fb7f22bf7/tools/diag-v3-rx/rx2).

| Elemento | RX2-BBL | Rientro H3 con BBL |
|---|---|---|
| Coppia kernel e RootFS1 | 4d35f200 | ec53dde3 |
| Note | 6b1959ab | ae6beb31 |
| RootFS1 | 3723d9ec | 217a0435 |
| p1 | 736fc776 | 16245267 |

Il manifesto privato del kit in diag-v3-rx/c/v2/kit è 06382653.
La [ricevuta](evidence/diag-v3-rx/v2/receipt.json) contiene i digest
interi. Due compilazioni incrementali indipendenti dalla stessa base
e due confezionamenti coincidono. Su 50 moduli cambiano ext4, SUNRPC
e NFSD. I 12 moduli della fase USB corrispondono alla p1. Il confronto
copre 30 file, compresi i 18 della correzione BBL, i cataloghi e le
dipendenze simulate. Verificati dieci file, 11 controlli negativi pubblici
e 23 privati. La [distinta ARM](evidence/diag-v3-rx/v2/arm.txt) comprende
oggetti prima dello strip, simboli, disassemblati e controllore.
Nel kernel generic_perform_write chiama iov_iter_advance a c007c2a0 e
copy_page_from_iter_atomic a c007c3b8. In __memcpy restano PLD e
trasferimenti di otto registri. In ext4.ko la chiamata a rxext_get_folio
è a 2202c e il ripiego su __filemap_get_folio a 22054.

**Il modulo ext4 viene caricato prima del passaggio alla p1.** Anche
se il nome di archivio resta RootFS1-stock.bin, in andata il contenuto
è diverso. Margini di 167.596 B nel prefisso e 3.486.855 B nella RootFS1.
La simulazione copre sette blocchi di mtd1 e l'intera mtd2. Il ritorno
ripristina anche la RootFS1. La p1 di ritorno è identica al file di BBL.
La p1 N256 809b8018 indicata al raccordo e la p1 OPT-03 15f48fd4 di RX1
sono distinte. La prova intermedia RX1 con BBL f60e4a2c resta separata.

Prima di qualsiasi transizione A e B devono verificare l'identità
effettiva di partenza, il soccorso indipendente dal nuovo ext4, i writer
per entrambe le regioni, le riletture, la p1 e le note dei moduli
residenti, anche al rientro. Escludere la permanenza dei moduli NFS
del soccorso dopo il passaggio. Nessun riuso automatico dei controlli
della V3-TX-RA. Un solo avvio RX2 può ospitare tutte le prove ammesse
in sequenza. Se la transizione resta aperta, tornare alla H3 validata
senza tenere il NAS in diagnostica per RX.

## Quanto costa il recupero delle risorse?

[Pressione su tmpfs](evidence/diag-v3-rx/v2/pressure.json), guest ARM926
256 MiB, due worker N256 su loopback, RAID1 1.0 sintetico. Due scrittori
su aperture indipendenti dello stesso inode trasferiscono 3 MiB ciascuno
con 2 MiB comuni. Il padre legge 8 MiB di un altro file. Ogni giro
verifica dati, posizione e generazione per pagina sul server e sul client,
poi tronca e richiede zero blocchi. Il confronto ammette l'uno o l'altro
scrittore nella regione condivisa. Nessuna garanzia di atomicità della RPC.

| Ordine con 169 MiB occupati | Profilo | allocstall_normal | Pagine esaminate in recupero diretto | MemAvailable dopo disarmo, KiB |
|---|---|---:|---:|---:|
| Andata | 0 | 186 | 15.536 | 203.892 |
| Andata | 23 | 319 | 19.942 | 203.848 |
| Ritorno | 23 | 258 | 16.240 | 203.724 |
| Ritorno | 0 | 146 | 19.725 | 203.784 |

Sono 48 giri per riga. Altri 24 per profilo con memoria variabile
portano a 240 giri, 1.440 MiB scritti, 122.880 pagine adottate e 61.440
hit su tmpfs in modo 23. Zero OOM e nessun errore di contenuto. I 18
controlli di omissione sono stati respinti. La memoria disponibile torna
sopra la quantità impegnata. I contatori di memoria del kernel non tornano
tutti al valore iniziale. La prova finita non esclude perdite lente.
**Le attese di allocazione aumentano in entrambi gli ordini.** Il numero
di pagine esaminate cambia invece con l'ordine. Prima della promozione
separare 20 e 23 anche sotto pressione e misurare la continuità del
secondo servizio. I conteggi non misurano il tempo di stallo.

I [controlli della composizione finale](evidence/diag-v3-rx/v2/checks.json)
confermano 4.096 adozioni nelle due prime scritture tmpfs da 16 MiB più
37 B, zero su riscrittura e 4.032 nel caso misto. Ripetuti anche prefisso
corto, ENOSPC, accessi disallineati e morte del proprietario a trasferimento
avviato. In quest'ultimo caso il contatore si ferma a 2.880, invariato al
successivo riferimento. Il file viene completato e verificato.
Nelle [due iniezioni RPC](evidence/diag-v3-rx/v2/rpc.json) il guest mantiene
il kernel 4b8516a9 e usa moduli di prova separati. Dopo 64 slot vuoti,
prefisso di nove e un giro senza avanzamento sono stati ripristinati 67
slot su 67. Dopo chiusura su record parziale e perdita della risposta
si osservano lo stesso XID, la cache delle risposte e 130 WRITE in 132
trasmissioni senza timeout maggiori.

## Quali limiti mantiene ext4?

Il [lotto ext4](evidence/diag-v3-rx/v2/ext4.json) usa dati sacrificabili
su RAID1 con due membri, journal ordered, delayed allocation e blocchi di
4 KiB. La cessione riguarda un solo inode e una pagina completa privata
all'EOF, quando la ricerca nativa richiederebbe un'allocazione. La
riserva privata consente di ripristinare la sorgente al fallimento della
preparazione. Il contatore di adozioni precede write_end. Verificare sempre
l'esito della WRITE, il contenuto e la persistenza separatamente.

- Ordine 0/20/25/25/20/0. Entrambe le prime scritture in modo 25 adottano
  3.966 pagine su 4.096. Nessuna adozione in riscrittura o su inode estraneo.
- ENOSPC iniettato dopo preparazione, 3.902 adozioni, sorgente ripristinata,
  un retry riuscito. L'EIO iniettato dopo write_end lascia **4.096 byte
  persistenti** anche se la chiamata diretta del client restituisce errore.
  Rileggere prima di riprovare. È una prova di propagazione tardiva.
- Degrado dopo armamento, 4.096 adozioni, ricostruzione e contenuti verificati.
  Dopo interruzione di QEMU e recupero del journal, due letture confermano
  i 16.777.253 B sincronizzati. In questa prova la coda da 262.161 B senza
  fsync è assente. I risultati non descrivono una perdita di alimentazione
  reale. Esclusi g2 interrotto e g7 prima del boot.
- Nelle [prove aggiuntive](evidence/diag-v3-rx/v2/checks.json) da 12 giri
  per profilo il modo 25 adotta 9.844 pagine su 18.432 offerte in entrambi
  gli ordini. La memoria impegnata non ha indotto scansioni. In 16 giri
  con margine ridotto si osservano 13.168 adozioni su 24.576, 412 pagine
  esaminate in recupero diretto e quattro allocstall. Verificati anche
  rimontaggio, riassemblaggio e filesystem. Escluso load1 per EBUSY prima
  della prova, rimosso il secondo tentativo di impostare N256 a NFSD attivo.

Riservare 25 a un volume isolato e autorizzato. Il kernel Kirkwood richiede
MD 9:31 e UUID di laboratorio, il guest 9:0. B deve anche attestare l'origine
del volume e l'assenza di accessi estranei. Mai modificare gli identificativi
dei dati ordinari per superare questo controllo. Restano aperti concorrenza
con mmap e troncamento durante la WRITE, writeback fisico in errore,
rimozione durante il trasferimento e collaudo del soccorso.

## Quale alternativa a RX-SYNC è misurabile?

La [controprova CB128](evidence/diag-v3-rx/v2/dma.json) evita di consegnare
allo stack lo SKB ancora mappato. Copia soltanto il frame in uno SKB
indipendente. Per un descrittore integro da 20 a 128 B il modo 31 sincronizza
1.536 B per la CPU, il 32 arrotonda il prefisso a 32 B. Verso il dispositivo
restano sempre 1.536 B. Il refill ripubblica in ordine con i crediti H3.
I buffer parcheggiati restano tracciati anche dopo il disarmo. Il vecchio
RX-SYNC con coda lineare estensibile rimane escluso.

Su host, 29.907 descrittori per profilo, 9.316 idonei, 8.989 copie e 327
ripieghi per profilo attivo. Su 288 transizioni miste, 6.659 mapping
e altrettanti rilasci. Otto mutazioni respinte. La prova copre anche
16 invalidazioni della porta e 20 drenaggi simulati. Il disassemblato
conferma le due sincronizzazioni ai lati della copia. Solo il MAC reale
può discriminare costo, coerenza e progressione sul Kirkwood.

**Ordine proposto.** Prima costo H3 contro zero, poi tmpfs, quindi CB128
integrale contro zero e prefisso contro integrale su porta isolata.
Richiedere traffico breve effettivo e contatori stabili. Fermarsi per
cambio di carrier, MTU, indice, timeout, errori o ripristino incerto.
Ext4 solo con area ammessa. Tenere separati controlli di integrità e tempi.
Richiedere beneficio di CPU o servizio superiore alla dispersione A/A in
entrambi gli ordini senza regressioni su riscritture, p99 o banda utile.
Nessuna stima di guadagno sul Feroceon dai tempi ARM926.

[Manifesto RX2](evidence/diag-v3-rx/v2/manifest.json) e
[impronte RX2](evidence/diag-v3-rx/v2/SHA256SUMS.txt).

## Riferimento RX1

Quanto segue descrive soltanto il primo kit a3136448 e i suoi controlli.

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

### Qual è la coppia verificata?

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

### Come funziona il controllo?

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

### Quanto lavoro viene evitato?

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

### Quali profili restano separati?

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

### Quale prova proporre a B?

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

### Cosa succede se mancano pagine o la risposta si perde?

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
