# DIAG v3 · Quale immagine sottoporre ad A e B?

## GROW512 continua dopo 117 MiB?

**Nel singolo guest lungo osservato, no. Sul Feroceon la durata resta
da misurare.** Il replay del 1 gennaio 2027 conta le concessioni al
passaggio di soglie dei byte già restituiti da nfsd_read. Non misura il
tempo o la consegna al client. [Geometria e marcatori](diag-v3-storage.md)
e [intervalli del guest](evidence/diag-v3/final-v1/duration.json).

| Progresso nominale NFSD | Concessioni cumulate | Incremento dalla riga precedente |
|---|---:|---:|
| 16 MiB | 0 | 0 |
| 96 MiB | 160 | 160 |
| 112 MiB | 192 | 32 |
| 116 MiB | 200 | 8 |
| 117 MiB | 202 | 2 |
| 118 MiB | 202 | 0 |
| 128 MiB | 202 | 0 |
| 192 MiB | 202 | 0 |
| Fine dose utile 264 MiB e drenaggio | 202 | 0 |

Il 202º grant cade fra 116 e 117 MiB, con 122.290.176 B già restituiti
dal server. Dopo l'inversione fra pagine 292176 e 292144 le visite
continuano ma la crescita non riparte. Restano circa 147 MiB utili.
La prima concessione a pagina relativa 4144 e i 101 MiB nominali
(38,26% della dose) da soli non descrivono questa discontinuità.

### Verifica richiesta ad A e B

Solo diagnosi separata NFS singola in modo 3 sullo stesso avvio,
senza altri lettori. Conservare la misura primaria e il suo custode
a cinque bordi. Sul medesimo descrittore già aperto, acquisire istantanee
di 32 B durante il trasferimento sfruttando il ciclo di attesa da 100 ms.
Registrare orologio monotono NAS, incremento del primo contatore io di
`/proc/net/rpc/nfsd` rispetto alla base, ultimo bordo prima del disarmo
e stato finale. Controllare identità, assenza di conflitti e altre
aperture, byte e numero READ contro i bordi della dose. Conservare
i tempi effettivi dei campioni, compresi eventuali intervalli maggiori.
I due contatori non sono letti atomicamente. Nessun allineamento fra
orologi diversi. Evitare di fermare il lettore per acquisire i campioni.

