# DIAG v3 · Quando due membri RAID1 lavorano insieme?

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
