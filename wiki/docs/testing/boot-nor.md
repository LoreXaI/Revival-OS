# Origini dell'architettura di avvio e programmazione NOR

**QNAP TS-419P+ · Marvell Kirkwood 88F6282 · 29–30 novembre 2026.** Il primo bootstrap programmato richiedeva sette blocchi di cancellazione. I due programmi storici di verifica del primo avvio calcolavano il numero dalla dimensione della uImage. Il progetto ha poi fissato a sette il perimetro qualificato. La partizione kernel contiene otto blocchi e U-Boot li copia tutti.

Questa ricostruzione parziale affianca la [descrizione dell'avvio attuale](../architecture/boot-recovery.md). Le [procedure di prima installazione](../flows/first-install.md) restano invariate.

## Perché sette blocchi

Nella NOR da 16 MiB, `mtd1` occupa l'intervallo da `0x200000` a `0x400000` escluso. Ogni blocco di cancellazione misura 262.144 B. Il controllo storico `check-slot.py` e il [replay di U-Boot](https://github.com/LoreXaI/Revival-OS/blob/5344b79185b401789551d58f9d736167f8036b97/recovery/firstboot-qualification/replay-candidate.py#L26-L27) usano lo stesso arrotondamento per eccesso.

```python
sectors = (len(image) + SECTOR - 1) // SECTOR
```

| Immagine | uImage con DTB e intestazione | Blocchi minimi | Spazio fino alla fine del settimo |
| --- | ---: | ---: | ---: |
| Prototipo IPv4 di laboratorio | 1.823.732 B | 7 | 11.276 B |
| Primo bootstrap installato il 29 novembre | 1.761.932 B | 7 | 73.076 B |
| Kernel RC11 delle riletture successive | 1.664.692 B | 7 | 170.316 B |

Sei blocchi contengono 1.572.864 B, sette 1.835.008 B, otto 2.097.152 B. Il verificatore accettava solo gli ingressi identificati dai digest attesi. Calcolava il prefisso sulla copia, completava l'ultimo blocco con `0xff` e conservava tutto il suffisso originale. Il registro della programmazione fisica documenta invece una copia di sette blocchi già preparati. Per quella specifica operazione l'ottavo doveva restare identico e rientrava nella verifica di tutto lo slot.

La proposta iniziale di manutenzione del 29 novembre, alle 19:33, indicava **256 KiB di margine minimo** dopo il provisioning e il 20% come obiettivo. Ridurre le scritture al minimo e mantenere spazio per la crescita del kernel erano quindi compatibili. Le fonti consultate non stabiliscono quale motivazione abbia prevalso nel fissare il limite. Nessuna identifica una funzione autonoma dell'ottavo blocco nel loader.

Il 29 novembre alle 21:08 l'audit `install-audit.py` calcolava i settori interessati e quelli effettivamente diversi, poi verificava la coppia attesa `(7, 7)` per il prototipo IPv4 identificato dal suo digest. Alle 22:14 la versione `575d6ea` del generatore `publish-candidate.py` controllava ancora la capienza dei 2 MiB. Il 30 novembre il packer `pack-hardware-checkpoint.py` registrava già il tetto esplicito di sette blocchi.

Nel kit successivo [provision-kernel.py](https://github.com/LoreXaI/Revival-OS/blob/5344b79185b401789551d58f9d736167f8036b97/kit/provision-kernel.py#L48-L49) richiede esplicitamente più di sei blocchi e al massimo sette. Il [preflight NOR](https://github.com/LoreXaI/Revival-OS/blob/5344b79185b401789551d58f9d736167f8036b97/kit/preflight-nor.py#L74-L82) verifica questa geometria. La capienza ulteriore di 256 KiB resta potenziale. Per usarla occorre qualificare scrittura, interruzioni, rilettura e ripristino dell'intero slot.

## Dal bootstrap in RAM alla root USB

Il progetto privilegiava la recuperabilità. Il prototipo di laboratorio integrava IPv4, Dropbear e gli strumenti per kexec in RAM. **Il primo avvio fisico usò un profilo diagnostico con kexec, MTD e accesso a blocchi disabilitati.** La scrittura riguardava il solo slot kernel. La separazione fra bootstrap, sistema operativo e dati permetteva di conservare U-Boot, ambiente, configurazione QNAP e RootFS2.

**Simulazione delle interruzioni.** Il replay del solo `mtd1` con ambiente stock modellava otto settori, con 66 stati campionati in installazione e altri 66 in ripristino. Durante l'installazione, `bootm` rifiutava il passaggio in **53 stati su 66**. Negli altri 13 trovava il kernel originale in un caso e l'altro kernel in dodici. In ripristino i rifiuti erano 52. Il campionamento descrive esiti del modello, senza stimare probabilità di guasto sul dispositivo.

**Prima qualifica fisica.** Il 29 novembre il TS-419P+ partiva da QTS 4.3.3 build 20240619. Dopo la prova in RAM, il trasferimento su `mtdblock1` interessò 3.584 settori logici da 512 B. Due riaperture restituirono ciascuna i 2 MiB attesi, con 4.096 settori letti per passaggio. Le altre cinque regioni NOR coincidevano con le rispettive copie di riferimento, inclusa la configurazione acquisita prima dell'intervento. Le verifiche furono eseguite alla chiusura del writer, con QTS ancora in RAM. La persistenza a fronte di una perdita di alimentazione durante la scrittura resta fuori dalla prova.

| Osservazione del primo avvio | Esito |
| --- | --- |
| Sistema e accesso | Linux 6.12.119, SSH autenticato 175 s dopo il comando di riavvio |
| Memoria rilevata | 515.204 KiB, circa 503 MiB |
| Temperatura SoC | 40,366 °C nel campione |
| Isolamento dei dati | Root in RAM, nessun dispositivo a blocchi, RAID o MTD esposto dal bootstrap |

La prima prova richiedeva la presenza dell'operatore e un limite di 180 s. Il watchdog da solo non garantiva il ritorno a QTS, perché un reset avrebbe potuto ripetere lo stesso avvio.

**Prove kexec.** Dopo il recupero QNAP venne installato il bootstrap esteso da 1.807.492 B. Sia il passaggio al sistema completo sia il ritorno al bootstrap raggiunsero `kexec_loaded=1`, poi si perse SSH. La riaccensione fisica ripristinò l'accesso. Il 30 novembre anche la variante con intervento sulla cache L2 Feroceon perse il contatto. Nei 180 s osservati mancavano DHCP e ARP sulla prima porta. Restano aperte le ipotesi relative allo stato Ethernet, alla cache e alle condizioni di ingresso nel secondo kernel. La perdita della rete non localizza il punto di arresto.

Nell'architettura adottata U-Boot avvia direttamente il kernel di `mtd1` e carica RootFS1 da `mtd2`. Il soccorso in RAM rimane raggiungibile senza la root operativa USB. Dopo i controlli, `switch_root` porta il sistema su `p1`. Stato e dati utente mantengono percorsi separati. [Assemblaggio di RootFS1](https://github.com/LoreXaI/Revival-OS/blob/5344b79185b401789551d58f9d736167f8036b97/buildroot/full-system/direct-rootfs1/pack.py) · [Aggiornamento e recupero](../flows/update-recovery.md)

## Cosa conserva l'ottavo blocco

Due serie storiche dello stesso NAS documentano la configurazione successiva QTS 4.0.1 build 20130604. Le due immagini di partenza concordano. La uImage QNAP Linux 2.6.33.2 occupa 2.059.772 B. Sono stati verificati i CRC32 dell'intestazione e del payload. Tutte e quattro le riletture successive conservano il blocco finale byte per byte.

| Intervallo NOR, estremo finale escluso | Contenuto originale | Byte |
| --- | --- | ---: |
| `0x3c0000–0x3f6dfc` | Coda del kernel QNAP coperta dal CRC | 224.764 |
| `0x3f6dfc–0x400000` | Riempimento a zero | 37.380 |
| Totale | Un solo blocco di cancellazione | 262.144 |

Il comando stock `cp.l` copia 524.288 parole da quattro byte. La lunghezza dichiarata nell'intestazione uImage delimita il payload verificato da `bootm`. La coda QNAP da sola non ripristina il kernel originale. Anche il riempimento del settimo blocco dipende dal programmatore. Le riletture RC11 mostrano zeri, mentre il modello del primo avvio prevedeva `0xff`. La [mappa delle regioni e dei riempimenti](https://github.com/LoreXaI/Revival-OS/blob/fdad65123fbc2bc0446c6198f8ef7d917a4ba26f/recovery/nor-preflight/README.md) distingue i due casi.

## Margine per le revisioni del kernel

Le build offline per la candidata 1.91 usano Linux 6.12.119, GCC 13.3.0, binutils 2.41 e XZ identici. Con ext4 integrato anche JBD2 e FS_MBCACHE passano da moduli a componenti integrati. Il confronto include l'attributo sperimentale ext4 `forced_shutdown`. Ogni margine sottrae la uImage completa dal limite di 1.835.008 B.

| Configurazione | ext4 modulare | ext4 integrato |
| --- | ---: | ---: |
| H3 senza sonde, DTB H3 | 169.692 B | 5.532 B |
| H3 senza sonde, DTB SATA-01B | 169.556 B | 5.396 B |
| ETH-T0 v4, F2.5 v2 e SATA-01B | 164.924 B | 356 B |

**Conservare ext4 modulare.** Il costo di integrazione nel profilo diagnostico è 164.568 B. Il margine modulare lascia più spazio alle revisioni LTS e ai driver. Una futura versione richiederà una build dedicata. [Manutenzione del kernel](../architecture/kernel-maintenance.md) · [Archivio Linux 6.12](https://github.com/LoreXaI/Revival-OS/tree/8e196b60a6d73fac3d5d5e93a74d8785533a9250) · [Manifesto ETH-T0 e SATA-01B](https://github.com/LoreXaI/Revival-OS/blob/84a80a2cc3f3eb8c0060404f17c94322fe5bfd8d/wiki/docs/testing/evidence/eth06/f25-v2/build.json)

## Principi di revisione e fonti

- Conservare copie indipendenti e verificate del materiale di recupero. Distinguere il recupero vendor QNAP, il soccorso Revival in RAM e il rollback USB.
- Verificare in anticipo geometria, compatibilità, digest SHA-256 e riempimento, poi rileggere sia le regioni programmate sia quelle preservate.
- Mantenere coerenti kernel, DTB, RootFS1 e moduli della root USB. Provare aggiornamento e ritorno in QEMU ARM926 prima del banco fisico.
- Conservare motivazioni, limiti e prove insieme. I dati del replay si possono riusare per regressioni del simulatore, separandoli dalle osservazioni fisiche e dalle tarature.

La ricostruzione parte dalle conversazioni del 29–30 novembre e dagli estratti storici verificati dei registri di programmazione, transazioni NOR, recupero QNAP, watchdog, termica e kexec. Rimangono da confermare la motivazione completa del vincolo successivo e la causa dei salti kexec falliti. Dump, immagini proprietarie e identificativi rimangono nel deposito privato.

[Misure e conteggi](evidence/boot-nor/v1/observations.json) · [Manifesto e riproduzione](evidence/boot-nor/v1/manifest.json) · [Impronte SHA-256](evidence/boot-nor/v1/SHA256SUMS.txt)