Riportare il primo e ultimo intervallo con incremento, i tratti con byte in
avanzamento e grant fermi, ed eventuali riprese. Separare il drenaggio e
l'attesa finale. A 100 MiB/s un intervallo da 100 ms copre circa 10 MiB.
Non richiedere una coincidenza esatta con 117 MiB e non interpolare il
punto di arresto. Senza campioni intermedi la durata è indeterminata.
[Replay e limiti](https://github.com/LoreXaI/Revival-OS/tree/e17d7ea8f6ccc379b06d5c1edad3e1c4cf9d975e/tools/kirkwood-sim/diagv3/final).

## Un'unica immagine per la qualifica ridotta

**Scelta offline del 1 gennaio 2027 per la 1.91 H3 BBL-02.** Proposto ad
A e B il kit RXRA512 `a838e544` con GROW512 e RX2R mutuamente esclusivi.
RAID1 originale H3 LDMIA-U, MD128. Rivalutazione HDD e RR-LBA congelate
per un eventuale studio indipendente. [Confronto e motivi](diag-v3-storage.md).
Le prove precedenti restano riferimenti storici.

| Profilo | Manifesto | Coppia NOR | p1 |
|---|---|---|---|
| H3 ordinaria | riferimento | ec53dde3 | bfbc1f3f |
| TX-RA-512 riallineata | 8252a9b2 | 7ff535a6 | bfbc1f3f |
| RX2R | 0b33a75c | 2f45427c | ffc2a5b8 |
| RXRA512 | a838e544 | a57a0ecf | ffc2a5b8 |

La variante TX riallinea l'identità di p1 nei due versi senza ricompilare
il kernel di bc4eb77a. DTB SATA-01B e immagine RootFS1 217a0435 comuni.
Con 622 opportunità su 255 × 64 KiB e 500 ns ipotetici per controllo
guard risparmierebbe meno di due tick anche su 1 GiB. La lettura MMIO
può inoltre garantire l'ordine con una scrittura precedente. Fuori dal
lotto guard, TX64, GROW1024, tetto dinamico e sospensione.
Il kit unico evita una transizione rispetto a due diagnostici consecutivi
e due rispetto al rientro intermedio. Conservare il rientro H3 autonomo.

Il percorso vendor sostituisce anche RootFS1 durante il TFTP. Ripristinare
e controllare entrambe le regioni. Il confronto delle immagini finali non
autorizza un writer limitato a mtd1. Verificare anche la p1 corrispondente
prima dell'avvio operativo. Il replay su copie tratta 14056 punti
di interruzione, incluse ripetizioni, e 152 casi negativi. Non simula il
bootloader o una perdita di alimentazione. Restano a B writer, custodia,
identità, letture di ritorno e soccorso. Nessuna autorizzazione fisica.

GROW512 richiede il file giusto e la conservazione della sequenza.
Registrare prima posizione relativa e numero di concessioni rispetto
alla dose. Il primo grant non dimostra crescita sostenuta. A 16 MiB
si attende zero. Per RX misurare separatamente 0, 20, 23 e il costo
CPU delle prime scritture e riscritture. CB128 FULL precede PREFIX.
Confrontare con A/A sullo stesso avvio. Non sottrarre la CPU a riposo.
Ogni variante rimane soggetta a integrità, servizio e rientro.

[Previsioni congelate](evidence/diag-v3/final-v1/forecast.json) ·
[Transizioni simulate](evidence/diag-v3/final-v1/combined.json) ·
[Manifesto](evidence/diag-v3/final-v1/manifest.json) ·
[Impronte](evidence/diag-v3/final-v1/SHA256SUMS.txt) ·
[Protocollo](https://github.com/LoreXaI/Revival-OS/tree/950a3d81502392597a98722e1935b4ba594525bc/tools/kirkwood-sim/diagv3/final) ·
[Riproduzione kit](https://github.com/LoreXaI/Revival-OS/tree/4aca7fb1548f019a783bf138128936eb5928cdda/tools/diag-v3-rx/unified)

Riproduzione da tools/kirkwood-sim con il deposito privato locale L

```bash
python3 -B -m diagv3.final verify
python3 -B -m diagv3.rebase.transitions "$L" --combined "$L/diag-v3-final/c/one/pack/kit" --manifest a838e544c99b512405d3da7784ea419f3adf7aa6570f0768641f9f51f1367f0d
```

## Immagini precedenti

Per la selezione delle prove dei due kit vedere [SIM-09](sim09.md).
Per la p1 aggiornata e le misure NFS sul ferro vedere [Tempi H3](h3-timing.md).
Le coppie di ritorno qui descritte appartengono alla configurazione storica.

**Prima scelta per la qualifica Ethernet, V3-TX con guard spento al boot e RX128.**
Il controllore conserva TX_END, il workaround di arresto DMA e le notifiche dei
completamenti. RR-LBA resta fuori dalle immagini fisiche proposte. La variante
di anticipo selettivo è una seconda immagine verificabile indipendentemente.

Laboratorio offline per Revival OS 1.91, Linux 6.12.119. La scelta operativa
spetta ad A, il banco a B. Restano invariati candidata, stabile, DTB SATA-01B,
RootFS1 e p1 N256. [Piano](https://github.com/LoreXaI/Revival-OS/blob/6ade8eef07c2b1a1a574615a1a8935b2a467af2a/tools/kirkwood-sim/diagv3/PLAN.md), [riproduzione](https://github.com/LoreXaI/Revival-OS/blob/6ade8eef07c2b1a1a574615a1a8935b2a467af2a/tools/kirkwood-sim/diagv3/README.md),
[protocollo al banco](https://github.com/LoreXaI/Revival-OS/blob/6ade8eef07c2b1a1a574615a1a8935b2a467af2a/tools/kirkwood-sim/diagv3/BANK.md). Seguire sempre le protezioni della
qualifica corrente. Il passaggio da v2 a v3 richiede il kernel appropriato.

## Quando provare la crescita a 512 KiB?

**DIAG v3-TX-RA-512, modalità 3.** Sorella separata per il laboratorio
1.91, Linux 6.12.119. [Procedura, replica e criteri](https://github.com/LoreXaI/Revival-OS/tree/d82542876d38933ece1bf59fc2f411d71fc6ca55/tools/kirkwood-sim/diagv3/grow512).
[Immagine e ritorno](evidence/diag-v3/grow512/pair.json) ·
[tre avvii ARM926](evidence/diag-v3/grow512/guest.json) ·
[manifesto](evidence/diag-v3/grow512/manifest.json) ·
[impronte](evidence/diag-v3/grow512/SHA256SUMS.txt).

La [prova locale su HDD](https://github.com/LoreXaI/Revival-OS/blob/2e8c41db4bd40368562fef93c2fcc72ac8a8beeb/wiki/docs/testing/evidence/raid1-read-phy/local-v1/doses.tsv)
a 264 MiB dà in media 100,98 MiB/s con MD512 e 101,95 con MD1024.
La differenza di circa 0,96% è entro la dispersione A/A. Allo stop
da 16 MiB l'eccesso è 192, 960 e 1.984 KiB con MD128, 512 e 1024.
Conservare MD128 globale. Provare la crescita sul solo inode ammesso.

| ARM926, BDI 128 KiB | Concessioni a 16 MiB | A 36 MiB | Prima pagina | Pagine residenti oltre 38 MiB dopo disarmo |
|---|---:|---:|---:|---:|
| Lettore locale | 0 | 40 | 4.128 | 32 |
| NFSv3 TCP N256 | 0 | 22 | 6.528 | 64 |

Apertura locale distinta, salto e perdita del custode sono controlli separati.
Il ramo locale ha concesso 47 finestre a passi di 128 pagine fino a pagina
10.016. Per l'ultimo marcatore bastano 160 pagine residue, con 159 il totale
scende a 46. La crescita richiede 4.096 pagine di distanza dal primo marcatore
atteso consecutivo e lascia le ultime 32 per la finestra successiva.
EIO ridotto, RANDOM e richieste oltre 32 pagine interrompono la sequenza.
Su N256 le 320 READ del guest per 40 MiB, con 319 hit nella cache NFSD,
non identificano la dimensione di ogni richiesta. La prima crescita si è
vista a 25,5 MiB. Una concessione precede l'allocazione e non misura
né i settori sul disco né il vantaggio fisico. Il guest senza NIC registra
l'attesa di eth0 all'avvio e usa il solo loopback.

Il kit bc4eb77a conserva il modo 1 da 1 MiB e i limiti separati.
Doppia build Kirkwood, 50 moduli verificati, 166.556 B liberi nel prefisso,
ritorno H3 invariato. La precedente 9ed16e98 resta integra.
Nessun RR-LBA. Nessuna installazione. Richiesti nuovi controlli di A e B,
con p1 N256 e registrazione di ingressi, concessioni, primo indice,
interruzioni, altre aperture e conflitti. Con zero concessioni la misura
non permette di stimare l'effetto della finestra da 512 KiB.

## Cosa completa la seconda consegna?

**[Fronti nativi e integrità del ricambio](diag-v3-storage.md)**. Il plug comune
rende ripetibile la scelta di entrambi i membri nel guest. Le verifiche
Virtio-SCSI completano il guasto combinato e distinguono disponibilità,
integrità e ridondanza. La V3-TX-RA è confezionata separatamente.
Le prove della prima consegna qui sotto conservano il loro perimetro originale.

[Manifesto v2](evidence/diag-v3/v2/manifest.json) ·
[Impronte v2](evidence/diag-v3/v2/SHA256SUMS.txt) · [events](evidence/diag-v3/v2/events.json) · [fronts](evidence/diag-v3/v2/fronts.json) · [hdd](evidence/diag-v3/v2/hdd.json) · [health](evidence/diag-v3/v2/health.json) · [interleaved](evidence/diag-v3/v2/interleaved.json) · [packra](evidence/diag-v3/v2/packra.json) · [plug](evidence/diag-v3/v2/plug.json) · [ra](evidence/diag-v3/v2/ra.json) · [residual](evidence/diag-v3/v2/residual.json) · [sequence](evidence/diag-v3/v2/sequence.json) · [service](evidence/diag-v3/v2/service.json) · [unroll](evidence/diag-v3/v2/unroll.json) · [virtio](evidence/diag-v3/v2/virtio.json) · [wide](evidence/diag-v3/v2/wide.json) · [wide-events](evidence/diag-v3/v2/wide-events.json)

## Cosa isola la prima prova?

[TX-RECLAIM-01](tx-reclaim-01.md) identifica la lettura del comando TX sul
ramo RX senza END. In [V3-TX](evidence/diag-v3/v1/tx.json) si può ometterla
a parità delle altre decisioni. Con END la lettura rimane. Il potenziale di
688 letture evitate sulla traccia precedente presume gli stessi eventi.
L'oggetto Ethernet cresce di 40 byte di testo rispetto a DIAG v2. Il costo
del controllo e l'ordine effettivo delle scritture sul MAC restano da misurare.

Mantenere H3, RX128/TX512, RX250/TX0 µs, i tre crediti da 64, quanti da 16,
riarmo condizionale e Orion a HZ100. Nessuna modifica a TSQ, TCP, LCD-EVENT,
supervisore C, CTR o LDMIA-U. Confrontare prima i modi 8 e 4 a maschera zero
nei due ordini, includendo il drenaggio. Il controllo diagnostico separato
usa maschera 451. Il comando omesso è ignoto, codificato con U32_MAX.
La lettura del timer Orion nella sonda può alterare la sequenza che si sta
misurando. Verificare [i controesempi](https://github.com/LoreXaI/Revival-OS/blob/6ade8eef07c2b1a1a574615a1a8935b2a467af2a/tools/kirkwood-sim/diagv3/sync/README.md). Joint rimane
una riserva di [TX-RECLAIM-01](tx-reclaim-01.md), assente da questo kit.

Le due compilazioni indipendenti derivate dai prodotti v2 restituiscono lo
stesso kit e A ha riprodotto il confezionamento. [Identità e controlli](evidence/diag-v3/v1/variants.json).
La prima preparazione della replica RA ha esaurito la quota temporanea.
La replica completa è stata ricostruita con sorgenti comuni in sola lettura
e oggetti distinti. Il guest ARM926 verifica protocollo e ritorno automatico.
L'emulazione non esercita il MAC Kirkwood. Al rientro verificare immagine,
p1, salute dei servizi e stato disarmato. Nessuna deduzione di sicurezza
del silicio da un timeout o da un confronto binario.

**Identità finale.** Per il solo TX usare il [derivato di A](evidence/diag-v3/v1/package.json)
377a61ca, forward 15d95cdd, immagine 952d7e42, note 7fdcfd28 e ritorno
ec53dde3. Ho verificato la replica completa. Il kit bdd81c71 conserva
l'etichetta v2 ed è l'ingresso storico del confezionamento. Cambiano nome
e CRC dell'intestazione U-Boot. Il payload resta identico. Il lotto
iniziale dopo RAID è limitato a guard, con T1 64 µs rinviata.

Il guest verifica proprietario esclusivo, sei configurazioni rifiutate,
arresto, EOF, morte del proprietario, scadenza e riapertura. Le ricevute
8/4/8 senza sonde misurano 64 B ciascuna. I 454 eventi con guard e
maschera 451 riguardano S7 e S8. Nessun campione MAC Marvell in QEMU.
Il custode verifica anche il margine minimo di 100 ms e lo svuotamento.
Il buffer pieno può perdere eventi senza disarmare. Escludere la dose.
La lettura rimossa potrebbe aver favorito il completamento della scrittura
precedente. Verificare al banco riasserzioni, ultimo pacchetto, ripartenza,
progresso e costo globale senza sonde prima di giudicare guard.

### Come leggere il riferimento GE0?

[Trasferimenti liberi DIAG v2](evidence/diag-v3/v1/free.json) di A e B.
Nel TX da 256 MiB il peer riceve 112,147 MiB/s. La differenza fra 185.394
e 185.386 segmenti dati è otto, con otto ritrasmissioni e zero DSACK.
I 14.140 ritorni senza dati includono controllo. Nel bidirezionale da
2 × 256 MiB la finestra comune di 2.497 ms sul NAS contiene 255 MiB TX
e 41 MiB RX contando solo blocchi completi. Evitare di sommare le due
medie sulle dosi intere o di trattare il risultato come regime stazionario.
Nessuna ritrasmissione TX del NAS, 58 dal peer con 40 DSACK, 18 fast
retransmit e 46 LossProbes. I contatori si possono sovrapporre. Non
identificano la causa di ogni ritrasmissione né l'anticipo del singolo ACK.
Tenere distinti i precedenti a 2 MiB/s per flusso. Per valutare guard
servono CPU globale per MiB, progresso, errori, ritrasmissioni, distribuzioni
delle pause e ritorno del credito. Nessuna ritaratura sui riferimenti.

## L'anticipo selettivo raggiunge NFSD?

Sì nel guest, sul file ammesso. [Kit RA](https://github.com/LoreXaI/Revival-OS/blob/6ade8eef07c2b1a1a574615a1a8935b2a467af2a/tools/kirkwood-sim/diagv3/ra/README.md) e
[controlli locali](evidence/diag-v3/v1/guest.json). La variante conserva
il profilo nativo a 128 KiB sul volume e consente una crescita mirata dopo
16 MiB di progressione. Condividere il controllo con le prove Ethernet
nella stessa dose invaliderebbe il confronto. Il limite indipendente resta
uno strumento di laboratorio per [RAID1-READ-02](raid1-read-02.md).
Nessun supervisore permanente.

[Prova NFS](evidence/diag-v3/v1/nfs.json) di 40 MiB integri. Nessuna
concessione ai primi 16 MiB, venti entro 36 MiB, prima all'indice di pagina
4.320. Ultimi 4 MiB col riferimento ripristinato. La cache conserva il file
tra RPC. Le 320 READ valgono 128 KiB utili **in media**, anche con N256
negoziato. Una concessione misura una decisione, le pagine residenti
misurano disponibilità, i settori misurano il lavoro verso i membri.
Il [secondo lotto](diag-v3-storage.md) estende il confronto a errore, consigli
del file, pressione, lettori e tetto sulle aperture mantenute da NFSD.

## È utile alternare i membri ogni 4 MiB?

[Dieci letture fredde verificate](evidence/diag-v3/v1/matrix.json),
32 MiB ciascuna nel guest combinato. Le colonne riportano le operazioni
di lettura dei due dispositivi virtuali. I settori sono da 512 B.

| MD e modalità | Nativo sdb + sdc | RR sdb + sdc | Settori totali per dose |
|---|---:|---:|---:|
| 128 KiB | 257 + 0 | 97 + 160 | 65.792 |
| 128 KiB e crescita | 138 + 9 | 43 + 104 | 66.048 |
| 512 KiB | 59 + 34 | — | 67.328 |
| 1 MiB | 41 + 23 | 25 + 39 | 69.376 |
| 8 MiB | 39 + 24 | 23 + 40 | 81.920 |

Il ritorno a 128 KiB restituisce 257 + 0. La crescita selettiva risparmia
110 operazioni per 128 KiB ulteriori letti rispetto al riferimento. Fra
1 e 8 MiB si risparmia una sola operazione per altri 6,125 MiB. In tutte
le coppie RR cambia la ripartizione con lo stesso totale. I dati non
misurano simultaneità o latenza meccanica. In [RAID1-READ-01](raid1-read-01.md)
con 8 MiB e regioni di 4 MiB la sovrapposizione relativa cresceva da
10,70/9,72% a 47,28/42,50%, restando sotto l'1% dell'intera lettura NFS.
Nessun vantaggio applicativo dimostrato.

[Guasti e transizioni](evidence/diag-v3/v1/retry.json) e
[limiti delle prove](https://github.com/LoreXaI/Revival-OS/blob/6ade8eef07c2b1a1a574615a1a8935b2a467af2a/tools/kirkwood-sim/diagv3/rr/README-retry.md). Il retry di una lettura
ordinaria ha raggiunto il membro alternativo nelle due direzioni in
condizioni diverse, RO e RW. La prova distinta comprende degradazione,
lettura durante recupero, rientro, check e controllo del filesystem.
Escludere il tentativo combinato con Oops e traccia incompleta.
Non equivale a una qualifica simmetrica RW sotto guasto e ricostruzione.

[Codice ARM di storage](evidence/diag-v3/v1/storage-arm.json).
Il modulo Kirkwood è riproducibile con read_region_kb inizialmente a
zero. Rimane il selettore nativo e resta un costo di ramo da misurare.
La funzione raid1_read_request cresce di 408 B di testo. Il modulo non
è incluso in p1. [Criteri di riapertura](https://github.com/LoreXaI/Revival-OS/blob/6ade8eef07c2b1a1a574615a1a8935b2a467af2a/tools/kirkwood-sim/diagv3/rr/README.md) con scelta
nativa a parità di anticipo, lettore interattivo e intervalli pendenti.
Mai sostituire il modulo su un array attivo. Nessuna modifica alle altre
personalità o commutazione automatica in caso di contesa.

## Che cosa spiega l'Oops nel guest?

**La firma compare anche con RAID1 originale senza DIAG.** Il crash è
localizzato nel percorso IRQ di Symbios, prima della richiesta di sense.
Restano ignoti l'autore della modifica del puntatore e il secondo errore
effettivo del primo episodio. Nessuna correzione a MD è giustificata.
Il driver Symbios manca nelle configurazioni Kirkwood H3 e V3, che usano
SATA_MV. Il rischio residuo della politica RR va valutato separatamente.

### Cosa è rimasto del primo episodio?

G2, Linux 6.12.119 su ARM926 emulato, 256 MiB, nessuna rete. In md0
metadata 1.0, due membri attivi, sola lettura, anticipo zero e regione RR
4 MiB, la lettura diretta di 4096 B sul settore MD 32768 incontra EIO su
sdb al settore 34816. MD ritenta su sdc. Dopo la riapertura RW lo script
rimuove sdb3 e aggiunge sdd3. Tre letture uguali, l'ultima preceduta da
stato recover. La console si interrompe a 4096 B durante il dump. La quota
di spazio sul PC era esaurita, senza prova del codice restituito al guest.

[Registri e stato MD](evidence/diag-v3/v1/result.json),
[build e disassemblato](evidence/diag-v3/v1/evidence.json),
[layout ARM](evidence/diag-v3/v1/layout.json) e
[analisi puntuale](https://github.com/LoreXaI/Revival-OS/blob/6ade8eef07c2b1a1a574615a1a8935b2a467af2a/tools/kirkwood-sim/diagv3/rca/arm/README.md).
PC c0344688 in sym_prepare_nego+0x20, LR c0347180 in sym_interrupt+0xd5c.
L'istruzione e5d01214 tenta la lettura del byte a 532 B dal puntatore
starget del target 2. Il valore 00a30400 produce l'indirizzo 00a30614
con PGD nullo. La stampa di md0_resync identifica il contesto interrotto.
[Geometria DMA](evidence/diag-v3/v1/dma.json) e
[assunzioni](evidence/diag-v3/v1/dma-source.json) non identificano la
provenienza del valore. Nessuna continuità provata fra il primo bad DSA e
il comando della seconda interruzione.

### Quale controprova cambia la decisione?

[Matrice del recupero](evidence/diag-v3/v1/rca.json)
con 18 casi a guasto singolo e un controllo senza errore. Tutti i 19 terminano con cinque confronti corretti, ritorno e
verifica filesystem. I 14 con errore di lettura su LSI mostrano però
bad DSA, ABORT e hostbyte 0x03 dopo 2 s. Succede anche con RAID1 originale,
LDMIA-U, RR OFF, RR ON e con la variante RA compilata ma inattiva.
Senza errore LSI chiude pulito. Su virtio-scsi quattro prove con errore
restituiscono sense 0xb e hostbyte 0x00, senza ABORT. La coppia controllata
mantiene kernel ca9f5acb, ricetta e manifesto di avvio, cambiando il
controller dei dischi del test. [Il nuovo controllo](https://github.com/LoreXaI/Revival-OS/blob/6ade8eef07c2b1a1a574615a1a8935b2a467af2a/tools/kirkwood-sim/diagv3/rca/README.md)
riserva le prove con anomalie del trasporto alla diagnosi. Anche il
[timeout precedente durante check](evidence/diag-v3/v1/check.json)
rimane escluso. Un secondo avvio con lo stesso manifesto terminato dopo
ABORT non ne spiega la causa.

[Quattro controlli separati](evidence/diag-v3/v1/spare.json) richiedono
anche un errore WRITE sul ricambio sintetico, senza saturare l'host.
Nessuno entra fra le prove di correttezza. Due console LSI arrivano al
panic con lo stesso oggetto sym_hipd.o e istruzione di g2.

| Configurazione | PC | LR | Esito |
|---|---|---|---|
| RR attiva, kernel ca9f5acb | c034c8f8 | c034f3f0 | Oops in IRQ |
| opt01, modulo REF 80152a2a | c03437c0 | c03462b8 | Oops in IRQ |
| virtio-scsi, due avvii RR | — | — | ritorno osservato |

Le nuove tracce complete si fermano a un chiamante apparente 0xffffffff
o zero. Si usa il BL prima di LR nell'ELF di ciascuna build. La traccia
QEMU sul riferimento modulare finisce con WRITE di 768 settori a 34816.
Su virtio sono presenti due WRITE di 1920 settori a tale indirizzo.
La diversa geometria e l'assenza del risultato di quella singola
operazione impediscono di attestare la stessa consegna di errore.
La diagnosi circoscrive il percorso comune e lascia aperta la distinzione
fra modello LSI, driver Symbios e loro interazione. Conservare il
controllo virtio per il recupero ordinario e il riferimento LSI per
eventuali verifiche del trasporto. Nessun via fisico RR.

[Linux 6.12.119](https://github.com/gregkh/linux/blob/v6.12.119/drivers/scsi/sym53c8xx_2/sym_hipd.c#L3030-L3126)
prepara la negoziazione prima del CDB REQUEST SENSE. QEMU descrive limiti
di [reselezione](https://github.com/qemu/qemu/blob/v10.2.1/hw/scsi/lsi53c895a.c#L1292-L1307)
e di [gestione interrupt](https://github.com/qemu/qemu/blob/v10.2.1/hw/scsi/lsi53c895a.c#L725-L748).
Nessun nesso causale stabilito o correzione specifica identificata.
Il dettaglio delle patch della distribuzione rimane da verificare.

## Quali interventi richiedono un'altra immagine o altre prove?

* **RX-SYNC sospesa.** Anche ipotizzando che il MAC tocchi solo i primi
  96 byte, una fusione successiva può estendere la parte lineare di 60
  byte oltre l'intervallo restituito alla CPU. [Controllo di proprietà](evidence/diag-v3/v1/sync.json).
  È un controesempio al contratto proposto. Nessuna corruzione osservata.
* **RX-PAGE separata.** [Replay dei prototipi](evidence/diag-v3/v1/page.json),
  [moduli precedenti](evidence/diag-v3/v1/objects.json) e
  [verifica delle due immagini](evidence/diag-v3/v1/page-v3.json).
  Mancano le esportazioni per tmpfs 23 ed ext4 25. Anche ext4 compare
  nel percorso di boot. Non basta cambiare NFSD. I recuperi ENOSPC
  precedenti non coprono interruzione del journal o due scrittori
  concorrenti sulla nuova composizione. [Condizioni di riapertura](https://github.com/LoreXaI/Revival-OS/blob/6ade8eef07c2b1a1a574615a1a8935b2a467af2a/tools/kirkwood-sim/diagv3/page/README.md).

Replay della chiusura con 515 test del simulatore e validazione del
campione, quattro controlli RA e cinque controlli sul replay ARM.
I log privati e gli ELF rimangono nel deposito DIAG-V3 di C.

[Manifesto](evidence/diag-v3/v1/manifest.json) ·
[Impronte](evidence/diag-v3/v1/SHA256SUMS.txt).
A cura di A il raccordo con main dopo la qualifica. Nessuna promozione
fisica o modifica di configurazione operativa da questo ramo.

## Quanto vale una pagina ceduta su RX?

DIAG-V3-RX è una composizione separata. Il [modello N256](evidence/diag-v3/rx/model.json)
mantiene i due ordini TCP GE0 di ASYM-01, gli intervalli del monitor a eventi
di OPT-03 e solo il secondo lotto NFS di HR-SOFTIRQ-01. Quest’ultimo
riscrive un inode già popolato a 66,39 MiB/s incluso fsync. La velocità
serve come scala per la sensibilità. Non misura il beneficio sulle pagine nuove.

Per MiB, moltiplicare il risparmio netto per pagina dopo il reintegro per
le adozioni riuscite e sottrarre il costo di tutti i controlli. A 500 ns
netti e 100 ns per controllo, su 256 pagine tutte nuove si risparmiano
0,1024 ms/MiB. Su tutte residenti si spendono 0,0256 ms/MiB in più.
Entrambi i costi sono ipotesi. La copia TCP rimane. Il modello non somma
tempo CPU, attesa del client e durata di fsync. Non ricalibra DMA o NAPI.

Da tools/kirkwood-sim eseguire `python3 -B -m unittest diagv3.test_rx`.
Per rigenerare i valori servono gli estratti della candidata indicati nel
[manifesto](evidence/diag-v3/rx/manifest.json) e nel modello.
[Impronte](evidence/diag-v3/rx/SHA256SUMS.txt).
