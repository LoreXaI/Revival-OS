# Ricerca sul kernel e sulla rete

**TS-419P+ · 1.91-rc1 r3 · 19 dicembre 2026**

Durante una lettura SMB cifrata il file sul client è rimasto fermo per **13,50 secondi**. Nello stesso intervallo il client ha completato **472 MiB di letture NFS** dallo stesso NAS. Il dato restringe la ricerca alle fasi che possono rallentare SMB mentre NFS continua a progredire.

Questa sezione raccoglie le indagini sperimentali del ramo `experimental/kernel-network`. Il pilota usa Linux 6.12.119 su un Kirkwood a un core con 512 MiB di RAM. Le impostazioni della r3 restano invariate.

## Cosa ha misurato il pilota

Con RAID1 inattivo e Samba isolato, il banco ha osservato per 25 secondi la dimensione del file SMB sul client e i completamenti NFS da 1 MiB. La tabella usa il tratto più lungo fra due incrementi SMB in ciascuna finestra.

| File sul NAS | Pausa SMB | Dati NFS completati durante la pausa |
| --- | ---: | ---: |
| Distinti | 10,20 s | 272 MiB |
| Stesso inode | 9,90 s | 265 MiB |
| Distinti, residenti in RAM | 13,50 s | 472 MiB |

Con i file residenti il RAID e i due dischi hanno registrato zero settori letti. Il client ha visto il file SMB raggiungere 8, 16 e 24 MiB rispettivamente a 11,20, 11,40 e 24,90 s. Fra gli ultimi due incrementi sono trascorsi al massimo 129 ms senza un completamento NFS.

È una sola osservazione per condizione. Cambiano anche dimensione dei file e velocità NFS. La copia SMB si è chiusa alla scadenza prevista e il banco non ha misurato i singoli READ sul filo.

## Dove cercare il ritardo

| Domanda | Evidenza utile |
| --- | --- |
| Il client ha già ricevuto dati che non ha ancora scritto? | Confrontare byte TCP, completamento dei READ per offset e dimensione del file. |
| Il server ha una risposta pronta da inviare? | Seguire il worker Samba, le attese, la cifratura e la coda del socket. |
| Il NAS elabora in ritardo le conferme TCP? | Allineare gli ACK del flusso SMB con i completamenti TX e il servizio RX del [driver Marvell](marvell.md). |

Il [rapporto completo](https://github.com/LoreXaI/Revival-OS/blob/e0b1b7d3753ebab4abcf73236a2f6823b53362a7/docs/evidence/v1.91-rc1/kernel-preliminary.md) contiene i criteri di esclusione e tre microprove ancora da eseguire. Le appendici seguono i [percorsi SMB e NFS](https://github.com/LoreXaI/Revival-OS/blob/e0b1b7d3753ebab4abcf73236a2f6823b53362a7/docs/evidence/v1.91-rc1/kernel-services.md) e spiegano il ruolo di [TCP, memoria e DMA](https://github.com/LoreXaI/Revival-OS/blob/e0b1b7d3753ebab4abcf73236a2f6823b53362a7/docs/evidence/v1.91-rc1/kernel-tcp-vm.md).

## Riprodurre i conteggi

Dalla radice del ramo sperimentale, con Python 3 e senza accesso al NAS, il confronto seguente termina senza differenze se i valori coincidono con il CSV pubblicato.

```sh
cd docs/evidence/v1.91-rc1
python3 tools/kernel_pilot.py | diff -u smb-server-data/kernel-rates.csv -
```

[Misure del pilota](https://github.com/LoreXaI/Revival-OS/blob/e0b1b7d3753ebab4abcf73236a2f6823b53362a7/docs/evidence/v1.91-rc1/smb-server-data/physical-idle-controls.json) · [Tempi relativi NFS](https://github.com/LoreXaI/Revival-OS/blob/e0b1b7d3753ebab4abcf73236a2f6823b53362a7/docs/evidence/v1.91-rc1/smb-server-data/kernel-nfs-end-us.json) · [Script](https://github.com/LoreXaI/Revival-OS/blob/e0b1b7d3753ebab4abcf73236a2f6823b53362a7/docs/evidence/v1.91-rc1/tools/kernel_pilot.py) · [Risultati CSV](https://github.com/LoreXaI/Revival-OS/blob/e0b1b7d3753ebab4abcf73236a2f6823b53362a7/docs/evidence/v1.91-rc1/smb-server-data/kernel-rates.csv)

Per i risultati delle versioni rilasciate consulta le [prestazioni misurate](../testing/performance.md).

## Esperimento sulla base r4

Il ramo Ethernet contiene una serie opt-in per `mv643xx_eth`. Tre passaggi aggiungono contatori del poll, un credito separato per TX e un credito separato per il refill RX. Le due build ARM e le fixture host sono complete. Il pilota fisico sulla r4 ha campionato anche la coda TCP della connessione SMB durante una pausa del file locale. [Serie, prove e misura TCP](https://github.com/LoreXaI/Revival-OS/blob/experimental/mv643xx-eth/docs/evidence/v1.91-rc1/kernel-mv643xx-experiment.md)
