# Consegna Astra A · K6.0–K6.2

**Decisione** — Conservare C2 64/64/64 per i confronti con budget NAPI 64. Nessuna promozione sul NAS. K6.3 attende la cronologia fisica e una nuova sessione indipendente. Questa scheda fotografa la chiusura prima di ML-03 e prima del nuovo ciclo CESA incrementale.

## Tre risposte

1. **Carichi mai visti.** In ML-01 il miglior fisso è C2. Sulla famiglia intermittente riservata le 144 astensioni sono coerenti con il limite ideale dello 0%. Sono 16 sequenze future distinte. In validazione il limite è 0,001325%. Le sei opportunità dipendono da una sola sequenza. La [diagnosi](https://github.com/LoreXaI/Revival-OS/tree/fb5bef5daa0a9059251bd892900b46a2f67f2681/tools/kirkwood-policy/diagnosis) sulle soglie riguarda solo sviluppo e validazione. In ML-02 l'albero raggiunge il massimo statico per scenario sui cinque casi riservati, 0,524% medio prima dei costi della scelta. Fallisce però in validazione su NFS libero, con callback di 138,56 µs oltre il limite di 107,232 µs. Nessuna politica adattiva promossa.
2. **Istante del riarmo.** Le posizioni 0/50/100% della scrittura lasciano invariato il confronto CPU dei profili congelati ML-02. In SIM-06 spostare il solo riarmo cambia il p95 TX in 6 gruppi su 81 di 398 o 523 ns. A fase 400 µs spostare invece la lettura MAIN da 0 a 50% cambia il delta CPU mediano C2 meno C1 da +8,88 a −6,40 µs. In 864 triple del [modello del produttore](producer/README.md), cambiare costo del worker a fase bloccata non inverte la preferenza. Fissando il riferimento RX sul software o sull'hardware, le inversioni sono 6/108 per riferimento e di segno opposto. Sono sensibilità sintetiche.
3. **Beneficio SMB.** A READ identica da 120 KiB il passaggio software → CESA è documentato. Non è identificabile la frazione del salto storico da 1,17 a 2,54 MiB/s dovuta al provider. Cambiano anche la taglia e la segmentazione. A 128 KiB manca il corrispondente braccio dati hardware. Anche la differenza di pause tra 8 MiB e 256 KiB rimane senza scomposizione causale. Il [modello READ](sim06/SIM06.md) riduce l'errore assoluto a 256 KiB da 6,80 e 12,80 s a 1,40 e 0,20 s. Una semplice proporzione è competitiva. A 8 MiB limitato l'errore sale da 0,20 a 2,50 s e il segno del cambiamento di throughput aggregato è errato in entrambi i regimi.

## Sei lotti di B

Ethernet `389ded37b221669903200be7f369efce8482325c`, cartella docs/evidence/v1.91-rc1/k5-exchange. Samba `9131d2989d3b01e17fb86486ccf0ddc3f273c942`. [Riepilogo verificabile](examples/provider/manifest.json) con digest di ogni lotto e conteggi dei mancanti. Su 42 record, 42 importati, zero scarti strutturali o duplicati, 35 successi, quattro timeout con prefisso verificato, un arresto e due acquisizioni senza telemetria. Sei dei 50 record TCP senza continuità verificata restano fuori dai delta. Tre provider ignoti. Distinguere le 21 attribuzioni software verificate per configurazione, le 12 CESA sui messaggi interi, le cinque CESA confermate e un fallback. I contatori di controllo non provano il provider dei dati.

Nel preflight AF_ALG a 120 KiB ci sono 136 messaggi da 122.960 B e un residuo da 65.616 B. A 128 KiB, 128 messaggi da 131.152 B ricadono sul software oltre il limite osservato di 131.072 B. I controlli piccoli possono restare hardware. La copertura delle finestre temporali si riferisce ai messaggi interi sulla connessione. Non c'è attribuzione temporale a ogni PDU.

| Domanda simultanea a READ 120 KiB | Coppie temporali ammesse | Incremento SMB in MiB/s |
|---|---:|---:|
| SMB solo | 3 | 2,430–2,711 |
| NFS offerto a 8 MiB/s | 3 | 1,863–2,291 |
| NFS libero | 2 | 1,207–1,422 |

Intervalli min–max sulle coppie complete. Esclusi arresto o confronto incompleto. La selezione dei soli successi può distorcere il risultato sotto carico libero.

- **s12** — Sei finestre da 48 MiB SMB ciascuna. A 100 Hz, mediana del worker da 146,875 a 64,375 ms/MiB, risparmio per coppia 55,14–56,56%. NFS effettivo in MiB da 480 a 475, da 475 a 469 e da 475 a 474. Il sistema occupato cala di circa 4,7–7,4 punti. I fault minori del worker aumentano. Evitare di normalizzare il sistema per i soli byte SMB.
- **s13** — Otto GET diagnostici, osservatore acceso o spento. CPU del thread GnuTLS sui dati da 129,49 a 41,88 e da 129,26 a 41,82 ms/MiB. Tempi inclusi nel lavoro del processo, non sommabili. Clock client, thread e contatori del NAS restano separati. La differenza del tempo di sistema occupato con e senza sonda varia da −310 a +1.050 ms su coperture differenti.

## Revisione e riferimenti

[Guida e comandi di riproduzione](README.md). Rieseguiti i confronti in cartelle pulite, inclusi i 13 digest storici. 771 run, 257 triple, 251 interamente riuscite. Sette gruppi conservativi. Tutti i 1.045 oggetti originali per ciascuna delle due basi SIM e policy e i 919 della base SATA mantengono le stesse impronte. K5 e la riserva s3 restano esclusi dal fit. I dataset completi sono conservati esternamente con SHA-256. Verificate le build wiki strict online e offline dei tre worktree, più la copia con pagina K6.

| Riferimento | Risultato |
|---|---|
| Protocollo 4c63272344a972e69fc3bb9888a64966bdbdfc1b e motore 19cd810b9889dd8fa4da3cf3ac3046dc98fced6c | Contratto, esempi avversi e cronologia |
| Evidenze c2403f3146e865f13e501bf7e735fe12d531b3e0 | 97 test SIM, 243 replay Ethernet, 56 applicativi, 2.592 sensibilità del produttore |
| SATA e59c357c24b91d59f337e7b0a034f603fa247321 | Nove test, 8.704 operazioni simulate, 960 casi ACK inclusi i 32 pendenti su 480 dell'alternativa |
| ML-01 fb5bef5daa0a9059251bd892900b46a2f67f2681 | 4.608 simulazioni, 1.152 confronti, diagnosi separata, nessuna estensione |
| ML-02 0a2005424135a423e7c2c3cc8c48110efdad6287 | 14 test mirati, 9.504 coppie differenziali host, 6.912 bracci, 2.050 esclusioni |

La revisione incrociata ha verificato il bilancio temporale sul singolo core, gli split, la selezione precedente alla riserva, i digest e il perimetro del provider. Solo il 7042 risulta associato sul banco r4. La coincidenza MD/membri nelle 30 finestre storiche a manutenzione inattiva non vincola check o rebuild. SATA-01 rimane una prova DTB reversibile offline. Cablaggio eSATA e doppia LAN da qualificare separatamente. Nessuna promozione S2–S4.

**Unica misura futura per B** — Una cronologia ETH-T0 sincronizzata per correlare produzione e completamento TX con ultima lettura MAIN, esito di completamento NAPI e scrittura di riarmo per poll. Includere perdita dei campioni e costo OFF/ON. La traccia richiede un orologio comune verificato e una nuova sessione riservata.
