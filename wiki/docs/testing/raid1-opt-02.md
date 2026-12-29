# Quale composizione RAID1 conviene sul Kirkwood?

**Qualificazione sperimentale in corso sulla 96, Linux 6.12.119, TS-419P+.** REF resta il riferimento e la via di rientro. Le prove precedenti hanno misurato un vantaggio nel check isolato. Restano da verificare la ripetibilità e il progresso dei servizi a pari velocità di manutenzione.

| Profilo | Confronto | Core MD | Scorta facoltativa | MiB/s storici | ms CPU/MiB storici |
|---|---|---|---|---:|---:|
| REF | originale | 96 | no | 35,98 | 27,79 |
| C4 | quattro parole in C | 96 | no | 70,24 | 14,21 |
| LDMIA | caricamenti multipli ARM | 96 | no | 78,04 | 12,77 |
| LDMIA-R | ARM | R | no | — | — |
| LDMIA-U | ARM | 96 | sì | — | — |
| LDMIA-R-U | ARM | R | sì | — | — |
| C4-R | C | R | no | — | — |

Una finestra per profilo in [OPT-01](raid1-opt-01.md), regioni diverse. La [prova del lettore](raid1-opt-01-drenaggi.md) distingue cessione e disponibilità del destinatario. [R-ML-01](https://github.com/LoreXaI/Revival-OS/blob/877b5ef9f40f741ed0ed07fb0ba9ff4078f9bb2d/wiki/docs/testing/r-ml-01.md) e [R-ML-02](https://github.com/LoreXaI/Revival-OS/blob/bfaff82c86a7f30978f093dc150697c92462238e/wiki/docs/testing/r-ml-02.md) motivano la prova di interazione. Nel guest a velocità comparabile con immagini in RAM il lettore guadagnava il 3,44–3,66% e il p95 migliorava dell’8,56–11,87%. I massimi discordavano. L’associazione delle pause di circa 16 ms al flush iniziale dei metadati sul backend virtuale richiede verifica sul Marvell. Timer, persistenza e regolatore restano intatti.

## Che cosa cambia nei moduli?

Due costruzioni H3 hanno restituito lo stesso [manifesto dei sette profili](evidence/raid1-opt-02/v1/modules.json). REF, C4 e LDMIA coincidono con i moduli della prima campagna. Si riscontra la coppia delle note GNU caricate dopo l’avvio su p1 firmata. Il solo file nel filesystem lascia ambigua la versione in esecuzione. R modifica `md-mod.ko`, U modifica `raid1.ko`. Restano fissi i blocchi di 64 KiB, la soglia 4 della 0009 e la barriera interna 32. La dimensione delle letture completate può cambiare per effetto delle fusioni.

R dà al produttore una sola occasione di cedere il core dopo un drenaggio per contesa. Una lettura SMB servita da RAM può lasciare inattivo il rilevatore del volume. Per discriminare R serve anche un lettore su disco. U conserva fino a 32 oggetti in più, circa 8 MiB oltre alle strutture, fino alla chiusura del pool. La crescita può essere parziale e il recupero di memoria può ritardare l’annullamento. Occorre distinguere modulo caricato, ingresso nel ramo e riuso effettivo.

[Piano e criteri congelati](https://github.com/LoreXaI/Revival-OS/blob/8e5b74e/tools/raid1-opt-02/PLAN.md) · [Codice di costruzione](https://github.com/LoreXaI/Revival-OS/blob/130ec87/tools/raid1-opt-02/build.py) · [Registro delle campagne](https://github.com/LoreXaI/Revival-OS/blob/9b23c442/wiki/docs/testing/laboratorio.md)

## Il collegamento consente payload PCIe di 256 byte?

**Pista chiusa su questa scheda.** Entrambi i membri raggiungono il 7042 attraverso la stessa porta radice. Il limite dichiarato dalla porta è 128 B. Il collegamento negoziato è 2,5 GT/s ×1. Il dato descrive il collegamento, senza misurarne la saturazione.

| Dispositivo | Revisione | DevCap grezzo | MPSS supportato | DevCtl grezzo | MPS impostato | MRRS |
|---|---|---|---:|---|---:|---:|
| Kirkwood 11ab:6282, 00:01.0 | 00 | `0x00008000` | 128 B | `0x2000` | 128 B | 512 B |
| Marvell 11ab:7042, 01:00.0 | 02 | `0x00000081` | 256 B | `0x2000` | 128 B | 512 B |

Nel [rilievo passivo REF](evidence/raid1-opt-02/v1/pcie.json) entrambe le capability iniziano a 0x60. Applicare `128 << codice` ai bit 2–0 di DevCap e ai bit 7–5 di DevCtl. I bit 14–12 di DevCtl specificano separatamente la dimensione massima di una richiesta di lettura. I 256 KiB osservati a livello blocco hanno unità e significato diversi.

In Linux 6.12.119 [pci-mvebu.c](https://github.com/gregkh/linux/blob/v6.12.119/drivers/pci/controller/pci-mvebu.c#L628-L634) legge DevCap e DevCtl dal controller. [probe.c](https://github.com/gregkh/linux/blob/v6.12.119/drivers/pci/probe.c#L1586) ricava MPSS e [pcie_set_mps](https://github.com/gregkh/linux/blob/v6.12.119/drivers/pci/pci.c#L6089-L6106) rifiuta il superamento del limite del dispositivo. Il [rapporto Debian 855017](https://bugs.debian.org/855017) riporta gli stessi payload su un TS-419P II con porta rev. 01. Il riscontro locale sulla rev. 00 decide la chiusura. Nessuna scrittura PCIe e nessuna prova a 256 B prevista. Riaprire soltanto con evidenza di un percorso integralmente capace di 256 B.

[Provenienza e riproduzione](evidence/raid1-opt-02/v1/manifest.json) · [Impronte](evidence/raid1-opt-02/v1/SHA256SUMS.txt) · [Indice dei collaudi](index.md)
