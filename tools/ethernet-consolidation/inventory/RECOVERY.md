# Rientro storico e punti di arresto

**Solo documentazione.** Nessun controllo dal vivo, flash, avvio o installazione in questa fase. La procedura di riferimento rimane quella di Revival già eseguita sul TS-419P+. [Rapporto storico](https://github.com/LoreXaI/Revival-OS/blob/389ded37b221669903200be7f369efce8482325c/docs/evidence/v1.91-rc1/kernel-mv643xx-physical.md) · [Preflight della serie C](https://github.com/LoreXaI/Revival-OS/blob/389ded37b221669903200be7f369efce8482325c/docs/evidence/v1.91-rc1/tools/ethernet/c-series-qualification.md) · [Kit e preflight NOR](https://github.com/LoreXaI/Revival-OS/blob/8e196b60a6d73fac3d5d5e93a74d8785533a9250/kit/README.md#check-the-nor-footprint-offline) · [Installazione Revival](https://github.com/LoreXaI/Revival-OS/blob/8e196b60a6d73fac3d5d5e93a74d8785533a9250/wiki/docs/flows/first-install.md)

## Manifest da riconfermare prima della finestra

| Artefatto storico | SHA-256 o riferimento | Funzione |
|---|---|---|
| `live-cd-20130730.iso` | `7b1cbe7d6622d02d1a593b79dd545ab68da4bded05c6f69732e0ba890fb22def` | Percorso vendor già collaudato |
| `F_TS-419P+_20130611-1.1.10.img` | `1e25aed2176ed66ff1a2600c70338d68733f2f6ffd8abf759e8c87a763e4ec26` | Image vendor da 16 MiB per lo specifico modello |
| Root USB r4 B | `65c00ffdad2cb00efa58563571c1eae24d9935d3dbcceafa3640c78368f345fc` | ext4 con modulo MD r4 |
| Coppia LCD di ritorno | `r4-maintained-pair/SHA256SUMS`, archivio privato | uImage da 1.664.692 B con DTB dispositivo e RootFS1 mantenuta da 9 MiB. Riconfermare entrambi i digest e il percorso dei dodici moduli USB |
| C2+C0 del banco B | [Inventario](inventory.json), voce `lab.c2-c0-base`, con manifest privato del wrapper e DTB | Ritorno allo stato sperimentale di B solo se concordato. Distinto dal recupero storico r4 |

Questi riferimenti derivano dai rapporti e dai manifest archiviati. La verifica indipendente delle quattro build Ethernet riguarda le immagini storiche della serie C. Non certifica la disponibilità futura o l'integrità dei supporti vendor, della root USB e della coppia privata al momento del rientro. Non pubblicare NOR, DTB individuali, root di banco o dati di provisioning.

## Criteri per B

1. Prima di ogni cambio immagine concordare l'operatore e la finestra, identificare lo stato a cui tornare e verificare localmente l'intero manifest, il backup dei dati e i supporti di prova. Preservare le due Gigabit, MPP20–23 e la mappa PCIe 7042 delle quattro baie. In assenza di un ritorno provato per quel dispositivo sospendere la prova. Un avvio da console alternativa resta da qualificare.
2. Il percorso storico senza UART ha usato il recupero vendor fino a QTS 4.0.1 e poi la procedura Revival. RESET con firmware Revival personalizzato rimane fuori qualifica. Il soccorso in RAM mantiene il kernel incorporato in NOR. La sola sostituzione della USB non aggira un difetto nel driver Ethernet. Nessun recupero firmware sostituisce una copia dei dati. A macchina spenta, USB e vassoi produttivi restano fuori dalla fase di recupero.
3. Prima della fase Revival occorrono mappa MTD della sessione e due letture integrali concordanti. Controllare identità, CRC, decompressione, indirizzi, DTB, RootFS1, ABI e margine nella regione realmente prevista. Il limite storico del prefisso kernel è sette blocchi da 256 KiB (1.835.008 B), inferiore allo slot da 2 MiB. Nel rientro storico il residuo era di 170.316 B **a zero**. Il riempimento generico a 0xff cambia il digest. Per il confronto con C2+C0 da 1.665.452 B il residuo aritmetico è di 169.556 B. Ripetere i controlli per ogni wrapper finale.
4. La verifica storica della fase Revival include due riletture finali concordanti, il prefisso di mtd1 e RootFS1 in mtd2. Verificare anche la conservazione del blocco finale di mtd1, U-Boot, ambiente, configurazione e RootFS2 rispetto alle letture di quella sessione. La fase vendor va valutata separatamente.
5. Il passaggio successivo richiede soccorso in RAM, impronta di boot, termica, porte e link, TX e RX con digest su fixture. Solo dopo si verifica la root di prova, con journal pulito, RAID completo e inattivo, assenza di resync o manutenzioni concorrenti. Al primo errore DMA, digest errato, perdita di link, anomalia IRQ, OOM, watchdog o allarme storage si sospende la sequenza e si ripete la verifica sul riferimento concordato. Ogni ritorno che cambia kernel richiede almeno un'ulteriore transizione di immagine. Le fasi vendor e soccorso comportano avvii ulteriori da pianificare separatamente.
