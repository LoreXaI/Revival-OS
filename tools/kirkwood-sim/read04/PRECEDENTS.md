# RAID1-READ-04 · Quale decisione può aiutare un solo lettore?

**Conservare GROW512 e il selettore RAID1 di H3.** Il confronto più piccolo
a parità di domanda è riaprire la scelta di un HDD soltanto se il membro
sequenziale ha già I/O pendenti e un secondo BIO è effettivamente arrivato.
Se la concessione produce un unico BIO e il successivo arriva a coda
vuota, questa variante riproduce il nativo. Per creare due lavori in quel
caso occorre dividere la richiesta oppure anticipare la successiva.

Revisione offline di sorgenti e dati archiviati. Nessun caricamento di
moduli, nessuna misura sul banco e nessun cambio al ramo candidato.

## Un precedente Linux su due HDD

Nel [RFC 1/5 di Chen Cheng, 18 agosto 2026](https://lists.openwall.net/linux-kernel/2026/08/18/450)
il ramo con soli rotazionali continua a scegliere subito il membro
sequenziale libero. Se è occupato, considera l'altra copia libera. In
assenza di alternative libere rimane la preferenza sequenziale. La rotazione
della parità con un contatore atomico riguarda gli array con almeno un
membro non rotazionale. La proposta è un RFC, privo di qualifica su H3.

L'autore riporta 0,294 → 0,514 GB/s su due Toshiba HDWG740 e 0,630 GB/s
su tre. Usava fio, libaio diretto, un job, blocchi 1M e profondità 16,
con mq-deadline su SATA. La domanda nominale arriva a circa 16 MiB,
32 volte il passo GROW512. La profondità configurata non certifica la
profondità raggiunta presso ciascun disco. È un precedente favorevole con
domanda ampia. La pipeline buffered del NAS resta da valutare separatamente.

La [revisione di Yu Kuai, 18 ottobre 2026](https://lkml.iu.edu/hypermail/linux/kernel/2610.2/04324.html)
evidenzia il costo delle nuove atomiche e il rischio di perdere le fusioni
dei piccoli BIO nel plug. Suggerisce di rimanere sullo stesso membro finché
la richiesta può crescere, considerando `io_opt` o settori hardware. Sul
nostro mirror la prima controprova conserva **gruppi contigui già formati**.
Cambiare membro a ogni frammento di 128 KiB altera il numero di richieste
e di interruzioni. Anche il costo di quel frazionamento va addebitato.

### Quando cambiano davvero le scelte?

Caso ridotto a due HDD leggibili, uno solo sequenziale, senza recovery.
Le colonne seguono [Linux 6.12.119](https://github.com/gregkh/linux/blob/v6.12.119/drivers/md/raid1.c#L673-L785),
la [variante HDD storica](../diagv3/hdd/next/hdd-next.patch) e il solo
principio rotazionale del RFC. La soglia è quella dei byte sequenziali
**precedenti** sul membro. Il prospetto deriva dai rami di codice.

| Pendenti sequenziale / altro | Soglia HDD raggiunta | H3 | HDD storico | Principio RFC |
|---|---|---|---|---|
| 0 / 0 | sì | continua | cambia | continua |
| >0 / 0 | no | continua | continua | cambia |
| >0 / 0 | sì | continua | cambia | cambia |
| >0 / >0 | sì | continua | continua | continua |

La prima riga elimina il cambio a coda vuota del vecchio esperimento. La
seconda può rompere le fusioni. La congiunzione di membro occupato e gruppo
già completo è il controllo conservativo più semplice. Un pendente MD può
ancora essere nel plug oppure appartenere ad altro lavoro. Da solo non
dimostra movimento della testina, capacità di coprire un salto o servizio
utile simultaneo. A valle della prima scelta divergente occorre rigenerare
pendenti e posizioni di entrambe le code.

## Altri sistemi di archiviazione

| Sistema e fonte primaria | Decisione | Trasferibilità |
|---|---|---|
| [FreeBSD GEOM MIRROR, releng/14.3](https://github.com/freebsd/freebsd-src/blob/releng/14.3/sys/geom/mirror/g_mirror.c#L1494-L1618) | `load` pesa i pendenti con una media ricorsiva, favorisce la prosecuzione esatta e in misura minore la distanza sotto 1 MiB. `split` usa il giro fra copie fino alla soglia inclusa. Sopra la soglia suddivide un BIO in tratti per i membri attivi, allineati ai settori, preparando i cloni prima dell'invio. | Solo la seconda tecnica crea più lavori da un singolo BIO. Il costo dei salti ricorrenti e l'attesa della parte lenta entrano nel confronto. |
| [NetBSD RAIDframe 10](https://github.com/NetBSD/src/blob/netbsd-10/sys/dev/raidframe/rf_dagutils.c#L1230-L1299) | `rf_SelectMirrorDiskIdle` somma accodati e inviati, confronta l'ultimo settore estratto a parità. Tiene conto dei guasti e privilegia l'originale se la parità è sporca e ambedue le copie vive. | Tiene distinte idoneità e carico. Una coda vuota su rd1 può coincidere con standby o manutenzione SMART autonoma. |
| [OpenZFS 2.4.0, costo](https://github.com/openzfs/zfs/blob/zfs-2.4.0/module/zfs/vdev_mirror.c#L169-L225) e [scelta](https://github.com/openzfs/zfs/blob/zfs-2.4.0/module/zfs/vdev_mirror.c#L496-L554) | Valuta coda e ultimo offset. Sugli HDD distingue contiguità, vicinanza e salto, con mezza penalità per la vicinanza. La scelta ordinaria esclude copie illeggibili, mancanti o già provate. | Utile per valutare due destinazioni possibili. L'ultimo offset emesso è una stima logica della posizione. Servono ancora richieste indipendenti. |

[OpenMediaVault MD](https://github.com/openmediavault/openmediavault-docs/blob/master/plugins/available/md.rst)
espone la gestione MD mediante mdadm. [TrueNAS](https://www.truenas.com/docs/references/zfs-primer/)
descrive la geometria dei vdev ZFS. Queste interfacce amministrative
non documentano una scorciatoia per distribuire una singola lettura
buffered di ext4 su H3. Nessun codice importato.

## Limite pratico sulla traccia GROW512

Il [lotto fisico 03](https://github.com/LoreXaI/Revival-OS/blob/57ddd1e936bdc7f8054deec28b848eaaf5d40a73/wiki/docs/testing/evidence/raid1-read-03/physical-v1/local.json)
dà in entrambi gli ordini 496 concessioni, 627 richieste su rd0 e nessuna
su rd1. Con indice relativo del primo marcatore 4160, le prime 131 finestre
da 128 KiB più 496 da 512 KiB riproducono il totale di 627 e i 264 MiB
più 384 KiB letti. Altre segmentazioni con fusioni possono dare lo stesso
totale. È una ricostruzione condizionale.

Il [modo 3](../diagv3/grow512/grow512.patch) e la
[patch ordinaria 96f90f57](https://github.com/LoreXaI/Revival-OS/blob/96f90f578ba6656a7325d6fca952c9f0d5a06242/kernel/grow512-191/grow512.patch)
condividono la geometria del supplemento. La seconda tiene il credito nella
descrizione aperta e rivaluta pressione, scrittori e condizioni MD.
Al marcatore i si tenta di aggiungere le pagine [i+32, i+160). Il marcatore
successivo è i+128. Un accesso ai primi 384 KiB del supplemento precede il
rinnovo nella scansione ordinata da 128 KiB. Se il completamento parent è
unico per quei 512 KiB, il prefisso ne attende la fine. La divisione
[concatenata da MD](https://github.com/gregkh/linux/blob/v6.12.119/drivers/md/raid1.c#L1298-L1342)
mantiene questa dipendenza. Due BIO ext4 autonomi possono invece liberare
il prefisso prima della coda. La sola contiguità del file non decide
quale dei due casi si sia verificato.

Per una frontiera logica a 20 MiB dall'inizio della dose, il marcatore
a 19,75 MiB ammette il tratto da 19,875 a 20,375 MiB esclusi. Davanti alla frontiera restano
128 KiB della coda e 128 KiB nuovi. Oltre la frontiera sono disponibili
384 KiB. A 100 MiB/s il preavviso nominale è 2,50 ms. Se la prima coda è
già residente, al massimo 1,25 ms corrispondono a **nuovo trasferimento**
prima del confine a quella velocità. In RR-LBA occorre sostituire la fase
fisica dell'extent. Se un BIO indiviso attraversa il confine, una scelta
in base al settore iniziale non assegna al secondo disco la porzione finale.

### Due limiti distinti da verificare

* **Due mezze richieste simultanee.** Per una concessione isolata da
  512 KiB divisa in due parti uguali e una barriera finale, il tempo ideale
  vale `max(salto0 + trasferimento0, salto1 + trasferimento1)`. A
  100 MiB/s per entrambi, il singolo spende 5 ms e ogni metà 2,5 ms.
  L'extra per membro deve restare sotto 2,5 ms per migliorare il tempo
  della concessione. A 80 MiB/s la soglia è 3,125 ms. Con rd0 a 80 e
  rd1 a 40 MiB/s, la sola metà lenta vale già i 6,25 ms del riferimento.
  La disuguaglianza vale a divisione paritaria, senza costi comuni,
  consegna anticipata del prefisso o sovrapposizione fra concessioni.
* **Passaggio di regione.** A 100 MiB/s per coprire un salto da 10 ms
  occorre un MiB ancora da servire sull'altro disco. Nel caso logico a
  20 MiB mancano almeno 768 KiB di anticipo nominale, di più se il
  prefisso è già in cache. Il costo scoperto può scendere anche senza
  trasferire insieme un solo byte. Anticipare soltanto la prima parte
  della regione successiva è una discriminante da confrontare sullo stesso
  disco a pari memoria, settori e stop. Anche un posizionamento interamente
  nascosto può soltanto eguagliare il flusso continuo di due HDD identici
  che si alternano senza trasferimenti simultanei.

[Le prove del plug e dei fronti](../../../wiki/docs/testing/diag-v3-storage.md)
mostrano perché distinguere i livelli. In ARM926, con finestre da 1 MiB,
64 BIO diventano 17 comandi nel lineare con plug, 64 nell'interlacciato
con plug. Sull'intera lettura utile la quota SCSI sovrapposta sale da
1,15/1,21% a 6,72/6,62%. Dopo i primi 16 MiB il p99 delle pread passa da
1,519/1,515 a 2,240/2,137 ms. È un riscontro del guest. La velocità
meccanica e l'intervallo di trasferimento simultaneo degli HDD fisici
restano indeterminati.

## Condizioni per riesaminare una modifica

Preservare MD come unico arbitro delle copie, LDMIA-U, retry, esclusioni
per recovery, sostituzione, WriteMostly e intervalli BBL anche con [UU].
L'[estratto di selezione](../../../wiki/docs/testing/evidence/diag-v3-storage/next-v1/layouts.json)
mostra che esaminare la seconda copia può cambiare `R1BIO_FailFast` anche
quando vince ancora la prima. Il [percorso di lettura](https://github.com/gregkh/linux/blob/v6.12.119/drivers/md/raid1.c#L1337-L1339)
richiede anche `FailFast` del membro per applicare `MD_FAILFAST`.
Congelare una scelta richiede equivalenza dei flag e del recupero, oltre
al confronto dei membri selezionati.

A stato energetico o disponibilità incerti, conservare il percorso
ordinario. La possibilità di distribuire i byte va riesaminata soltanto
con due lavori utili simultaneamente pronti, costo di salto sostenibile,
nessuna attivazione speculativa del secondo disco e beneficio sul prefisso
consumato, incluso il secondo utente. Una riduzione di latenza del primo
MiB precede la crescita osservata e va giudicata separatamente.
