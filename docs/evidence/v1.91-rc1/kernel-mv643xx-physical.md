# Preparazione del confronto fisico Ethernet sul TS-419P+

La serie per la r4 è pronta per il banco offline. Le misure fisiche disponibili sono del kernel in servizio. Il controllo di ritorno richiede una coppia kernel LCD Lab e RootFS1 verificata per la USB r4. [Serie e misure sulla r4](kernel-mv643xx-experiment.md)

| Stadio LCD Lab | Diagnostica | zImage B | Wrapper sintetico B |
| --- | --- | ---: | ---: |
| Stock r4 | Spenta | 1.653.264 | 1.665.020 |
| ETH-00 | Spenta | 1.653.152 | 1.664.908 |
| ETH-00 | Attiva | 1.653.752 | 1.665.508 |
| ETH-01 | Spenta | 1.653.152 | 1.664.908 |
| ETH-01 | Attiva | 1.654.168 | 1.665.924 |
| ETH-02 | Spenta | 1.653.176 | 1.664.932 |
| ETH-02 | Attiva | 1.654.312 | 1.666.068 |

| ETH-03 | Spenta | 1.653.280 | 1.665.036 |
| ETH-03 | Attiva | 1.654.128 | 1.665.884 |
| ETH-04 | Spenta | 1.653.224 | 1.664.980 |
| ETH-04 | Attiva | 1.654.080 | 1.665.836 |

La ricostruzione indipendente coincide su 11 immagini ARM. Gli export coincidono sulle 6.301 righe, `depmod -n -e` non segnala simboli mancanti e Kbuild con `W=1` non riporta avvisi nel driver. Una seconda review ha confrontato byte per byte 49 moduli e 14 indici con la root r4. Le impronte `.notes` identificano la build in esecuzione anche a parità di `uname`. I wrapper con DTB sintetico verificano formato e margini del banco. I test NETPOLL di ETH-04 si limitano alla compilazione. [Impronte e risultati ARM](smb-server-data/mv643xx-lab-builds.tsv) · [Manifest e fixture](smb-server-data/mv643xx-lab.json)

## Recovery e abbinamento con la USB r4

| Riscontro | Stato |
| --- | --- |
| Recovery vendor del TS-419P+ fino a QTS 4.0.1 | Collaudata sul dispositivo nella prima installazione |
| Live CD vendor `live-cd-20130730.iso` | Disponibile, SHA-256 `7b1cbe7d6622d02d1a593b79dd545ab68da4bded05c6f69732e0ba890fb22def` |
| Immagine vendor `F_TS-419P+_20130611-1.1.10.img` | Verificata nell’ISO, 16 MiB, SHA-256 `1e25aed2176ed66ff1a2600c70338d68733f2f6ffd8abf759e8c87a763e4ec26` |
| Root USB r4 B | Verificata, SHA-256 `65c00ffdad2cb00efa58563571c1eae24d9935d3dbcceafa3640c78368f345fc` |
| Coppia LCD Lab effettivamente installata in NOR | Da recuperare da una copia verificata. La build stock di laboratorio ha `.notes` diversa. Le RootFS1 locali esaminate appartengono ad altri profili. |
| RESET con immagine Revival personalizzata | Fuori dal percorso qualificato |

