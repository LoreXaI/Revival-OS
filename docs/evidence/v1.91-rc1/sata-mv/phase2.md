# SATA Marvell · fase 2 sul TS-419P+

19 dicembre 2026 · [Base 388222a](https://github.com/LoreXaI/Revival-OS/commit/388222aa99b4f1645d0706505e96ab2ddc0a304b) · 1.91-rc1 r4 LCD Lab · Linux 6.12.119

**Prima prova fisica proposta — SATA-01 da sola.** Il DTB compilato conserva entrambe le Ethernet e i due rami PCIe. Toglie al SATA la richiesta dei gruppi che comprendono MPP20–23. Sul banco manca ancora la prova che il Kirkwood acquisisca il driver e serva entrambe le prese posteriori. Mantenere il 7042 su INTx, NCQ e coalescenza 0/0.

| Intervento | Stato | Condizione per avanzare |
| --- | --- | --- |
| [SATA-01 · Device Tree](../../../../kernel/experiments/sata-mv/README.md) | Compilato con dtc e Kbuild. Inversione identica alla base. [Analisi della scheda e revisione indipendente](board-research.md) | Due LAN sotto traffico, quattro baie invariate, due prese mappate, dati integri e ritorno verificato |
| [SATA-00 · sonda](driver-review.md) | Modulo ARMv5TE separato, diagnostica spenta per default. Revisione incrociata e test C del formato | Validare i contatori e misurare il costo della sonda prima di interpretare i tempi |
| [A–E · parametri di avvio](performance/README.md) | Controlli su registri simulati e sensibilità a sei distribuzioni. Misure fisiche storiche solo con impostazioni originali | Verificare frequenza di lotti ravvicinati e costo fisso, ridurre la matrice prima del banco |
| SATA-02 · sysfs per controller | Rinviata | Due controller attivi con esigenze misurate diverse e procedura sicura per cambio soglie e reset |
| SATA-03 · EDMA e completamenti | Rinviata | Evidenza di costo evitabile a parità di byte, tag e comandi, preservando la gestione degli errori |
| SATA-04 · DMA e IRQ | Rinviata | Misura separata di sincronizzazioni e sezioni critiche. Conservare barriere, errata, timeout, flush e ordine delle scritture |

## Riscontri della revisione

Lo specialista hardware ha ricompilato i due alberi anche con simboli e confrontato i riferimenti risolti. Cambiano solo `pinctrl-0` e `pinctrl-names` del SATA. La verifica del kit ora impone entrambi i limiti dei sette blocchi e confronta le sei partizioni per geometria e sola lettura. La patch Debian usa MPP15–16 per l’attività. Il primo esperimento Revival evita di selezionare nuovi pin su una revisione PCB senza schema certo. La scelta lascia aperta la verifica di attività, presenza e LED.

La revisione incrociata della sonda ha circoscritto la misura di arresto EDMA alle porte senza moltiplicatore, per un percorso di errore che può rilasciare il lock. Il lettore rifiuta porte fittizie o prive di struttura privata. Il parser verifica anche picchi incompatibili con i delta. Il [test C](performance/test_diag_c.py) collega il formato effettivo della patch al parser. I tempi indicano quando il software serve risposte, con possibili lotti e intervalli annidati. I tempi di arrivo dei singoli completamenti al silicio restano sconosciuti.

## Tre osservazioni da tenere separate

* [Quindici finestre RAID e servizi](performance/observed.tsv). Su r4 B, finestra 4 con check e NFS libero, si osservano 226 IRQ storage/s, 1.508 Ethernet/s e zero CESA. L’intero sistema impiega 27,77 s CPU/GiB dei membri e 46,96 s CPU/GiB logico MD. L’occupazione media stimata sui membri è 0,668 I/O. La telemetria ha p50 2,333 s e p95 e p99 3,401 s su 14 richieste. Questi ultimi coincidono col massimo. Il costo del driver e i percentili dei dischi rimangono da misurare.
* [Ethernet, 6f19ed2](https://github.com/LoreXaI/Revival-OS/blob/6f19ed246e57cac8de1ffa761f40f7d05e184ea0/docs/evidence/v1.91-rc1/kernel-mv643xx-experiment.md). Nel pilota r4 con 12 s iniziali senza avanzamento del file SMB, NFS consegna 488 MiB. Nei 27 campioni la coda TCP di invio è vuota e le ritrasmissioni campionate sono zero. Restano possibili attese prima dell’accodamento e fenomeni fra campioni. Le [build ETH-00…04](https://github.com/LoreXaI/Revival-OS/blob/6f19ed246e57cac8de1ffa761f40f7d05e184ea0/docs/evidence/v1.91-rc1/kernel-mv643xx-physical.md) sono confronti offline.
* [Samba, riferimento pubblicato](https://github.com/LoreXaI/Revival-OS/blob/a7ea1b4ac7088a586804c0d31ba2ab07faddc455/docs/evidence/v1.91-rc1/smb-datapath.md). Il seguito locale di `experimental/smb-datapath` al commit `ee55ce29e7b3b2427ada644ac5f17e670d32ca5a` offre [tre coppie anonime](performance/smb-pairs.json) da 60 s con NFS libero, a parità di driver. Delta del percorso Samba a blocchi da 32 KiB rispetto all’originale, senza sonde TX interne.

| Coppia | Δ SMB MiB/s | Δ NFS MiB/s | Δ pausa massima s | Δ IRQ/s SATA | Δ IRQ/s Ethernet | Δ IRQ/s CESA |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | +0,27 | −0,27 | −1,00 | −1,56 | −35 | +0,12 |
| 2 | +0,27 | +1,92 | −0,80 | +6,37 | +125 | +0,08 |
| 3 | 0,00 | −0,07 | −0,10 | −2,41 | +48 | −0,01 |

La pausa si riduce in tutte e tre le coppie mentre il delta SATA cambia segno. Nella seconda crescono anche le letture MD di 264.648 settori. Nessuna di queste prove varia le soglie SATA. Per isolare un’interferenza DMA confrontare storage solo, rete con dati residenti e carico combinato a lavoro utile e cache controllati. Allineare durate IRQ, avanzamento MD, latenza del client e occupazione del core. Senza contatori del bus, un costo aggiuntivo sotto carico simultaneo resta compatibile anche con scheduler, cache o copie.

## Accesso al banco e ritorno

La sessione Ethernet/Samba gestisce l’esclusiva di laboratorio con `idle.lock`. Le tre coppie Samba si sono concluse. Prima di ogni finestra SATA concordare il rilascio del banco, compresa la fine delle ricerche sul backup. Non sovrapporre nuove build Ethernet, Samba, MD o tracciamento globale. Nessun accesso al NAS da questa fase SATA.

**Verifica offline delle copie di recupero.** Riscontrati gli SHA-256 del Live CD QNAP 20130730, della root USB r4 B e della coppia LCD Lab storica recuperata dall’altra sessione. Le due riletture NOR archiviate da 16 MiB sono identiche tra loro. Il prefisso kernel di 1.664.692 B e i 9 MiB di RootFS1 coincidono con la coppia estratta. Il DTB nel contenitore corrisponde alla fixture dopo la sostituzione dei due MAC. Anche la coppia di manutenzione supera il controllo SHA-256 e formato del kit. Ha lo stesso kernel e una RootFS1 diversa. Verificare quale versione corrisponde al banco prima di intervenire. Non è stato eseguito un nuovo ripristino. Le immagini, gli identificativi e i log privati restano fuori dal repository.

**Differenza di riempimento da considerare nel ritorno.** Dopo la uImage le due letture storiche hanno 170.316 byte a zero fino alla fine del settimo blocco. Il kit ricostruisce quel tratto con 0xff. A parità di kernel l’hash completo di mtd1 può quindi cambiare. Le regioni protette coincidono con la copia QTS, incluso l’ottavo blocco. Per confrontare una rilettura usare l’impronta prevista dal preflight per la specifica immagine e procedura. Qualsiasi altra differenza richiede arresto e verifica.

Il [controllo sulle copie](check_return.py) si ripete dalla directory di questa nota. Richiede file privati e directory contenenti la coppia e il manifesto. Non modifica le immagini. Le sei prove sintetiche di `kit/test-preflight-nor.py` sono passate. Resta necessario il preflight completo sulla tabella MTD e sulle copie fresche della finestra fisica.

```sh
python3 -B check_return.py "$NOR_QTS" "$LETTURA_1" "$LETTURA_2" "$COPPIA_STORICA" "$COPPIA_MANUTENZIONE"
```

1. Prima di un avvio sperimentale confermare la coppia di ritorno appropriata, il suo abbinamento con la USB, la tabella MTD e l’identità delle copie rispetto al dispositivo. Usare il [preflight del kit](../../../../kit/README.md#check-the-nor-footprint-offline). Preferire un avvio temporaneo se già qualificato. Un eventuale intervento NOR richiede una finestra dedicata e verifica delle regioni protette, inclusi ultimo blocco di mtd1, U-Boot, ambiente, configurazione e RootFS2.
2. Il [recupero ufficiale QNAP per ARM legacy](https://www.qnap.com/en/how-to/faq/article/nas-recovery-guide-for-legacy-arm-based-nas) per questa procedura riguarda il firmware vendor fino a QTS 4.0.1. Segue la [reinstallazione Revival da QTS](../../../../wiki/docs/flows/first-install.md). Evitare immagini personalizzate via RESET. Tenere dischi e USB di produzione fuori dal banco, con copie dei dati verificate indipendentemente.
3. Per SATA-01 iniziare senza dischi, con root di prova e automount e autoassemblaggio esclusi. Confrontare con avvio r4 equivalente. Registrare driver, PHY, IRQ, PCIe, log pinctrl e ATA, LCD, ventola, pulsanti e temperature. Richiedere carrier a 1 Gb/s, trasferimento verificato in entrambe le direzioni su ciascuna LAN vincolando il percorso alla porta, poi prova simultanea. Controllare errori, cadute di link e contatori prima e dopo.
4. Spegnere fra posizioni e usare un solo disco di prova noto. Per ciascuna presa e ciascuna baia registrare revisione PCB, posizione, antenato sysfs, indice locale, velocità, LED, esito SHA-256 e stato delle due LAN. Le due prese devono risalire a due porte diverse di `f1080000.sata`, le quattro baie al 7042. Mai dedurre la posizione da sdX o ataN. Verificare insieme le due prese e le LAN solo dopo la mappa individuale. Rientrare sulla r4 e ripetere il controllo.
5. Fermarsi per qualsiasi perdita di integrità, errore ATA, reset, allarme termico, perdita di una porta o variazione imprevista nell’assemblaggio. Conservare le evidenze e tornare alla coppia originale con i dischi di produzione ancora scollegati.

## Finestre prestazionali su supporti dedicati

Ripartire dal DTB originale, MD B, rete e servizi invariati. [Prove su file e SHA-256](fixture/README.md) · [Misure della sonda, tracciamento IRQ e disegno A–E](performance/README.md)

| Scenario | Confronto e misura primaria |
| --- | --- |
| Lettura sequenziale | Un lettore, byte utili, settori membri e MD, CPU/GiB, latenza per chiamata |
| Letture concorrenti | Due file, intervallo comune, velocità e p50/p95/p99 per lettore |
| Scrittura locale | Creazione esclusiva, sincronizzazione separata, SHA-256 dopo rilettura e riavvio controllato |
| Check RAID1 | Array di prova sano, stessa regione e avanzamento, nessuna riparazione, eventi ATA e mismatch |
| Check + NFS | Stessa offerta limitata poi libera, latenza RPC, velocità e costo per GiB |
| Check + SMB cifrato | Identica cifratura e dimensione READ, primo byte, pause, throughput, CPU del processo, SHA-256 al client |
| Check + streaming | Stesso contenuto e bitrate, pause, buffer minimo e latenza della telemetria |
| SMART | Lettura dello stato di un solo disco già attivo, intervalli appaiati senza interrogazione, stop EDMA, RTT e ritardi Ethernet. Escludere self-test concorrenti |

Per ogni avvio conservare versione, impronte, parametri effettivi, identità logica dei controller e porte, orologi, stato cache e posizione MD. Per ogni finestra annotare intervallo effettivo, tentativi e completamenti, pause, errori, IRQ SATA per host, Ethernet per porta e CESA, CPU, code, byte, percentili con numerosità e riscontri d’integrità. Confrontare prima le repliche del controllo, poi i profili giustificati in ordine bilanciato. Adottare solo vantaggi ripetibili oltre la variabilità del controllo a pari lavoro, senza regressioni di servizio, continuità, integrità e recupero.
