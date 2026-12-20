# Prime qualifiche del TS-419P+

**Quali risultati possiamo riutilizzare?** Le prove HW1 confermano il funzionamento dei due motori XOR. La RC8 documenta come Samba e rTorrent si dividono il tempo sul Kirkwood. Le prove ARM926 forniscono casi di regressione per Linux MD e il recupero. Per la versione in uso consultare i [collaudi di release](index.md).

Il TS-419P+ osservato ha scheda QU43 V1.3, SoC Marvell 6282 A0 e CPU Feroceon da 1,6 GHz nominali. Sulla RC25 il log identifica L2 attiva, `orion_clocksource` e un timer da 200 MHz. La frequenza del timer non determina quella di CPU e memoria. Restano ignoti i divisori DDR dell’esemplare.

## XOR e RAID

Il 30 novembre 2026 il kernel HW1 ha eseguito `dmatest` con verifica dei dati, un thread copia e un thread XOR per banco, trasferimenti da 4 KiB in RAM. Al termine entrambi i canali erano liberi e il RAID1 era integro, inattivo e in sola lettura.

| Banco e canale | Copie | XOR | IRQ prima → dopo |
|---|---:|---:|---:|
| `f1060800.xor` · `dma0chan0` | 16/16 | 16/16 | 25 · 2 → 34 |
| `f1060900.xor` · `dma1chan0` | 16/16 | 16/16 | 26 · 2 → 34 |

Una nota sull’espansione RAID attribuiva 32 XOR a ciascun canale. I quattro riepiloghi e il manifesto originale confermano **32 copie e 32 XOR in totale**, senza errori. Il delta di 32 IRQ per banco comprende entrambe le operazioni. Una lettura passiva distinta su LCD Lab con RAID1 ha invece trovato i contatori DMA fermi per 30 secondi. Per attribuire il lavoro di parità a un motore occorre misurarlo durante il carico MD con un controllo software.

In QEMU ARM926, Linux 6.12.119 e mdadm 4.3 hanno esercitato crescita RAID1, passaggio da RAID1 a RAID5, parità, lettura degradata, ricostruzione e riassemblaggio in sola lettura. Le 23 righe dei cinque sommari includono controlli ripetuti. Per riprodurli confrontare geometria, metadati e moduli del guest. Per QK-01 mantenere la distribuzione osservata per membro dopo Linux MD.

[Contatori HW1](evidence/archivio-hw1/v1/xor-hw1.tsv) · [Esiti del guest per sommario](evidence/archivio-hw1/v1/raid-guest.tsv) · [Gestione dei volumi](../domains/storage.md)

## Samba e rTorrent sulla RC8

Il banco fisico HW1 ha eseguito 16 finestre A/B. Per ciascuna direzione ha ripetuto due volte le quattro combinazioni di CESA attivo o disattivo nei due servizi. Ogni trasferimento SMB cifrato di 24 MiB in RAM correva insieme alla verifica locale di 385 pezzi BitTorrent, senza traffico verso peer.

Nella serie prolungata entrambi i servizi usavano CESA. I **66 cicli alternati** comprendono 33 GET e 33 PUT. I rapporti registrano SHA-256 concordi per 1.584 MiB SMB e 25.410 pezzi verificati. Le mediane SMB sono 4,84 MiB/s in lettura e 4,36 in scrittura. La sovrapposizione confermata dura 222,55 s su 601,68 s, circa il 37%. Il resto include apertura delle sessioni e verifiche.

