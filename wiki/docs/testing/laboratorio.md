# Laboratorio e ricerca

**TS-419P+ · 20 dicembre 2026.** Il registro segue le ricerche verso la 1.91. Per il sistema distribuito consultare la [qualifica della 1.90](v1.90.md). Il [metodo di laboratorio](metodo-laboratorio.md) spiega quali conclusioni si possono trarre da ciascun ambiente.

Le prove sul NAS, i controlli funzionali in QEMU e le stime del simulatore hanno scopi diversi. Le righe collegano il dossier alla revisione esaminata. Le campagne in corso riportano solo risultati già documentati.

## Ethernet e allocazione RX

| Campagna e fonte | Stato e ambiente | Risultato e decisione | Condizione per proseguire |
|---|---|---|---|
| [ETH-01](https://github.com/LoreXaI/Revival-OS/blob/389ded37b221669903200be7f369efce8482325c/docs/evidence/v1.91-rc1/kernel-mv643xx-physical.md) | Archiviata · Host e modello IRQ | Con il riconoscimento ritardato una simulazione riproduce sette rientri senza lavoro su otto invocazioni. Un’altra ipotesi produce una sola invocazione. La causa hardware resta aperta. | Tracciare maschera, causa e riarmo nello stesso ciclo prima di riusare l'ordine degli accessi. |
| [ETH-05A](https://github.com/LoreXaI/Revival-OS/blob/389ded37b221669903200be7f369efce8482325c/docs/evidence/v1.91-rc1/kernel-mv643xx-physical.md) | Archiviata con arresto · TS-419P+ | Quattro trasferimenti brevi integri. Il guardiano termina dopo 9,9 s del primo carico sostenuto. La causa esatta non è registrata. | Registrare l'esito del guardiano e gli IRQ non gestiti anche all'arresto. |
| [ETH-05B](https://github.com/LoreXaI/Revival-OS/blob/389ded37b221669903200be7f369efce8482325c/docs/evidence/v1.91-rc1/kernel-mv643xx-physical.md) | Archiviata con arresto · TS-419P+ | In quiete 2.143 IRQ in 2,03 s per 25 pacchetti. Interrotta la prova breve. Nessuna finestra sostenuta. | Richiedere avanzamento e quiete verificabili prima del carico. |
| [C1/C2](https://github.com/LoreXaI/Revival-OS/blob/389ded37b221669903200be7f369efce8482325c/docs/evidence/v1.91-rc1/kernel-mv643xx-c-series-results.md) | Consolidamento · TS-419P+ con C0 | C2 con sonde resta il riferimento storico a RX/TX 250/0 µs. Il controllo R0 usa crediti 64/64/64 e sonde spente. | Misurare R0 a root invariata. Separare ingressi RX, TX e operazioni di refill. |
| [MEM-01](https://github.com/LoreXaI/Revival-OS/blob/8862a08a48305f1b35a0b4e94f209da9ad6551fb/wiki/docs/testing/ethernet-mem01.md) | Qualifica in corso · Fixture ARM e piano sul NAS | ETH-H isola le guardie e R1 la scelta dell'allocatore. R1B e Page Pool restano fuori. Non attribuire a R1 il beneficio delle guardie. | Chiudere la sequenza R0, ETH-H, R1, ETH-H, R0 con misure RX e TX appaiate. Una sola salita non decide l'adozione. |

## Servizi e integrazione

| Campagna e fonte | Stato e ambiente | Risultato e decisione | Condizione per proseguire |
|---|---|---|---|
| [SMB/CESA](https://github.com/LoreXaI/Revival-OS/blob/138d4fc84636ec1a53ae347e3f36a475d4835ae0/docs/evidence/v1.91-rc1/smb-closure-results.md) | Consolidamento · Listener isolato sul NAS | Nei diagnostici le READ piene automatiche da 8 MiB passano al software. A 120 KiB i messaggi dati osservati usano CESA. Non dedurre il provider dalle sole IRQ. | Verificare il pacchetto S1 col massimo READ invariato e attribuzione separata dai costi senza sonda. |
| [S1](https://github.com/LoreXaI/Revival-OS/blob/2585177c3138561cf1ae0c77b980ac81a8328055/wiki/docs/testing/smb-s1.md) | Qualifica in corso · Pacchetto e prove ARM | Un solo messaggio autenticato, porzioni interne TX da 120 KiB. S0 predefinito. Il caricamento della libreria da solo non prova l'intervento hardware. | Confrontare S0 e S1 sul medesimo avvio e ripristinare S0 prima del cambio di kernel. |
| [RC-INT-01](https://github.com/LoreXaI/Revival-OS/blob/8749da7f210011050a734c7de2965ce50638701d/wiki/docs/testing/rc-int-01.md) | Consegna G2 · Laboratorio e integrazione | 36 casi MD, 8 avvii USB essenziali, 4 rollback. Corretto il crontab incompleto. Arresti NFS in emulazione seguiti da due coppie complete. Causa aperta. | Alla chiusura del banco integrare i lotti fisici, gli arresti, il rientro e le decisioni per componente e combinazione. |

## Simulazione e politiche

| Campagna e fonte | Stato e ambiente | Risultato e decisione | Condizione per proseguire |
|---|---|---|---|
| [QK-01](https://github.com/LoreXaI/Revival-OS/blob/174b2cfd0d7ae93f27d7656d7f0de9072908ad67/wiki/docs/testing/qk01.md) | Permanente · Guest ARM926 e simulazione | Il ponte acquisisce le operazioni per membro dopo la ripartizione MD. Una seconda espansione RAID duplicherebbe il lavoro. | A ogni modifica agli ingressi verificare identità, conteggi, completamenti, barriere e residui. |
| [SIM-06](https://github.com/LoreXaI/Revival-OS/blob/ee95a8b1243a0d8f0f71a6054ba265b4a4733552/tools/kirkwood-sim/k6/HANDOFF-A6.md) | Conservata · Confronto fra simulazione ed evidenze | A 8 MiB con NFS limitato l'errore di pausa sale da 0,20 a 2,50 s. Il modello non spiega il segno del delta aggregato. | Separare cadenza, dimensione effettiva, costo del produttore e domanda concorrente. |
| [SIM-07](https://github.com/LoreXaI/Revival-OS/blob/174b2cfd0d7ae93f27d7656d7f0de9072908ad67/tools/kirkwood-sim/qk01/calibration/README.md) | Pianificata · Interfacce di calibrazione | Nessun aggiornamento automatico dei coefficienti. K5 e le riserve indipendenti restano congelati. | Richiedere campioni separati, miglioramento predittivo verificato, regressioni su campagne passate e profilo ripristinabile. |
| [ML-01](https://github.com/LoreXaI/Revival-OS/blob/73a727824138d6410ce479260c6f961c47977ed6/tools/kirkwood-policy/diagnosis/README.md) | Chiusa · Simulazione | 144 astensioni su 144. Vantaggio ideale in validazione 0,00132519% rispetto a C2. Conservare il criterio e i casi negativi. | Calcolare prima il vantaggio teorico. Solo un dominio nuovo con margine sufficiente giustifica altro addestramento. |
| [ML-02](https://github.com/LoreXaI/Revival-OS/blob/73a727824138d6410ce479260c6f961c47977ed6/tools/kirkwood-policy/ml02/README.md) | Chiusa · Simulazione | 384 terne. Risparmio CPU simulato dell'albero 0,524% su cinque carichi nuovi e vincolo di durata violato in validazione. Resta 64/64/64. | Richiedere beneficio ulteriore rispetto al miglior fisso e rispetto dei limiti di latenza. |
| [ML-03](https://github.com/LoreXaI/Revival-OS/blob/73a727824138d6410ce479260c6f961c47977ed6/tools/kirkwood-policy/ml03/README.md) | Chiusa · Host e simulazione | 10.000 replay. Turni TX da 32 riducono le chiamate, ma il guadagno medio sul test è 0,288% e la sezione critica massima cresce in 376 episodi su 500. Resta 16. | Ricalibrare il costo osservato prima di aumentare la scala. Misurare anche le code. |

## Storage e DMA

| Campagna e fonte | Stato e ambiente | Risultato e decisione | Condizione per proseguire |
|---|---|---|---|
| [XOR-DMA-01](https://github.com/LoreXaI/Revival-OS/blob/69f765eca8aa67ee07dc12d0590006484b780ba4/wiki/docs/testing/xor-dma-01.md) | Prova fisica pendente · Build e guest | X0 e X1 distinguono la configurazione MD dal selettore DMA. Il ripiego software con zero canali non attesta offload. I kernel di integrazione non hanno loop. | Preparare due profili col supporto loop, RAID5 su fixture e prova di completamento XOR. Separare da RAID1 e dalle misure Ethernet. |
| [SATA-01](https://github.com/LoreXaI/Revival-OS/blob/610c292ea8ada622f184970c5bdf1729f4715460/docs/evidence/v1.91-rc1/sata-mv/phase2.md) | Ricerca attiva, prova rinviata · DTB e piano | Togliere la richiesta dei gruppi MPP20–23 al SATA preserva la descrizione delle due Ethernet. Rimane da verificare la destinazione fisica delle porte. | Dopo il consolidamento, provare le eSATA preservando GE1 e le quattro baie del 7042. Isolare la coalescenza. |

## Evidenze consultabili senza rete

[Registro in JSON](evidence/laboratorio/v1/campagne.json) · [Manifesti di S1, QK-01, XOR e integrazione](evidence/laboratorio/v1/lots.json) · [Provenienza e metodo](evidence/laboratorio/v1/manifest.json) · [Impronte SHA-256](evidence/laboratorio/v1/SHA256SUMS.txt)

Gli estratti permettono di consultare gli esiti e identificare il materiale originale. Per ricalcolare costi, errori o distribuzioni occorrono i dati e i protocolli delle singole campagne. Per controllare una fonte da un clone contenente la revisione indicata, confrontare con il manifesto il risultato di `git show COMMIT:PERCORSO | sha256sum`.
