# Ethernet Kirkwood e MEM-01

**Stato sperimentale, review offline.** Sul TS-419P+ il controllo proposto è C2 senza sonde, con recupero TX fino a 64 descrittori, budget RX NAPI ordinario di 64 e fino a 64 tentativi di refill. Il turno interno TX è di 16 descrittori. La coalescenza RX/TX resta a 250/0 µs. Queste impostazioni sono già nel riferimento. Il ramo non modifica la candidata.

Il [confronto dei profili RAID e DMA](xor-dma-01.md) usa lo stesso riferimento Ethernet C2 per isolare il cambiamento nello storage.

## Quale confronto risponde alla domanda

| Domanda | Confronto necessario |
|---|---|
| Quanto incidono i contatori? | C2 con C0 contro C2 senza C0 sulla stessa build e sullo stesso stack di servizi |
| Il driver riprende il refill dopo un errore e chiude le mappature? | R0 contro ETH-H. Ripetere i test sul driver Linux originale prima di una proposta upstream |
| Conviene l'allocatore NAPI? | ETH-H contro R1, a byte e distribuzione dei frame uguali |
| Conviene scegliere il percorso una sola volta per turno? | Istogramma dei refill e, se giustificato, R1 contro R1B |
| Un altro backend Samba cambia il risultato? | Driver selezionato con entrambi gli stack. Ripetere su R0 se cambia il ritmo TX |

Le campagne fisiche Ethernet hanno confrontato r4, C1 e C2 con C0. I costi previsti per R1 dipendono dai coefficienti della simulazione. Tutti gli effetti sulla disponibilità CPU, sulla RAM e sulla latenza dei servizi restano da qualificare con le sonde spente.

Il nome r4-firmware identifica la base storica. R4-frag indica l'esperimento con due frammenti di pagina. ETH-H comprende le guardie del driver Ethernet. SMB-H indica l'eventuale backend hardware incrementale. Il Page Pool resta in archivio fino a misure congiunte di taglia dei frame, vita e riuso delle pagine.

## Materiali per la review

- [Decisione e dati delle campagne](https://github.com/LoreXaI/Revival-OS/tree/experimental/ethernet-consolidation/tools/ethernet-consolidation)
- [Ricostruzione e rimozione delle patch](https://github.com/LoreXaI/Revival-OS/blob/experimental/ethernet-consolidation/tools/ethernet-consolidation/BUILD.md)
- [Confronto Linux originale e mainline](https://github.com/LoreXaI/Revival-OS/tree/experimental/ethernet-consolidation/tools/ethernet-consolidation/upstream)
- [Matrice con Samba](https://github.com/LoreXaI/Revival-OS/tree/experimental/ethernet-consolidation/tools/ethernet-consolidation/bench)
- [Riferimenti di recupero](https://github.com/LoreXaI/Revival-OS/blob/experimental/ethernet-consolidation/tools/ethernet-consolidation/inventory/RECOVERY.md)

Il driver è integrato nel kernel. Una root USB alternativa non cambia il driver in esecuzione. La ricostruzione di laboratorio produce immagini di confronto. L'installazione richiede la successiva revisione comune e la verifica degli artefatti di ritorno sul dispositivo previsto.
