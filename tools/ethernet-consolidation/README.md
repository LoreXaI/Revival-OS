# Ethernet e MEM-01 · dossier di integrazione

**Raccomandazione di A** — usare C2 senza sonde come controllo del prossimo banco, portare le correzioni funzionali di ETH-H in review autonoma e misurare R1 contro ETH-H. La candidata resta invariata. Il punto di partenza è [r4-firmware](https://github.com/LoreXaI/Revival-OS/tree/8e196b60a6d73fac3d5d5e93a74d8785533a9250). L'applicabilità alla [candidata 71e1978](https://github.com/LoreXaI/Revival-OS/tree/71e19781e4201df817714b7ea17e2b5a3f271e82) riguarda le sorgenti del kernel e la ricetta confrontate. Nessun aggiornamento della candidata, modifica al DTB o rilascio.

| Categoria | Scelta | Evidenza decisiva o condizione |
|---|---|---|
| Pronto per review | C1 → C2, R0 OFF | TX 64 in turni da 16, RX secondo budget NAPI nominale 64, refill 64 tentativi. RX/TX 250/0 µs ereditati. A NFS libero su C2+C0 mediana 53,36 IRQ/MiB contro 58,41 su r4+C0 e 73,98 su C1+C0. Il risultato non si estende automaticamente a OFF |
| Pronto per review | ETH-H, priorità a U1, U3 e coppia U5/U6 | Ripresa OOM, durata dei timer e ciclo DMA. U2 richiede verifica del contesto a budget zero. U4 e U7 restano precauzioni. Il refactoring H4 serve alla comparabilità con MEM-01. [Analisi Linux e diff autonomi](upstream/README.md) |
| Subordinato al banco | R0 → ETH-H → R1 | R1 sposta la scelta della testa SKB sulla cache NAPI nel contesto ammesso. Restano frammento, map, unmap e pubblicazione. Il risparmio medio M1 del 5,79% sui 51 casi centrali di test ammessi deriva interamente dai prezzi imposti. Beneficio fisico rispetto a H ignoto |
| Subordinato al banco | R1B e sonde temporanee | Valutare il predicato fuori ciclo solo con distribuzione dei refill e costo della sonda. Nessuna promozione dalle sole 99 parole ARM su 16 successi. [Piano con B](bench/README.md) |
| Escluso | R2, R3, R4-frag e R4C | Nessuna configurazione Page Pool supera tutte le 71 tracce ammissibili. Riaprire con taglia e durata congiunte, misure dei costi DMA e margine RAM. R4-frag è una variante di MEM-01 |
| Escluso | ETH-05, C3, turno 32, coalescenze alternative, politica ML | Arresti IRQ, tetto di lavoro differente, maggior permanenza sotto lock, deriva dei controlli o margini insufficienti. Richiedere progressione dimostrata e miglioramento robusto su carichi e code di latenza prima di riaprire |
| Solo laboratorio | C0, ETH-T0, MEM-T0 e istogrammi | Separare costo della build dal costo della cattura. L'immagine finale va qualificata con tutti gli strumenti spenti |

## Indice delle prove

- [Ricostruzione e controlli](BUILD.md) · [Manifest ordinato](manifest.json) · [Build ARM](arm.json) · [Serie di scheda e immagini storiche](inventory/README.md).
- [Review di correttezza, geometria e casi limite](guards/README.md) · [Riscontri host](guards/host.json) · [Confronto storico C2/Orion](c2.txt).
- [Decisioni quantitative, dispersione, perdite e casi esclusi](review/README.md) · [Ricalcolo](review/score.json). Le serie ML, MEM-01 e la riserva K5 rimangono congelate.
- [Sonde e contratto Page Pool](lab/README.md) · [Matrice congiunta](bench/README.md) · [Scheda da completare con B](bench/decision.json) · [Condizioni di recupero](inventory/RECOVERY.md).

Le verifiche di questa consegna sono offline. I risultati NAS provengono dalle campagne indicate e le prove ARM926 in QEMU restano funzionali. ETH-H designa le guardie Ethernet. SMB-H è l'eventuale backend hardware di B. Nessun verdetto sul finalista Samba è anticipato qui.
