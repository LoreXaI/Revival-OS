# Laboratorio e ricerca

**TS-419P+ · 22 dicembre 2026.** Il registro segue le ricerche verso la 1.91. Per il sistema distribuito consultare la [qualifica della 1.90](v1.90.md). Il [metodo di laboratorio](metodo-laboratorio.md) spiega quali conclusioni si possono trarre da ciascun ambiente.

Le prove sul NAS, i controlli funzionali in QEMU e le stime del simulatore hanno scopi diversi. Le righe collegano il dossier alla revisione esaminata. Le campagne in corso riportano solo risultati già documentati.

**Sigle del registro.** RX e TX indicano ricezione e trasmissione. NAPI è il meccanismo Linux che elabora gli eventi di rete con un budget per ciclo. MD gestisce il RAID software di Linux. C2 è il profilo Ethernet con crediti separati per ricezione, recupero TX e rifornimento dei buffer RX. H3 aggiunge le guardie usate nella r5. S0 è il percorso Samba precedente. S1 usa il percorso incrementale di cifratura delle risposte idonee. QK-01 collega le catture del guest ARM926 al simulatore Kirkwood. K5 e K6 identificano le campagne e i relativi contratti di scambio dati.

## Candidata 1.91 r5

Sul TS-419P+ il kernel H3 conserva C2 con tre crediti da 64 e aggiunge i controlli funzionali su memoria, DMA e lunghezze RX. La root USB storica `52406872` sceglie S1 quando CESA è abilitato e verificato. La versione stabile è la 1.90 e l’ultima anteprima sorgente pubblicata è la [1.91-rc1 r4](https://github.com/LoreXaI/Revival-OS/releases/tag/v1.91-rc1-r4). La r5 è documentata sul ramo di sviluppo.

| Qualifica | Risultato e limite |
|---|---|
| Ricezione H3 | Integri 64, 128 e 2 MiB. Il traffico piccolo non ha confermato la distribuzione richiesta. |
| Dati SMB sulla root `d9cbf831` | Tre letture autenticate di 49 MiB con la stessa impronta in S0 → S1 → S0. Identità e condivisione di prova rimosse. |
| Avvio sulla root `52406872` | S1 → S0 → S1 nello stesso avvio, SMB 3.1.1 con firma obbligatoria e limite di 8 MiB. Nessun nuovo trasferimento. |
| Recupero ARM926 | Installazione e ritorno fra le due root con p2 sintetica e GPT invariate. Sul NAS questa prova si riferisce alla root `52406872`. |

Il confronto di velocità resta inconcludente. La verifica durante il check RAID rimane aperta. Per procedure e dati completi consultare il [dossier della candidata](https://github.com/LoreXaI/Revival-OS/blob/d6d3286878136ba77f5cbbb78daa9b6342ef4c23/wiki/docs/testing/samba-s1.md).

[Prove essenziali r5](evidence/laboratorio/r5/results.json) · [Fonti e condizioni](evidence/laboratorio/r5/manifest.json) · [Impronte](evidence/laboratorio/r5/SHA256SUMS.txt)

### Sincronizzazione storage e prove Samba su H3

La r5 integra la [correzione delle valutazioni storage](https://github.com/LoreXaI/Revival-OS/blob/5344b79185b401789551d58f9d736167f8036b97/wiki/docs/testing/sys-01-functional.md#verifica-sul-nas). Sul NAS l’aggiornamento alla root `f84e7320` ha cambiato nove file conservando H3 e S1. Dopo l’avvio il RAID1 era integro e a riposo. La valutazione corrispondeva alla generazione pubblicata, con coda vuota e senza overflow. È un riscontro puntuale. Installazione e ritorno fra le due immagini sono stati verificati in ARM926. Sul NAS si è eseguita solo l’installazione.

| Verifica | Cosa dimostra | Limite |
|---|---|---|
| [Guardiano e trasferimenti](https://github.com/LoreXaI/Revival-OS/blob/a0201f48df9823d5c5fe2f28d58397506edd62f3/wiki/docs/testing/eth06.md#guardiano-c-su-h3-e-finestra-sotto-carico) | In ARM926 cinque GET stock consecutivi, 245 MiB integri, con guardie e recupero via SSH. | Sul NAS il primo GET RAM-01 resta escluso per chiusura incompleta della custodia. |
| [Stock-03 su H3](https://github.com/LoreXaI/Revival-OS/blob/a0201f48df9823d5c5fe2f28d58397506edd62f3/wiki/docs/testing/eth06.md#s1-stock-su-h3-e-confronto-del-worker) | Un GET in RAM da 49 MiB, sette READ, impronta corretta. Il provider Marvell ha eseguito 423 operazioni CBC e 423 ECB senza ripiego. Nessun risveglio registrato e pulizia verificata. | Prova funzionale con tracce attive. Direct richiede lo stesso controllo separato. |
| [Sei coppie APP-v2](https://github.com/LoreXaI/Revival-OS/blob/a0201f48df9823d5c5fe2f28d58397506edd62f3/wiki/docs/testing/eth06.md#sei-coppie-app-v2-e-risoluzione-della-cpu-del-worker) | Dodici GET stock completi senza richieste aggiuntive alla dashboard. Tutti con ritrasmissioni, uno con timeout TCP. | La deriva globale di −690 ms supera il margine di 300 ms. La CPU del worker varia di +20 ms fra prima e ultima finestra. Il giudizio sistemico resta sospeso. |

Le [sei coppie su H3](https://github.com/LoreXaI/Revival-OS/blob/2f7650215f57a20d818c87533844cbf59f43650d/wiki/docs/testing/eth06.md#sei-coppie-stock-e-direct-su-h3) mostrano un risparmio del 6,83% di CPU del worker con direct. Per il [riuso per messaggio](https://github.com/LoreXaI/Revival-OS/blob/2f7650215f57a20d818c87533844cbf59f43650d/wiki/docs/testing/eth06.md#esito-supplementare-delle-sei-coppie) il risparmio rispetto a direct è del 2,02% nel supplemento 3+3. Resta escluso il tentativo fermato dalla guardia storage. I due confronti non dimostrano un beneficio complessivo sul NAS.

La [p1 sperimentale](https://github.com/LoreXaI/Revival-OS/blob/ab2001cca92182ee5bfafc0fa1681532178173c1/wiki/docs/testing/sys-01-finalists.md) combina direct, riuso, telemetria C e letture termiche ottimizzate. In [F3 con Samba stock](https://github.com/LoreXaI/Revival-OS/blob/2f7650215f57a20d818c87533844cbf59f43650d/wiki/docs/testing/eth06.md#f3-convivenza-fra-samba-e-telemetria) la latenza media HTTPS scende da 586,43 a 382,82 ms su otto richieste. Aggiornamento e ritorno della p1 combinata sono verificati in QEMU. La qualifica della combinazione sul NAS resta aperta.

[Esiti H3 e guest](evidence/laboratorio/r5-h3/results.json) · [Fonti e condizioni](evidence/laboratorio/r5-h3/manifest.json) · [Impronte](evidence/laboratorio/r5-h3/SHA256SUMS.txt)

## Ethernet e allocazione RX

| Campagna e fonte | Stato e ambiente | Risultato e decisione | Condizione per proseguire |
|---|---|---|---|
| [ETH-06](https://github.com/LoreXaI/Revival-OS/blob/2f7650215f57a20d818c87533844cbf59f43650d/wiki/docs/testing/eth06-coverage.md#prossime-decisioni) | 38 obiettivi · TS-419P+ e laboratorio | F0.2 resta sospeso. Direct ha dimostrato un beneficio locale. | Verificare la composizione sul NAS, poi riprendere Ethernet e il turno con SATA-01B. |
| [ETH-01](https://github.com/LoreXaI/Revival-OS/blob/389ded37b221669903200be7f369efce8482325c/docs/evidence/v1.91-rc1/kernel-mv643xx-physical.md) | Archiviata · Host e modello IRQ | Con il riconoscimento ritardato una simulazione riproduce sette rientri senza lavoro su otto invocazioni. Un’altra ipotesi produce una sola invocazione. La causa hardware resta aperta. | Tracciare maschera, causa e riarmo nello stesso ciclo prima di riusare l'ordine degli accessi. |
| [ETH-05A](https://github.com/LoreXaI/Revival-OS/blob/389ded37b221669903200be7f369efce8482325c/docs/evidence/v1.91-rc1/kernel-mv643xx-physical.md) | Archiviata con arresto · TS-419P+ | Quattro trasferimenti brevi integri. Il guardiano termina dopo 9,9 s del primo carico sostenuto. La causa esatta non è registrata. | Registrare l'esito del guardiano e gli IRQ non gestiti anche all'arresto. |
| [ETH-05B](https://github.com/LoreXaI/Revival-OS/blob/389ded37b221669903200be7f369efce8482325c/docs/evidence/v1.91-rc1/kernel-mv643xx-physical.md) | Archiviata con arresto · TS-419P+ | In quiete 2.143 IRQ in 2,03 s per 25 pacchetti. Interrotta la prova breve. Nessuna finestra sostenuta. | Richiedere avanzamento e quiete verificabili prima del carico. |
| [C1/C2](https://github.com/LoreXaI/Revival-OS/blob/337fb49b2d0e5d9e19355c0ffa2517dd85e8366c/wiki/docs/testing/rc-int-01.md) | Integrato in H3 · TS-419P+ | R0 ha isolato C2 senza sonde. H3 conserva i crediti 64/64/64. | Per valutare altri crediti occorrono controlli ripetibili per classe di traffico. |
| [MEM-01](https://github.com/LoreXaI/Revival-OS/blob/337fb49b2d0e5d9e19355c0ffa2517dd85e8366c/wiki/docs/testing/rc-int-01.md) | Archiviata · TS-419P+ | Su cinque avvii sono integri 15 trasferimenti RX e 15 download. La deriva dei controlli esclude la selezione prestazionale di ETH-H o R1. R1 e Page Pool restano fuori. | Prima di riaprire il confronto verificare la stabilità del controllo e la distribuzione dei frame. |

## Servizi e integrazione

| Campagna e fonte | Stato e ambiente | Risultato e decisione | Condizione per proseguire |
|---|---|---|---|
| [SYS-01](https://github.com/LoreXaI/Revival-OS/blob/ab2001cca92182ee5bfafc0fa1681532178173c1/wiki/docs/testing/sys-01-finalists.md) | Correzione storage nella candidata e quattro modifiche su ramo sperimentale | Curva termica e supervisione restano invariate. | Controllare insieme carico prolungato, servizi, freschezza e risposta del PIC. La contesa del campionatore è rinviata a SCHED-01. |
| [SMB/CESA](https://github.com/LoreXaI/Revival-OS/blob/d6d3286878136ba77f5cbbb78daa9b6342ef4c23/wiki/docs/testing/samba-s1.md) | Diagnostica · TS-419P+ | Nelle prove con sonde su H3, S0 ha usato Nettle e S1 Marvell. Senza sonde il provider rimane ignoto. | Ripetere la verifica del provider se cambiano binari o formato dei messaggi. |
| [S1](https://github.com/LoreXaI/Revival-OS/blob/d6d3286878136ba77f5cbbb78daa9b6342ef4c23/wiki/docs/testing/samba-s1.md) | Funzionale · Candidata | Avvio automatico e ritorno temporaneo a S0 verificati. Il controllo S0 ha superato il margine di memoria in due coppie. | Resta la convivenza durante il check RAID. Per stimare il guadagno servono controlli ripetibili. |
| [RC-INT-01](https://github.com/LoreXaI/Revival-OS/blob/337fb49b2d0e5d9e19355c0ffa2517dd85e8366c/wiki/docs/testing/rc-int-01.md) | Decisione G4 · Rev2 | R0 → ETH-H → R1 → ETH-H → R0. La deriva di CPU, dashboard e memoria limita il confronto. Le guardie funzionali sono state verificate separatamente su H3. | Tenere separate revisioni, condizioni e finestre sospese. |

## Simulazione e politiche

| Campagna e fonte | Stato e ambiente | Risultato e decisione | Condizione per proseguire |
|---|---|---|---|
| [QK-01](https://github.com/LoreXaI/Revival-OS/blob/a2c5d4e5c591a3006f55a404384d9bc215663ac8/wiki/docs/testing/qk01.md) | Permanente · Guest ARM926 e simulazione | Replay per membro dopo la ripartizione MD e replay Ethernet separato. Il banco include NFS via scheda virtuale e un recheck rTorrent in RAM. | Verificare identità, conteggi, completamenti, barriere e residui quando cambiano gli ingressi. I tempi del NAS richiedono una calibrazione indipendente. |
| [SIM-06](https://github.com/LoreXaI/Revival-OS/blob/ee95a8b1243a0d8f0f71a6054ba265b4a4733552/tools/kirkwood-sim/k6/HANDOFF-A6.md) | Conservata · Confronto fra simulazione ed evidenze | A 8 MiB con NFS limitato l'errore di pausa sale da 0,20 a 2,50 s. Il modello non spiega il segno del delta aggregato. | Separare cadenza, dimensione effettiva, costo del produttore e domanda concorrente. |
| [SIM-07](https://github.com/LoreXaI/Revival-OS/blob/174b2cfd0d7ae93f27d7656d7f0de9072908ad67/tools/kirkwood-sim/qk01/calibration/README.md) | Pianificata · Interfacce di calibrazione | Nessun aggiornamento automatico dei coefficienti. K5 e le riserve indipendenti restano congelati. | Richiedere campioni separati, miglioramento predittivo verificato, regressioni su campagne passate e profilo ripristinabile. |
| [ML-01](https://github.com/LoreXaI/Revival-OS/blob/73a727824138d6410ce479260c6f961c47977ed6/tools/kirkwood-policy/diagnosis/README.md) | Chiusa · Simulazione | 144 astensioni su 144. Vantaggio ideale in validazione 0,00132519% rispetto a C2. Conservare il criterio e i casi negativi. | Calcolare prima il vantaggio teorico. Solo un dominio nuovo con margine sufficiente giustifica altro addestramento. |
| [ML-02](https://github.com/LoreXaI/Revival-OS/blob/73a727824138d6410ce479260c6f961c47977ed6/tools/kirkwood-policy/ml02/README.md) | Chiusa · Simulazione | 384 terne. Risparmio CPU simulato dell'albero 0,524% su cinque carichi nuovi e vincolo di durata violato in validazione. Resta 64/64/64. | Richiedere beneficio ulteriore rispetto al miglior fisso e rispetto dei limiti di latenza. |
| [ML-03](https://github.com/LoreXaI/Revival-OS/blob/73a727824138d6410ce479260c6f961c47977ed6/tools/kirkwood-policy/ml03/README.md) | Chiusa · Host e simulazione | 10.000 replay. Turni TX da 32 riducono le chiamate, ma il guadagno medio sul test è 0,288% e la sezione critica massima cresce in 376 episodi su 500. Resta 16. | Ricalibrare il costo osservato prima di aumentare la scala. Misurare anche le code. |

## Storage e DMA

La prova [SATA-02](https://github.com/LoreXaI/Revival-OS/blob/a0201f48df9823d5c5fe2f28d58397506edd62f3/wiki/docs/testing/eth06.md#risveglio-attraverso-uno-stato-ata-incerto) distingue l’ultimo stato energetico confermato dall’esito della sonda corrente. Una risposta incerta tra standby e rotazione può influire anche sull’anticipo di SMART. La variante resta separata dalla correzione di sincronizzazione della r5.

Per distinguere la verifica dei motori dal loro impiego in Linux MD consultare i [contatori fisici HW1 e i sommari ARM926](archivio-hw1.md#xor-e-raid).

| Campagna e fonte | Stato e ambiente | Risultato e decisione | Condizione per proseguire |
|---|---|---|---|
| [XOR-DMA-01](https://github.com/LoreXaI/Revival-OS/blob/69f765eca8aa67ee07dc12d0590006484b780ba4/wiki/docs/testing/xor-dma-01.md) | Prova fisica pendente · Build e guest | X0 e X1 distinguono la configurazione MD dal selettore DMA. Il ripiego software con zero canali non attesta offload. I kernel di integrazione non hanno loop. | Preparare due profili col supporto loop, RAID5 su fixture e prova di completamento XOR. Separare da RAID1 e dalle misure Ethernet. |
| [SATA-01](https://github.com/LoreXaI/Revival-OS/blob/610c292ea8ada622f184970c5bdf1729f4715460/docs/evidence/v1.91-rc1/sata-mv/phase2.md) | Ricerca attiva, prova rinviata · DTB e piano | Togliere la richiesta dei gruppi MPP20–23 al SATA preserva la descrizione delle due Ethernet. Rimane da verificare la destinazione fisica delle porte. | Dopo il consolidamento, provare le eSATA preservando GE1 e le quattro baie del 7042. Isolare la coalescenza. |

## Evidenze consultabili senza rete

Archivio iniziale, precedente alla chiusura G4 e alla r5. Lo stato attuale è nelle tabelle sopra.

[Registro iniziale in JSON](evidence/laboratorio/v1/campagne.json) · [Manifesti di S1, QK-01, XOR e integrazione](evidence/laboratorio/v1/lots.json) · [Provenienza e metodo](evidence/laboratorio/v1/manifest.json) · [Impronte SHA-256](evidence/laboratorio/v1/SHA256SUMS.txt)

Gli estratti permettono di consultare gli esiti e identificare il materiale originale. Per ricalcolare costi, errori o distribuzioni occorrono i dati e i protocolli delle singole campagne. Per controllare una fonte da un clone contenente la revisione indicata, confrontare con il manifesto il risultato di `git show COMMIT:PERCORSO | sha256sum`.
