# RC-INT-01 v2 · distinta A prima della build congiunta

Base pulita e identica al remoto al G0, candidate/1.91 `71e19781e4201df817714b7ea17e2b5a3f271e82`. La r4 storica è descritta da `8e196b60a6d73fac3d5d5e93a74d8785533a9250`. L'avvio di servizio r4+C2+C0 richiede nuova identificazione da B. Cambio root e rimozione C0 impediscono di attribuire al solo driver il passaggio a R0.

| Sorgente | Delta e dipendenza | Destinazione, prova e ritorno |
|---|---|---|
| 1eb5991 e 31ce9ea già in 71e1978 | Linux 6.12.119 TS-419P+ fino a 0009, contabilità 0008 prima della profondità check 0009 | Conservare MD LCD originale su R0/H/R1. Controllare config, moduli, tick zero, perimetro check e matrice guest. Rientro con coppia completa e p1 originale |
| 8e196b6..71e1978 | Delta residente buildroot/full-system e asset ui/phase4 sulla p1 r4 verificata. Avvio a freddo, protezione, supervisione, recupero, volumi, avanzamento e dashboard. Fixture, generatori e documenti soltanto host | Tutti i profili. Controllare file estratti, avvio e regressioni. Ritorno p1 verificata mantenendo separati p2, GPT e dati |
| 8862a08a48305f1b35a0b4e94f209da9ad6551fb, nessun delta al G0 | manifest.json da tools/ethernet-consolidation. Da 389ded37b221669903200be7f369efce8482325c C1.patch poi C2.patch, OFF | R0 64/64/64, RX/TX attesi 250/0 µs. Orion, NAPI, DMA e ARM. Rientro alla coppia storica di servizio |
| stesso 8862a08 | R0 poi H1…H4 nell'ordine del manifesto. U1…U7 autonomi per review Linux, non sovrapporre alla serie Revival | ETH-H, anomalie OOM, DMA, timer e riarmo. Rientro R0 |
| 29214f170259a58575da8ffac3a038b355db3cd1 via 8862a08 | ETH-H poi H-to-R1.patch. Cache teste SKB se contesto idoneo | R1, geometria e fallback, prova fisica obbligatoria se sicura. Rientro ETH-H, poi R0 |
| 69f765eca8aa67ee07dc12d0590006484b780ba4 | X0 = R0 con MD risolto da Kconfig. X1 rispetto a X0 solo CONFIG_ASYNC_TX_DMA=y. S0 fisso | Separati. Config, wrapper, moduli propri, root e rescue, 12 geometrie ARM926 per variante, fallback, aggiornamento e ritorno. Rientro R0 con moduli R0. Nessun uso nella finestra Ethernet |
| 174b2cfd0d7ae93f27d7656d7f0de9072908ad67 | QK-01, acquisizione guest e replay per membro | Solo banco offline, nessun payload firmware |
| 138d4fc84636ec1a53ae347e3f36a475d4835ae0 | Storia Samba, inclusi arresti. Solo serie minima approvata B per S1 a READ 8 MiB e porzioni interne 120 KiB, provider da verificare | Scambio separato. S0 controllo e ritorno, prove codice/loader, errore, integrità e servizi. Nessuna sonda nelle misure di costo |

Esclusi C0, ETH-T0, MEM-T0 e istogrammi per non introdurre costo di diagnosi. R1B, Page Pool, C3, altri crediti e nuove coalescenze cambierebbero il confronto. Esclusi P1, stream32 autonomo e READ esterno da 120 KiB perché varianti di Samba diverse. Nessuna taratura sulle riserve, ML, SATA-01, SIM-07, modifica dello scheduler o estensione hardware. Nessuna promozione prima di review congiunta e banco.
