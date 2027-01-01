# DIAG v3 · Quando due membri RAID1 lavorano insieme?

**Decisione finale del lotto.** RAID1 H3 invariato. Rivalutazione HDD e RR-LBA congelate fuori dal kit. Vedere [discriminante](#si-puo-riusare-should_choose_next-sugli-hdd).

**Il selettore nativo può alimentare due fronti su un unico lettore.**
Nel guest servono sia l'ordine interlacciato sia un raggruppamento comune
degli invii. A 1 MiB la latenza p99 peggiora in entrambi gli ordini. La prima
scelta per A e B resta il confronto nativo MD128, MD512 e MD1024. Nessuna
promozione da QEMU. Una seconda conclusione riguarda l'integrità. Una copia
può avere blocchi esclusi anche quando entrambi i membri risultano attivi.

Revival OS 1.91, Linux 6.12.119, VersatilePB ARM926, 128 MiB, ext4 e
RAID1 metadata 1.0 su supporti sintetici. Nessuna misura fisica in questo
lotto. [Immagini e consegna precedente](diag-v3.md) ·
[protocollo e replay](https://github.com/LoreXaI/Revival-OS/blob/93b0d882ce35dea002680ccca0845412b309ce4e/tools/kirkwood-sim/diagv3/fronts/README.md) ·
[manifesto](evidence/diag-v3/v2/manifest.json) ·
[impronte](evidence/diag-v3/v2/SHA256SUMS.txt).

## Perché il primo disco lascia il posto al secondo?

Le 41 e 23 letture della [matrice originale](evidence/diag-v3/v1/matrix.json)
non identificano il motivo della scelta. Nei due nuovi avvii MD1024 ha
emesso 38 + 23 e 43 + 23 letture, sempre 20 + 13,875 MiB. Il primo cambio è
la **ventunesima decisione** in entrambi. File di 40 MiB, lettura verificata
dei primi 32 MiB a passi di 64 KiB. File inizializzato per posizione.
Il layout FIEMAP, i settori iniziali e lo stato delle code sono controllati.

| Offset file | Primo settore MD | Lunghezza in settori | next_seq_sect 0 / 1 | nr_pending 0 / 1 | Scelta |
|---|---:|---:|---:|---:|---|
| 0 MiB | 20.482 | 256 | 808 / 9.000 | 0 / 0 | 0, primo libero |
| 6 MiB | 40.962 | 768 | 32.770 / 9.000 | 1 / 0 | 1, libero |
| 10 MiB | 53.250 | 768 | 32.770 / 49.154 | 0 / 1 | 0, libero |
| 24 MiB | 86.018 | 1.792 | 81.922 / 49.154 | 1 / 0 | 1, libero |

Al primo cambio head_position è 32.002 o 32.514 sul membro 0 e 9.000
sull'1. Il file è logicamente continuo. Fra i primi due extent c'è un
salto fisico di 8.192 settori. Nessuna delle due posizioni previste o
completate coincide con 40.962. Risulta REQ_RAHEAD, nessun REQ_META.
Il motivo registrato prima di aggiornare la sequenza è il minimo delle
pendenze con un membro libero. A parità prevale il primo. Se invece
next_seq_sect o head_position coincidono, la sequenza sul disco rotazionale
ha precedenza. I tre salti cambiano membro a MD1024. A MD128 tutti e due
sono già liberi alle discontinuità e si ritrova 257 + 0. La crescita
selettiva da MD128 cambia solo a 24 MiB su questo layout.

[Eventi ordinati](evidence/diag-v3/v2/events.json) e
[32 dosi nei due ordini](evidence/diag-v3/v2/fronts.json). La prima sonda
legge la decisione, le altre seguono invio e completamento del clone MD e
del comando SCSI. Le chiamate di preparazione, la sonda e la verifica dei
byte sono comuni. Il controllo esclude scritture residue, errori, divergenze
dei contatori e geometrie iniziali differenti. Le prime prove con scritture
di inizializzazione ext4 o letture esterne al file sono conservate a parte.
Il ramo nativo osservato appartiene al guest con RR disarmata. La variante
di anticipo non cambia una riga di quel selettore.

| Anticipo, un lettore | Nativo, sovrapposizione SCSI utile | RR da 4 MiB, stessa domanda |
|---|---:|---:|
| MD128 | 0 / 0% | 0 / 0% |
| MD512 | 1,63 / 1,67% | 1,88 / 3,18% |
| MD1024 | 0,87 / 1,10% | 3,07 / 3,01% |
| MD128 con crescita a 1 MiB | 1,09 / 1,07% | 1,04 / 5,19% |
| MD8192 | 2,67 / 3,88% | 28,48 / 22,54% |

Per ogni coppia si divide il tempo comune per l'unione dei tempi con
comandi utili pendenti. Un comando misto conta interamente se include dati
consumati. Non si tratta di secondi di movimento meccanico. A MD1024 il
terzo quarto di emissioni utili non ha sovrapposizione in entrambi gli
ordini. Due aperture a distanza di 16 MiB alternate a gruppi di 1 MiB
cambiano membro 24 volte, con appena 1,38/1,58% a MD1024 e zero nell'ultimo
quarto. Il precedente [WILLNEED e gruppi di otto](raid1-read-01.md)
si fermava rispettivamente a 1,11–1,24% e 0,88–3,16% con RR. Non si ripete
quella prova. Qui si modifica la domanda dentro la singola concessione.

## Qual è il contributo del plug?

[La sola formazione della domanda](https://github.com/LoreXaI/Revival-OS/blob/93b0d882ce35dea002680ccca0845412b309ce4e/tools/kirkwood-sim/diagv3/fronts/order.inc) conserva 256 pagine,
lo stesso punto di ripresa e la marcatura a 32 pagine dalla fine. Le parti
sono da 64 pagine. Il plug esterno tiene insieme i quattro invii al livello
blocco. Con i soli plug interni il primo lavoro può essere già terminato
all'arrivo del secondo. Nelle finestre interlacciate osservate con plug
comune, gli offset 0, 128, 64, 192 raggiungono MD. Il secondo trova il
primo pendente e l'altro membro libero. Il terzo e il quarto riprendono
rispettivamente le due sequenze. Nella finestra successiva i ruoli possono
invertirsi. Non c'è assegnazione esplicita di un disco all'applicazione.

[Registro per BIO e comando](evidence/diag-v3/v2/sequence.json) ·
[36 confronti e controlli](evidence/diag-v3/v2/interleaved.json).
Le colonne delle concessioni riguardano il tratto in crescita, le percentuali
l'intera lettura utile. La p99 copre le pread successive ai primi 16 MiB.
La CPU di processo include anche la verifica dei contenuti.

| Crescita MD128 | Finestre su due membri su 16 | Comandi SCSI nelle concessioni | Sovrapposizione | p99 in µs |
|---|---:|---:|---:|---:|
| Unica | 1 / 1 | 17 / 17 | 0,80 / 1,05% | 1.454 / 1.468 |
| Lineare | 0 / 0 | 64 / 64 | 0 / 0% | 2.439 / 2.235 |
| Interlacciata | 0 / 2 | 64 / 64 | 0 / 0% | 2.524 / 2.210 |
| Interlacciata con plug | 16 / 16 | 64 / 64 | 6,72 / 6,62% | 2.240 / 2.137 |
| Lineare con plug | 1 / 1 | 17 / 17 | 1,15 / 1,21% | 1.519 / 1.515 |
| Unica con RR | 1 / 1 | 17 / 17 | 1,05 / 1,05% | 1.437 / 1.612 |

Nel controllo lineare con plug, 64 BIO della crescita diventano 17 comandi.
L'interlacciamento mantiene 64 comandi. I settori rimangono 66.048 in
tutti i casi di crescita, 256 KiB oltre il consumo. Il tempo comune con
plug interlacciato è 2,088/1,969 ms su 262,485/257,437 ms complessivi.
Nel terzo e quarto gruppo da 8 MiB si raggiungono rispettivamente circa
15% e 20–21% di sovrapposizione. La banda del guest passa da
122,68/126,70 a 121,91/124,30 MiB/s, la CPU di processo da 8,145/7,889 a
8,192/8,032 ms/MiB e la CPU globale da 8,125/7,812 a 8,438/8,125 ms/MiB.
Un tick globale vale 0,3125 ms/MiB nella dose. Nessuna stima del Feroceon.

Con 14 extent invece di cinque l'interlacciamento con plug conserva 16
finestre doppie su 16 ma la p99 sale da 1.711 a 2.256 µs rispetto alla
finestra unica. All'interruzione a 16,25 MiB la prima concessione è
interamente inutilizzata, 1 MiB in tutti i bracci. Non c'è sovrapposizione
utile per quella concessione. Frammentazione e interruzione hanno un solo
ordine ciascuna.

## Conviene allungare i fronti?

[Eventi](evidence/diag-v3/v2/wide-events.json) e
[32 dosi a orizzonte variabile](evidence/diag-v3/v2/wide.json).
La variante di sensibilità mantiene la posizione dell'ultimo marcatore
rispetto alla fine, espande la singola concessione e ne riduce il numero.
I dati concessi sono sempre 16 MiB. Gli intervalli più lunghi non sono
stati qualificati per EIO e concorrenza. Nessun parametro è stato aggiunto
alla candidata.

| Concessione | Finestre doppie con plug interlacciato | Comandi in crescita | Sovrapposizione con plug interlacciato | Unica con RR |
|---|---:|---:|---:|---:|
| 1 MiB | 16 su 16 | 64 | 6,56 / 6,35% | 1,31 / 1,16% |
| 2 MiB | 8 su 8 | 33 | 6,72 / 6,30% | 1,90 / 2,02% |
| 4 MiB | 4 su 4 | 17 | 5,61 / 5,69% | 15,15 / 10,20% |
| 8 MiB | 2 su 2 | 17 | 6,78 / 9,22% | 20,96 / 6,74% |

A 4 MiB la p99 dell'interlacciamento è 5,41/5,52 ms. A 8 MiB le due
attese più grandi possono sfuggire alla p99 e il massimo raggiunge
11,47/11,09 ms. Si conserva RR come confronto indipendente. Il beneficio
aggiuntivo sul servizio rimane da stabilire.

Il [modello sugli ordini osservati](evidence/diag-v3/v2/service.json) ipotizza
FIFO, attesa di entrambi i membri a fine concessione, 50 µs per comando e
costo costante per discontinuità. Con 80 + 80 MiB/s nel primo ordine,
a 5 ms per salto i tempi di servizio per 16 MiB sono 181,6 ms interlacciati
con plug e 197,675 ms per la finestra unica. A 8 ms diventano 229,6 e
197,675 ms. Il pareggio condizionale è circa 6 ms. Il [modello HDD su
264 MiB](evidence/diag-v3/v2/hdd.json) include anche domanda discontinua,
secondo lettore e membri asimmetrici. Leggere con RR e orizzonte 8 MiB può
risparmiare 949 ms con dischi da 80/80 e perderne 288 con 80/40 rispetto
al singolo membro simulato. Il riferimento a un membro non rappresenta
l'intero selettore nativo. Nessuna misura A/B di RAID1-READ ammessa a
questo lotto. [Adattatore](https://github.com/LoreXaI/Revival-OS/blob/93b0d882ce35dea002680ccca0845412b309ce4e/tools/kirkwood-sim/diagv3/hdd/README.md) predisposto per i risultati
validati. I contatori fisici aggregati non identificano la simultaneità.

## Cosa deve restare separato?

- [V3-TX-RA](evidence/diag-v3/v2/packra.json) ha manifesto 9ed16e98,
  andata 6c9b16f5, note 97e94d94 e ritorno H3 ec53dde3. Due repliche,
  nome e CRC distinti, stessi 50 moduli verificati nelle ricevute.
  V3-TX 377a61ca resta separata. Nessuna delle due contiene RR, il nuovo
  interlacciamento o la sonda dischi. Richiedere ad A e B verifica e
  ammissione specifiche. Nessuno scambio di modulo su array attivo.
- [Controllo RA](evidence/diag-v3/v2/ra.json) su sei avvii. Su 40 MiB
  N256 il client ordinario genera 320 READ, 319 riusi dopo la prima
  allocazione. Alla pausa ci sono 32 pagine future. Con client RANDOM
  le READ sono 640 e le pagine future zero. Resta distinto il lavoro già
  emesso. [Interlacciato](evidence/diag-v3/v2/unroll.json) e
  [interlacciato con plug](evidence/diag-v3/v2/plug.json) conservano
  il veto dopo EIO, l'isolamento del lettore e il ritorno alla chiusura del
  custode. Nel tratto sano successivo all'errore si osservano 322 ingressi
  senza crescita e quattro concessioni dopo reset. A 92 MiB anonimi la
  crescita continua durante il recupero di memoria. Per SCHED-01 rimane
  necessario un segnale esterno. Non basta il disco occupato.
- [Guasto combinato](evidence/diag-v3/v2/virtio.json) e
  [procedura Virtio-SCSI](https://github.com/LoreXaI/Revival-OS/blob/93b0d882ce35dea002680ccca0845412b309ce4e/tools/kirkwood-sim/diagv3/virtio/README.md). Verificata rotazione
  simulata e scelta effettiva di entrambi i membri in RW su dosi distinte.
  Il riferimento RO iniziale ricadeva sul percorso nativo. Un errore
  READ per lato raggiunge MD, il retry esclude RR e può riusare lo stesso
  disco dopo una correzione. Lettura degradata, durante ricostruzione e
  dopo rientro, controllo completo di 130.944 settori per copia, poi
  ext4 e riassemblaggio. La sequenza con ulteriore errore WRITE sul
  ricambio è coperta con sonda. Il cambio di controller aggira la firma
  Symbios, la causa ultima dell'Oops resta aperta.
- RX-SYNC e RX-PAGE rimangono rinviate al mandato separato. Per la prossima
  decisione confrontare prima i percorsi nativi su firmware e boot costanti.
  Usare durata, CPU/MiB, continuità del secondo lettore, spreco al taglio e
  integrità. Richiedere un vantaggio oltre la variabilità A/A in entrambi
  gli ordini. Una riduzione del conteggio letture è un obiettivo di
  aggregazione. Il criterio di RR è il completamento utile in concorrenza.

## Cosa significa [UU] dopo un errore sul ricambio?

**Disponibilità e ridondanza possono divergere.** Nel [caso g13 su tre
avvii](evidence/diag-v3/v2/residual.json), l'array è leggibile, clean,
degraded 0, mismatch_cnt ed errors a zero. Il membro sdd3 ha write_error,
want_replacement e 15 intervalli da 128 settori. Il primo blocco di 4 KiB
del tratto è risultato diverso sul ricambio nella prova di guasto. Dopo
riassemblaggio e riavvio pulito rimane solo in_sync. Il registro persistente
copre ancora i settori MD da 32.768 incluso a 34.688 escluso, **960 KiB**
in quattro intervalli da 512, 512, 512 e 384 settori. La lista non confermata
è vuota. I metadati mostrano Feature Map 0x8 e presenza di voci. RR viene
esclusa anche in RW senza flag transitori. Dopo sostituzione esplicita
con un secondo ricambio e ulteriore riavvio, entrambi i digest integrali
coincidono, check a zero e RR nuovamente selezionabile. Nessuna cancellazione
automatica del registro. [Procedura e controlli negativi](https://github.com/LoreXaI/Revival-OS/blob/93b0d882ce35dea002680ccca0845412b309ce4e/tools/kirkwood-sim/diagv3/residual/README.md).

La [regressione della candidata](evidence/diag-v3/v2/health.json) usa codice
2d720e8f e fixture sintetiche. Con i flag presenti il percorso nativo passa
alla shell, che restituisce healthy. Dopo il riavvio lo fa anche il nativo.
Il riepilogo della dashboard mostra «RAID Regolare» e la protezione conserva
tolleranza nominale 1. I controlli dei membri per manutenzione e conclusione
del ricambio passano dopo la perdita dei flag. Altri filtri su metadati di
avvio e transizione RW respingono 0x8. La prova copre le funzioni indicate,
senza eseguire un avvio reale della candidata, concedere un mount o concludere
una sostituzione. Nessuna osservazione dei dischi del NAS.

**[Correzione proposta](https://github.com/LoreXaI/Revival-OS/blob/93b0d882ce35dea002680ccca0845412b309ce4e/tools/kirkwood-sim/diagv3/health/README.md).** Un lettore comune verifica
identità, stato, bad_blocks e unacknowledged_bad_blocks sui due membri.
Con intervalli o flag di errore mostrare la ridondanza a rischio, mantenere
distinti accessibilità e integrità dei dati e non accreditare la piena
tolleranza per quelle regioni. Un errore di lettura degli attributi lascia
lo stato indeterminato. Condividere l'esito con shell, dashboard, manutenzione,
protezione e accettazione del ricambio, preservando tutti gli altri veti e il
recupero esplicito. Nessuna modifica automatica di mount o metadati.

## Si può riusare should_choose_next sugli HDD?

**Sì per l'esperimento. La scelta per GROW512 resta il RAID1 nativo.**
Sul sorgente H3 con LDMIA-U, Linux 6.12.119 limita questa rivalutazione
a Nonrot con io_opt positivo. La variante usa una soglia configurabile
in KiB per i due HDD di md0, disarmata a zero. Mantiene il ramo SSD e
i percorsi di ammissibilità. Quando la sequenza supera la soglia, il
kernel aggiunge uno al conteggio pendente locale per cercare un altro
membro libero. Può cambiare anche se entrambi sono già inattivi.

Nei due ordini delle [tracce del guest](evidence/diag-v3/v2/events.json)
su MD512, la soglia di 256 KiB sposterebbe la terza decisione a settore
21250 con pendenti 0/0. A 512 KiB, la quarta a 22018 con 1/0. A 4096 KiB,
la diciottesima a 29186 con 1/0. Con MD128 e 4096 KiB entrambi inattivi
alla prima divergenza. I dati successivi a una scelta diversa perdono
validità per il nuovo percorso. Nessuna deduzione di sovrapposizione
fisica dal conteggio dei pendenti.

### Controprova a domanda identica

Il modello riusa la barriera tra concessioni del confronto a fronti.
264 MiB utili, BIO da 128 KiB, finestra iniziale di 128 KiB e crescita
a 512 KiB dopo 4160 pagine, due supporti da 80 MiB/s. La tabella mostra
il tempo di servizio in ms, variando il costo di ogni salto. L'ultima
colonna conta solo il trasferimento utile simultaneo al costo di 10 ms.

| Scelta | Salto 2 ms | Salto 10 ms | Insieme, ms |
|---|---:|---:|---:|
| Nativa | 3405,6 | 3405,6 | 0 |
| Rivalutazione a 256 KiB | 2927,2 | 7399,2 | 1546,9 |
| Rivalutazione a 4 MiB | 3336,9 | 3848,9 | 0 |
| RR-LBA a 4 MiB | 3336,9 | 3848,9 | 0 |
| Interlacciato 0,2,1,3 | 2797,2 | 6749,2 | 3,1 |

Nel caso a 256 KiB i 1054 riposizionamenti annullano il guadagno
a 10 ms. Con un unico BIO per concessione, il cambio di membro a coda
vuota non crea lavoro concorrente. A 8 MiB e regioni da 4 MiB, la
rivalutazione e RR-LBA portano il tempo da 3405,6 a 2022,8 ms. Con il
secondo disco a 40 MiB/s sale a 3672,8 ms. Riaprire soltanto se la domanda
reale alimenta due code insieme e i salti restano abbastanza economici.
Sono ipotesi di servizio, senza taratura o misura della velocità del NAS.

Le due compilazioni ARM esterne riproducono il modulo con incremento
di 258 byte nella colonna text di size e 4 di BSS, contro 664 e 4 per
RR-LBA. H3 esporta param_ops_uint. Con CONFIG_MD_RAID1=m e
CONFIG_MODULE_UNLOAD disabilitato il cambio va preparato prima del
caricamento. Rientro con modulo originale e riavvio controllato.
Restano da verificare cataloghi, avvio, flag FailFast, guasti e ritorno
prima di considerare un turno fisico. Nessuna variante inclusa in DIAG.

[Confronto completo](evidence/diag-v3-storage/next-v1/next.json) ·
[Modulo ARM](evidence/diag-v3-storage/next-v1/arm.txt) ·
[Manifesto](evidence/diag-v3-storage/next-v1/manifest.json) ·
[Impronte](evidence/diag-v3-storage/next-v1/SHA256SUMS.txt)

### Quanto pesa la posizione della prima concessione?

Su una lettura che continuasse a crescere fino alla fine, una soglia di
4 MiB e RR-LBA a 4 MiB coincidono nei tre esempi seguenti. In ognuno il
modello conta 65 cambi di membro e 64 salti. A 10 ms i salti sommano
640 ms e **i dati dei due dischi non viaggiano mai contemporaneamente**.
Una parte del posizionamento avviene mentre l'altro membro trasferisce.
Il riferimento nativo vale 3405,6 ms. Basta spostare la prima finestra per
invertire il giudizio con il salto da 2 ms.

| Primo marcatore, pagine relative | Primo invio esteso, KiB | Fine a 2 ms | Fine a 10 ms | Seek coperto a 10 ms |
|---:|---:|---:|---:|---:|
| 4128 | 16640 | 3336,875 ms | 3848,875 ms | 190,625 ms |
| 4192 | 16896 | 3533,600 ms | 4045,600 ms | 0 ms |
| 6528 | 26240 | 3320,463 ms | 3760,188 ms | 276,562 ms |

### Le 2113 READ fisiche implicano crescita sostenuta?

**No.** Il [lotto fisico NFS](https://github.com/LoreXaI/Revival-OS/blob/f1eec6b758b80f5f6c73a7e7eefeb4f3cbb611a4/wiki/docs/testing/evidence/raid1-read-phy/nfs-v1/METHOD.txt)
usa un lettore da 128 KiB per chiamata, due worker, mount N256 e cache
fredda. I 276.955.136 B serviti in 2113 READ danno 128 KiB in media.
Una allocazione e 2112 hit NFSD non mostrano né l'ordine dei marcatori
né l'istogramma delle READ. Nessuna crescita sperimentale era attiva.

Nel guest breve su ext4 RAID1 1.0, due worker, client Linux su loopback,
N256, MD128, file da 40 MiB e pread da 64 KiB, il confronto a 36 MiB
dà i risultati seguenti. La dose prosegue per 4 MiB disarmata.
Nessun conflitto o apertura estranea. Il primo guest ha 128 MiB di RAM
e md0 da 128896 settori, l'unificato 256 MiB e 130944 settori.
Entrambi mostrano 320 READ, 1 allocazione e 319 hit. Il payload medio è
compatibile con 128 KiB, i byte di richiesta RPC differiscono. I dati
storici non identificano l'ordine di servizio dei worker.

| Guest e lettura | Concessioni | Prima pagina | Visite | Break |
|---|---:|---:|---:|---:|
| Storico e unificato locale | 40 | 4128 | 170 | 2 |
| Storico NFS | 22 | 6528 | 228 | 5 |
| Unificato NFS | 40 | 4192 | 173 | 5 |
| Sonda 128 MiB, due worker NFS | 28 | 5664 | 208 | 8 |
| Sonda 256 MiB, due worker NFS | 40 | 4224 | 174 | 5 |
| Sonda 256 MiB, un worker NFS | 40 | 4128 | 170 | 2 |

I 2400 indici di ritardo nella coppia storica equivalgono a 18,75 passi.
Sono compatibili con le 18 concessioni mancanti. Anche i due casi NFS
con cinque break hanno periodi di continuità diversi. A parità di worker
non si isola un effetto causale della RAM. Nei tre guest con sonda, 320
READ da 128 KiB in ordine hanno dato rispettivamente 2, 1 e 0 inversioni
tra visite consecutive al selettore. Il ramo di ammissione C estratto
riparte da 96 quando manca la visita 64 dopo 32. Prima concessione a 4192
anziché 4128, senza break. Nessun reset di questo tipo osservato nelle
quattro tracce. Le console storiche non lo misuravano.

**La controprova più vicina al carico fisico** usa 256 MiB, due worker,
membri sintetici da 6 GiB, ext4, file sparso da 5 GiB popolato per 266 MiB
a partire da 1 GiB e pread da 128 KiB su 264 MiB freddi. La verifica
del contenuto avviene durante la lettura, quella fisica dopo. Ingressi
ordinati e contigui, 2113 READ da 128 KiB e 4 da 4 KiB, 144 KiB extra
a livello RPC. Una allocazione e 2116 hit. Due READ contemporanee al
massimo, 28 inversioni all'uscita di nfsd_read e 17 fra le visite.
Il selettore vede richieste da 1 a 16 pagine. Non confondere tale
dimensione con il massimo RPC. 1586 visite, 133 break e 202 concessioni
consecutive dalla pagina assoluta 266288, relativa 4144. A 202 concessioni
il worker 0 incontra 292176 mentre è attesa 292144. Il worker 1 incontra
poi 292144 a stato azzerato. Entrambe le visite falliscono il controllo
del marcatore previsto. La crescita non riparte entro la fine della dose.

Sono 101 MiB nominali su 264, circa il 38,3%. Il contatore precede
allocazione e fusione. Controllare insieme prima posizione relativa,
concessioni totali, break, altre aperture, conflitti, settori e servizio.
La sonda privata modifica i tempi. Nessuna deduzione sull'ordine nel NAS.

Nel [modello limitato](evidence/diag-v3-storage/next-v1/bounded.json)
la finestra vale 512 KiB solo tra 16704 e 120128 KiB relativi. I BIO
hanno un limite di 128 KiB e un tratto di 64 KiB al bordo. Sui dischi
simmetrici la rivalutazione e RR-LBA a 4 MiB impiegano 3453,025 ms
con salti da 2 ms e 3965,025 ms a 10 ms contro 3405,650 ms nativi.
A 2 ms l'interlacciato scende a 3156,2 ms, ma a 10 ms sale a 4764,2 ms.
Con BIO da 512 KiB l'interlacciato coincide con il nativo. A 10 ms e
secondo disco da 40 MiB/s le due politiche a 4 MiB salgono a 5576,744 ms.
Questa sensibilità impone per tutti gli stessi confini e drenaggi.
Non riproduce i BIO emessi dal guest né predice la banda applicativa.

[Tracce ridotte](evidence/diag-v3-storage/next-v1/markers.json) ·
[Generatore e riproduzione ARM926](https://github.com/LoreXaI/Revival-OS/tree/4aca7fb1548f019a783bf138128936eb5928cdda/tools/diag-v3-rx/unified) ·
[Modello HDD](https://github.com/LoreXaI/Revival-OS/tree/950a3d81502392597a98722e1935b4ba594525bc/tools/kirkwood-sim/diagv3/hdd/next)

### Cambia qualcosa con più membri?

Le [prove di selezione e mappatura](evidence/diag-v3-storage/next-v1/layouts.json)
eseguono su host funzioni C estratte da Linux 6.12.119. RAID1 con due,
tre e quattro HDD resta sul disco 0 per dodici BIO sequenziali da 128 KiB.
La patch ARM resta limitata a due. Una simulazione separata in memoria
ammette ogni numero di copie provato, con soglia 128 KiB.

| Copie | Drenaggio dopo ogni BIO | Ogni quattro | Solo alla fine |
|---|---|---|---|
| 2 | 010101010101 | 011101110111 | 011111111111 |
| 3 | 010101010101 | 012201220122 | 012222222222 |
| 4 | 010101010101 | 012301230123 | 012333333333 |

Le cifre indicano i membri. Con drenaggio immediato le parità restituiscono
sempre le prime alternative. Senza drenaggio si esauriscono le alternative
inattive. Verificate 1008 combinazioni di esclusioni del selettore
primario, inclusi intervalli BBL sintetici. Visitare due copie leggibili
può impostare R1BIO_FailFast anche se il disco finale resta lo stesso.
Per applicare MD_FAILFAST serve anche FailFast sul membro. Il solo replay
non qualifica il retry sotto guasto.

Su RAID10 n2 a quattro dischi il mapping C restituisce 0/1 e 2/3 sui
chunk alterni. In read_balance una copia near idonea senza pendenti
ottiene distanza zero. Il confronto stretto lascia la prima a parità,
anche se una copia occupata è già a distanza zero. Nessuna modifica.
Su RAID0 valutare l'allineamento al chunk nella zona corrente. Su RAID5/6
la stripe dati vale rispettivamente (N−1) o (N−2) chunk. A chunk di
128 KiB e quattro membri, 512 KiB coprono una stripe RAID0, una più
un chunk RAID5 o due RAID6 se la partenza è allineata. La parità non
costituisce una copia equivalente. Valutazione solo geometrica.

**Contratto futuro per volume.** Il chiamante può proporre abilitazione,
tetto e budget in pagine, permesso di cooperazione e soglia in settori
su un'identità di volume con generazione verificata. Applicare una sola
istantanea coerente per decisione. Scadenza, ricambio, manutenzione o
disarmo riportano al nativo senza annullare I/O in corso. L'apertura
conserva limiti individuali ed EIO. MD decide quali copie siano valide
per l'intervallo. Dashboard e SCHED-01 potranno scegliere i valori e
leggere contatori separati di domanda, concessioni, rifiuti e servizio.
Nessuna ABI introdotta. Il diagnostico odierno è vincolato a md0 e inode.
