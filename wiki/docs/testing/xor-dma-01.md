# RAID · quando Linux può usare il motore XOR?

**Esperimento XOR-DMA-01 · TS-419P+ · Linux 6.12.119.** Nella coppia di laboratorio con Linux MD completo, attivare `CONFIG_ASYNC_TX_DMA` permette di cercare un canale per copia e parità XOR. Per il RAID1 di servizio manca una prova di beneficio. Le immagini restano escluse dall'installazione.

[Collaudi](index.md) · [Riferimento Ethernet C2](ethernet-mem01.md) · [Prestazioni fisiche](performance.md)

## Quale lavoro può cambiare?

| Caso | Risultato nella prova con canale sintetico |
|---|---|
| Copia di pagina richiesta da MD | ON può inviare la copia. Se il chiamante riusa la pagina, evita del tutto la richiesta. |
| RAID5, parità P | Una stripe intera può usare XOR. Una modifica di 512 byte nella prova parziale genera tre descrittori e otto operazioni di mapping. |
| Verifica della parità | Manca la verifica XOR dedicata. Si può calcolare XOR sul canale e controllare il risultato sulla CPU. |
| RAID6 | Il Marvell non dichiara la capacità P+Q. La generazione della sindrome resta software. Alcuni passaggi XOR per P sono separabili. |
| Singolo, RAID0, RAID1 e RAID10 | La replica dei bio non implica copie RAM tramite Async TX. Nessun vantaggio misurato. |

Nei 42 casi per profilo il canale fittizio verifica le scelte del software. Con ON due arresti previsti delimitano la prova. Un rifiuto persistente prima dell'invio e un errore dopo l'invio richiedono verifiche distinte di avanzamento e recupero. I risultati non stimano la velocità del Marvell.

## Cosa cambia nella build?

Il riferimento storico compila moduli aggiuntivi con una ricetta specifica. Nei profili OFF e ON Kconfig risolve invece l'intero insieme MD. Entrambi conservano Ethernet C2 senza sonde. Solo fra questi ultimi due profili varia un simbolo. ON introduce le chiamate a `dmaengine_get` e `dma_find_channel`, aggiunge 24 byte alla zImage e 5.914 byte ai file del profilo moduli p1.

La RootFS1 minima verifica gli ingombri e manca del percorso operativo di avvio USB e recupero. Non installare né interscambiare i moduli fra profili, anche se la stringa di versione coincide.

## Cosa ha verificato QEMU?

Per ciascun profilo il guest ARM926 ha completato le 12 geometrie, 63 controlli di digest, 12 verifiche ext4 e 11 riassemblaggi in sola lettura. Su RAID5 sono stati sostituiti singoli membri, su RAID6 due insieme. Il guest non espone canali DMA. Questa prova documenta il percorso software quando il canale manca.

La regressione separata sulle immagini storiche r3 e r4 ha verificato installazione, ritorno alla root iniziale e conservazione di p2 e GPT. Per SWUpdate è stato necessario adattare la fixture al punto di montaggio dello stato della r3 e al formato Samba. Rimane da provare il recupero dei nuovi profili sul dispositivo.

## Come controllare le prove offline?

- [Immagini, margini e configurazioni](evidence/xor-dma-01/v1/arm.json) per la build ARM.
- [Selezione del canale](evidence/xor-dma-01/v1/channel.json) per i casi discriminanti su host.
- [Linux MD nel guest ARM926](evidence/xor-dma-01/v1/md.json) per la continuità software in assenza di canali.
- [Manifesto e riproduzione](evidence/xor-dma-01/v1/manifest.json) e [digest](evidence/xor-dma-01/v1/SHA256SUMS.txt). Per la verifica eseguire `sha256sum -c SHA256SUMS.txt` nella cartella degli allegati.

Per valutare la convenienza servono prove separate a parità di lavoro, supporti dedicati e una coppia avviabile e recuperabile. Il [dossier sperimentale](https://github.com/LoreXaI/Revival-OS/tree/experimental/async-tx-dma/tools/async-tx-dma) contiene le ricette e la matrice completa.
