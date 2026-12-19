# Qualificazione futura S0–S4

Piano offline della [fase 3](phase3.md). Nessuna prova fisica SATA avviata. La sessione Ethernet C2 ha l’esclusiva. Né la raccolta di campioni né la riprogrammazione del dispositivo fanno parte di questi strumenti.

## Separare le modifiche

| Stadio | Unica variabile da isolare | Condizione di uscita |
| --- | --- | --- |
| S0 | Driver originale r4, coalescenza A 0/0, INTx e NCQ originali | Ripetibilità fra avvii. Identità e topologia confermate. Integrità, servizi e ritorno verificati |
| S1-off | Solo [SATA-00](driver-review.md) con diagnostica spenta | Confrontare con S0 anche l’impronta del modulo e il costo delle diramazioni residue |
| S1-on | Stessa patch con diagnostica attiva, A invariato | Verificare invarianti del parser e valutare costo dell’orologio e dei contatori prima di interpretare i tempi |
| S2 | Modulo originale al primo caricamento con una coppia nativa B–E, confrontato con S0 | Prima risolvere la [finestra MAIN–ACK](phase3.md). Richiedere margine fisico, nessuna perdita di progresso o regressione dei servizi. Rientro ad A |
| S3 | Eventuale patch ai completamenti, da sola su S0 | Giustificare prima il costo, estendere il differenziale a tag interni, lotti incoerenti e recupero errori |
| S4 | Eventuale patch EDMA, da sola su S0 | Misurare prima il costo per transizione, mantenere barriere, sincronizzazione DMA, flush, timeout e workaround |

S3 e S4 restano ipotesi. La configurazione sysfs per controller SATA-02 è un filone distinto da S2. Nessun cambio a caldo. Anche il kernel con tracciamento IRQ-off della fase 2 ha una baseline separata.

**SATA-01 resta indipendente.** Usare per tutti gli stadi sopra il DTB r4, con GE1 su MPP20–23 e i due rami PCIe. Per il recupero del SATA del SoC ripartire da S0 e seguire il [protocollo dedicato](phase2.md). Escludere port multiplier e membri di produzione. Non trasferire numeri di host, IRQ Linux o nomi dei dischi fra avvii.

## Compatibilità con Ethernet C2