La sequenza senza UART passa dal recupero vendor a QTS e poi dalla procedura storica di installazione Revival. Il RESET vendor ripristina firmware in flash. L’alternativa di avvio in RAM richiede un percorso di caricamento temporaneo già disponibile e verificato; il kernel corrente ha il MAC incorporato e non offre kexec. [Recovery ufficiale QNAP](https://www.qnap.com/en/how-to/faq/article/nas-recovery-guide-for-legacy-arm-based-nas) · [Guida QNAP alla programmazione della flash](https://eu1.qnap.com/Storage/Support/QNAP_x10_x19_NAS_flash_memory_Recovery_Guide.pdf#page=1) · [Esperienza fisica Revival da QTS](../../../wiki/docs/flows/first-install.md)

Per la strada NOR preparare prima il ritorno alla coppia r4 e tenere USB e dischi produttivi fuori dalla finestra di recupero. Usare le due copie NOR e la tabella MTD richieste dal preflight. La fase Revival riguarda il prefisso di `mtd1` e `mtd2`; rileggere anche U-Boot, ambiente, configurazione, ultimo blocco di `mtd1` e RootFS2. La preservazione nel recupero vendor va verificata per quella fase distinta. Avviare il soccorso e verificare termica, porte e root di prova prima di collegare i dati. Con una sola prova NOR, usare le fixture offline per attribuire gli stadi e congelare una sola variante fisica dopo le review, riducendo così le riscritture. [Preflight NOR](../../../kit/README.md#check-the-nor-footprint-offline)

## Piano di misura

1. Confermare il ritorno e identificare il kernel tramite `.notes`. Verificare link, moduli, storage, termica ed entrambe le interfacce. Conservare il Device Tree r4 e il pinmux GE1 su MPP20–23. La prova non include cambi al SATA integrato. [Censimento controller e pinmux](https://github.com/LoreXaI/Revival-OS/blob/388222a/docs/evidence/v1.91-rc1/sata-mv/hardware.md)
2. Con avvio temporaneo disponibile, confrontare stock, ETH-00 con e senza contatori, TX e refill separati, ETH-03 e recupero ETH-04. Misurare la candidata finale con diagnostica disattivata.
3. Ripetere in ordine bilanciato SMB isolato, NFS isolato, contesa su file distinti, contesa a cache calda e traffico RX sostenuto e bidirezionale. Rilevare SHA-256, pause e progresso dei servizi, residenza delle pagine e settori MD. Usare il misto con domanda NFS limitata e il check MD come prove successive.
4. Rapportare CPU e softirq ai MiB utili verificati. Registrare IRQ Ethernet, SATA e CESA, RX per poll, refill riusciti, tentativi e differimenti, ripoll senza RX e scarti per frame. A ring e identità stabili, `Δpoll_rx_desc − Δpoll_refill_ok` dà la variazione del debito. Tenere separati eventi di link, riaperture e reset.
5. Fermare lo stadio in caso di debito crescente, link instabile, timeout TX, errori DMA, regressione storage o digest errato. La prova integrata con Samba si giustifica solo se ciascuna variante porta un beneficio ripetibile.

Nel precedente banco r4 di circa 29 s, NFS concorrente ha portato Ethernet da 9.311 a 55.998 IRQ, circa 1.916/s, e SATA da 17 a 19 IRQ a parità di 360 settori MD letti. È un riferimento per CPU e IRQ, con lievi variazioni nelle scritture. Per IRQ disabilitati durante transizioni EDMA e contesa DMA o cache, il sorgente individua percorsi plausibili. L’effetto reale richiede prove con disco attivo e check MD, oltre alla prova con i file residenti. [Confronto IRQ r4](https://github.com/LoreXaI/Revival-OS/blob/388222a/docs/evidence/v1.91-rc1/sata-mv/smb-comparison.tsv) · [EDMA e coalescenza](https://github.com/LoreXaI/Revival-OS/blob/388222a/docs/evidence/v1.91-rc1/sata-mv/driver.md)

## Review indipendenti

La review del driver ha riapplicato la serie senza fuzz e ripetuto fixture NAPI e refill sotto ASan/UBSan. ETH-03 conserva le tracce di ETH-02. ETH-04 ha superato anche 254 maschere miste di code sane e differite con budget zero fra i poll attivi. Il refill ordinario è limitato a 64 tentativi, o 80 se ci sono buchi idonei all’ingresso. La scadenza del timer è condivisa per le code differite. Il limite TX ordinario esclude il recupero forzato dopo la perdita del link.

La review di avvio ha verificato build, ABI, configurazioni, wrapper, pinmux e la presenza del recupero vendor. L’esito offline consente di conservare le patch sperimentali. Il ritorno alla coppia LCD Lab, le due porte sul NAS, il recupero hardware a ring RX svuotato e il comportamento sotto carico restano verifiche fisiche. Nessun aggiornamento della NOR è stato eseguito.
