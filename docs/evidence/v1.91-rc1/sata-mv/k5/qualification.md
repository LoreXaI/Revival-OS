# SATA-01 · scheda di qualifica futura sul TS-419P+

**Stato della fase 5 — solo PC.** Nessun intervento fisico autorizzato da questa scheda. Durante K5 il coordinatore B mantiene l’esclusiva. Per il recupero del controller serve una finestra fisica distinta, assegnata esplicitamente, con operatore e supporti di prova.

## Variabile e prerequisiti

Usare per tutto il blocco un solo kernel di controllo già qualificato, con la stessa root di prova e gli stessi moduli. Congelare l’immagine Ethernet, le due identità MAC e le associazioni PHY, crediti, maschere, ring e coalescenza. Se il riferimento è C2 con C0 base, verificare TX 64, una coda RX e RX/TX 250/0 µs su GE0. Conservare il 7042 su INTx e SATA a 0/0. Non introdurre ETH-T0, SATA-00, altri parametri, modifiche al RAID o prove Samba nello stesso confronto.

L’unica variabile è il DTB. Sequenza controllo r4 → SATA-01 → controllo r4, indicando con r4 il **DTB** originale. Prima di ogni avvio confrontare SHA-256 di kernel, DTB personalizzato, moduli, root e contenitore attesi con quelli del banco. Non avviare le fixture sintetiche del laboratorio. Tenere privati indirizzi, immagini e identificativi.

- Verificare backup ripristinabili. Rimuovere fisicamente, a NAS spento, dischi e supporti di produzione. Root e dischi di prova devono escludere autoassemblaggio MD e montaggio automatico. Identificare i supporti per ruolo e percorso, mai per il solo nome Linux.
- Confermare la coppia di recupero per quel dispositivo e la root USB associata, le riletture e le regioni protette. Verificare con il [preflight del kit](../../../../../kit/README.md#check-the-nor-footprint-offline) la specifica procedura inclusa la [differenza di riempimento](../phase2.md) e provare il ritorno con i supporti di prova. Il percorso di recupero QNAP documentato riguarda il firmware. I dati richiedono protezione separata. In caso di dubbio rinviare la finestra.
- Registrare operatore, inizio e fine, identificativo prova, revisione PCB e revisioni dei controller, ambienti di controllo, baseline di errori e temperatura, allarmi e consenso al ritorno. Ripetere i controlli di identità e salute al cambio di DTB e prima del rientro.

## Sequenza di osservazione

| Passo | Cosa verificare | Criterio di prosecuzione |
|---|---|---|
| 1 · senza dischi | DTB effettivo, proprietà pinctrl del nodo SATA, MPP20–23 su GE1 con diagnostica supportata, PHY e identità GE0/GE1, rami PCIe e protezioni NOR | La sola variazione è la rimozione delle richieste ausiliarie del nodo SATA. Nessuna scrittura diretta ai registri |
| 2 · associazione | Stato driver del nodo integrato e di entrambi i PHY, enumerazione porte e vettori IRQ. Controllare separatamente 7042 e 6282 | Il 7042 resta associato con quattro porte. Il candidato deve aggiungere l’host SoC a due porte senza togliere GE1. Il binding dei soli PHY è insufficiente |
| 3 · LAN | Carrier, velocità e contatori prima e dopo trasferimenti sintetici verificati in entrambe le direzioni, vincolando il percorso prima a GE0, poi GE1, poi entrambe | Due link a 1 Gb/s, percorsi effettivi confermati, SHA-256 integri, nessun errore o cambio di link |
| 4 · posizione singola | A macchina spenta fra prove, un solo disco noto. Provare una presa posteriore alla volta, poi una baia alla volta. Annotare posizione, antenato sysfs, indice locale del controller, link, NCQ, errori, LED, SHA-256 dopo rilettura | Due porte SoC distinte per le prese, quattro porte PCIe distinte per le baie. Registrare un esito difforme. Un LED o il nome sdX non provano il cablaggio |
| 5 · due link | Due dischi di prova, carico di lettura prima su un solo percorso, poi sull’altro, infine simultaneo. Controllare separatamente errori, reset e digest. Ripetere con carico incrociato sulle baie e sulle due LAN | Nessuna perdita di porte, variazione imprevista di identità o integrità. Valutare eventuale contesa rispetto ai controlli con identica offerta |
| 6 · rientro | Ripristinare il DTB e la coppia iniziali. Verificare impronte, pin e PHY, porte, ritorno all’associazione iniziale, entrambe le LAN, servizi, ventilazione, LCD, temperatura, supporti e digest | Dichiarare esito e stato di ripristino prima della chiusura. Mantenere separati i supporti di produzione fino all’accettazione dell’operatore |

Arrestare il carico per digest discordante, errori o reset ATA, regressioni di rete, allarme termico, perdita di controllo o telemetria, autoassemblaggio o mapping difforme. Conservare la finestra interrotta. Tornare al controllo tramite il percorso già verificato. Non procedere con ulteriori prove invasive in presenza di anomalie.

Per ogni blocco conservare le osservazioni separate per `pcie_7042` e `soc_kirkwood`, porta locale se verificata, intervallo monotono, byte offerti, completati e verificati, cause delle esclusioni e valori mancanti. Un IRQ host condiviso fra porte non determina il numero di completamenti di una porta. Non pubblicare identificativi dei supporti o degli indirizzi reali.

## Eventuale acquisizione passiva per la gara MAIN–ACK

Tenere **distinta da SATA-01** la futura indagine sul solo 7042. In modalità 0/0 non si esercita la dipendenza dal conteggio COAL. Conservare il controllo e osservare passivamente in una finestra autorizzata gli ingressi IRQ, l’esito e il ritiro per porta, le fasi di inattività, gli errori e gli eventuali timeout già disponibili. Per discriminare le ipotesi su B servirebbe una successiva prova separata su supporti di test, con documentazione del silicio o visibilità indipendente dell’arrivo della seconda risposta tra MAIN e ACK HC. Non attivare alcuna soglia come parte del confronto DTB.

Per un’eventuale futura acquisizione strumentata correlare le **letture già effettuate** di MAIN, il valore della scrittura ACK, gli indici CRPB disponibili, la porta, il tag pseudonimo con generazione, il ritiro e l’eventuale secondo ingresso. Dichiarare risoluzione e costo della sonda e controllare un intervallo di quiete sufficiente oltre la seconda scadenza con osservatore indipendente. Una terza operazione, un IRQ residuo o il recupero per timeout possono mascherare lo stallo. Una scrittura MMIO temporizzata non fissa l’istante elettrico dell’ACK. Due completamenti visibili al software non dimostrano che il contatore abbia conservato il secondo arrivo. In assenza di tale osservabilità lasciare aperte entrambe le ipotesi.