[compat.py](sim/compat.py) confronta copie archiviate di r4 OFF e C2 con C0 base della [serie C](https://github.com/LoreXaI/Revival-OS/blob/3d40776c54bf49a00fc706f52dc1fc9c4d3e793c/docs/evidence/v1.91-rc1/tools/ethernet/c-series-qualification.md). La verifica è separata dai test riproducibili pubblici. Richiede Python 3.11+, fdtput e una directory privata di copie, senza accesso al banco Ethernet. Ciascuna cartella `images/<stadio>` contiene `.config`, `vmlinux.symvers` e `zImage`. Le cartelle `pair-<stadio>` seguono il formato del kit, con manifesto SHA-256, uImage e RootFS1. Gli stadi sono `r4-off` e `c2-c0-base`.

```sh
python3 -B sim/compat.py "$COPIE"
```

Entrambe le coppie hanno superato la verifica dei manifesti, formato, CRC e indirizzi della uImage. Le zImage distinte coincidono con le impronte di controllo pubblicate. Identici configurazione, file con 6.301 export, DTB e RootFS1. La sostituzione dei due MAC su una copia temporanea riproduce il [DTB sintetico LCD r4](../../../../kernel/experiments/sata-mv/README.md) byte per byte. Quindi rimangono inalterati i due MAC nel DTB originale, i relativi PHY, GE1, i ponti PCIe e il pinmux r4. Il 7042 è enumerato da PCIe. Il DTB da solo non ne certifica le quattro porte, lo stato dei link o la compatibilità a runtime di un modulo ricompilato.

Al banco fissare uno stesso kernel Ethernet per l’intero blocco di confronti. Iniziare con r4. Solo dopo l’accettazione di C2, ripetere S0 sul kernel C2 scelto, poi lo stadio SATA selezionato con lo stesso profilo MAC. Non confrontare S0 r4 OFF direttamente con S2 C2+C0 come se la sola variabile fosse SATA. Un diverso kernel C2 richiede la propria impronta e verifica. Mantenere invariati ring, coalescenza di rete, cifratura, workload e immagine MD B. Verificare entrambe le LAN con traffico simultaneo e separato, oltre a enumerazione, antenato PCIe, indice locale, NCQ, velocità e presenza delle quattro porte. Per distinguere l’effetto dell’osservatore usare in seguito un controllo a pari diagnostica.

## Condizioni per la finestra fisica

1. Concordare il rilascio del banco e ottenere l’esclusiva. Verificare immagini di ritorno, copie dei dati, tabella MTD e [differenza storica nel riempimento](phase2.md). Tenere fuori i supporti di produzione. Confermare il controller e la revisione con il censimento corrente. Annotare la mappa effettiva di baie e porte.
2. Partire da S0, controllare più avvii e poi eseguire S1. Una sola lettura di riferimento per i contatori host duplicati su più porte. Acquisire separatamente IRQ per vettore, eventi spurii, tempo IRQ-off, profondità e lotti, tempi di stop, CPU/GiB su dischi e MD, continuità del servizio e SHA-256. Usare gli [otto scenari della fase 2](phase2.md#finestre-prestazionali-su-supporti-dedicati). Documentare la risoluzione dei clock e la quantità di lavoro verificato.
3. Per valutare S2 chiarire la semantica del contatore alla conferma tramite documentazione o una prova strumentata dedicata. Prima riprodurre le due porte con il profilo A. Verificare su supporti di prova la conclusione indipendente di entrambe le richieste, con quiete successiva e sorveglianza separata. Registrare ritiri per porta, eventuali ingressi tardivi e timeout. L’assenza di uno stallo in una finestra non dimostra che l’arrivo si sia sovrapposto all’ACK.
4. Se giustificato, iniziare da B 2/50 e alternare gli avvii con A. Aggiungere C solo con gruppi a distanza superiore a 50 µs, D con lotti più numerosi, E solo con un margine di latenza documentato. Non usare il profilo più aggressivo come obiettivo prestabilito. Per ogni confronto mantenere il carico richiesto, misurare quello consegnato, riportare variabilità e percentili con numerosità.
5. Fermare per cambio di identità, perdita di GE1 o porte SATA, silenzio degli osservatori, mancanza di avanzamento, errore ATA, reset, allarme termico, errore MD o hash discordante. Conservare le evidenze. Rientrare con i componenti originali e verificare stato dei dischi, soglie, driver e integrità prima di restituire il banco.

## Guardia per le copie dei campioni

[guard.py](sim/guard.py) esamina un JSON normalizzato passato come unico argomento. [test_guard.py](sim/test_guard.py) costruisce esempi sintetici con entrambi i kernel, incluse condizioni da rifiutare. Il documento contiene stadio, profilo, intervallo massimo in centesimi di secondo scelto per l’acquisizione, identità attesa, campioni e riscontro SHA-256. I campioni hanno uptime monotono, controlli di salute, identità effettiva e quattro vettori SATA, GE0, GE1 e CESA con numero IRQ, totale, unhandled e timestamp dell’ultimo evento. Il convertitore dei dati reali dovrà verificare la corrispondenza fra righe e dispositivi e tenere separati i canali di acquisizione. Se una sorgente richiesta manca, escludere la finestra.

La guardia verifica coerenza e variazioni in entrambe le direzioni di unhandled e timestamp. Non ricalcola hash di file assenti, non autentica i riferimenti dichiarati e non interrompe un carico in esecuzione. Prima della qualifica servono un supervisore reale con scadenze indipendenti e limiti calibrati su S0. Una riga di `/proc/interrupts` condivisa non misura da sola i ritorni della singola azione.