Per confrontare previsioni storiche separare la direzione e il lavoro concorrente. Contare una volta sola gli IRQ condivisi. Il banco non misura la latenza interna di CESA o la temperatura dei dischi sotto carico. Per S1 della 1.91 valgono le [prove della candidata](laboratorio.md#candidata-191-r5).

[16 finestre A/B e 66 cicli RC8](evidence/archivio-hw1/v1/cesa-rc8.tsv)

## Effetto della cache su Media 1.0.1

Il NAS ha servito due file in parallelo allo stesso PC, per 117,88 MiB per condizione. I dati della serie finale mostrano perché occorre distinguere il percorso da dischi da quello con file già residenti.

| Protocollo | Da dischi, MiB/s | Da cache, MiB/s |
|---|---:|---:|
| ReadyMedia HTTP | 86,33 | 105,72 |
| NFSv3 | 48,78 | 83,28 |
| SMB AES-CCM | 4,51 | 4,84 |

Una misura per cella. I quattro record precedenti (`prior`) restano distinti dai sei finali (`final`). Per il costo CPU usare la finestra di campionamento del NAS, che può superare la durata della copia.

[Dieci misure e finestre CPU](evidence/archivio-hw1/v1/media.tsv)

## Quali controlli ripetere sul guest e quali sul NAS?

### Avvio USB e ritorno alla root precedente

Nel primo avvio diretto il TS-419P+ vedeva soltanto l’hub software Orion, con zero interrupt EHCI. Abilitare `CONFIG_USB_EHCI_ROOT_HUB_TT` cambiò il solo modulo EHCI nella ricompilazione. QEMU verificò il passaggio alla root USB e l’accesso SSH. Sul [QNAP fisico](../flows/first-install.md) il sistema con il nuovo modulo enumerò anche l’hub reale e la chiavetta, avviando Buildroot con root ext4 in sola lettura.

Nel [soccorso USB](../flows/update-recovery.md) il guest ARM926 con OHCI completò installazione e rilettura, poi si fermò per errore di I/O leggendo la partizione di stato durante il rollback. Il guest con EHCI completò anche il ritorno. Conservare separatamente i due esiti. Su copie di disco il verificatore accettò il ripristino con superblocco di `p1` azzerato e respinse una modifica di un solo byte in `p2`.

### Orologio, raffreddamento e dischi

Il controllo HW1 dell’RTC esterno prevedeva la prosecuzione dell’avvio con orologio assente o data invalida. Riprodurre questi casi con i sensori simulati e verificare il ritorno della [ventola](../domains/thermal.md) alla piena velocità quando mancano dati termici indispensabili. Sulla RC25 un allarme SMART sintetico in RAM raggiunse il pannello fisico. L’operatore riscontrò LCD, LED e buzzer e il NAS registrò la presa visione dai tasti.

Per lo [standby](../domains/preventive-storage.md) conservare lo stato ATA osservato. Dopo 331 secondi con timer a cinque minuti e contatori SCSI e a blocchi invariati, il disco girava ancora. Il campione da solo non identifica la causa.

### Rete, accessi e applicazioni

Nel [test TCP](performance.md) a un flusso di 30 secondi si contarono 1.636–2.239 ritrasmissioni dal NAS al PC contro 13–14 nella direzione opposta, senza incrementi CRC. Per il simulatore separare direzione e ritrasmissioni dal throughput aggregato.

ARM926 verificò il rifiuto di SMB2, una copia cifrata SMB 3.1.1 e NFSv3 in sola lettura. Sul NAS, nella [prova di padding RC25](rc25.md), NFSv3, SMB cifrato e SFTP restituirono ciascuno i 13 file con gli hash attesi. Le tre divergenze CESA gestite dalla conferma software appartengono a quella tappa.

Nel test isolato del candidato [aMule](../domains/applications.md) su RAID1 virtuale ARM926, un errore `ENOSPC` lasciò il parziale all’8,9% con i metadati integri, senza pubblicare il file. Liberato spazio e riavviato il motore, la ripresa esplicita completò il trasferimento con SHA-256 corretto.

## Provenienza e limiti di riuso

I dati sono già stati osservati. Sono adatti a controlli retrospettivi e alla progettazione delle regressioni. Per accettare una nuova calibrazione serve una verifica su sessioni indipendenti. Le fonti prive di commit attestato sono identificate dalla propria impronta. I grezzi restano nell’archivio privato e le tabelle consentono il confronto offline.

[Manifesto e metodo di verifica](evidence/archivio-hw1/v1/manifest.json) · [Impronte delle 105 fonti](evidence/archivio-hw1/v1/provenienza.tsv) · [SHA-256 degli allegati](evidence/archivio-hw1/v1/SHA256SUMS.txt)
