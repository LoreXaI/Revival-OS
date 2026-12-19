# SATA Marvell sul TS-419P+

**Ricerca sperimentale · 1.91-rc1 r4 · 19 dicembre 2026**

Il TS-419P+ dispone di due controller SATA. Sulla r4 osservata, **tutte e quattro le porte ATA registrate appartengono al Marvell 88SX7042 PCIe**. Il controller integrato nel Kirkwood non ha completato l’inizializzazione.

## Quali porte servono il RAID

| Componente | Evidenza sul NAS |
| --- | --- |
| 88SX7042 | Il driver `sata_mv` gestisce ata1–ata4 su un solo interrupt INTx. I due membri del RAID1 di prova sono su ata1 e ata2. |
| Dischi | Entrambi negoziano 3,0 Gb/s con NCQ attivo e profondità 31. È il limite per disco, distinto dal numero di richieste effettivamente in corso. |
| Kirkwood 6282 | Il Device Tree abilita il controller e le due interfacce fisiche hanno un driver. Il log registra il rifiuto della richiesta del pin MPP21, già utilizzato dalla seconda Ethernet. |

I numeri ATA non identificano la posizione fisica dei vassoi. Il cablaggio delle prese eSATA resta da verificare. Nei due Device Tree controllati offline, i gruppi di pin della seconda Ethernet e del SATA integrato si sovrappongono su MPP20–23. Cambiare l’assegnazione potrebbe compromettere la rete. Il conflitto riguarda il controller integrato e lascia operativo il percorso PCIe del RAID.

## Quanto lavoro segnalano gli interrupt

Il controller trasferisce i dati via DMA. Linux MD gestisce il RAID e verifica il contenuto dei dischi. Sul singolo core del NAS le notifiche dei completamenti competono con la rete e con i servizi. La r4 usa le soglie di aggregazione degli interrupt SATA a zero.

| Prova fisica sulla r4 completa | IRQ storage/s | IRQ Ethernet/s | KiB medi per I/O sui dischi |
| --- | ---: | ---: | ---: |
| Senza check, NFS limitato a 8 MiB/s | 125 | 1.470 | 128 |
| Con check, NFS limitato a 8 MiB/s | 158–169 | 987–1.052 | 217–220 |
| Con check, NFS libero | 223–226 | 1.407–1.508 | 167–169 |

Le cinque finestre combinano SSH, NFS, video e telemetria. I tassi usano la durata effettiva fra i campioni del NAS. Gli intervalli mostrano le due repliche con check. Il conteggio degli interrupt non permette di attribuire tempo CPU al driver.

## Perché mantenere i valori attuali

Aggregare più completamenti può ridurre le interruzioni se i dischi terminano le richieste a breve distanza. Se arrivano distanziate, il primo completamento può attendere il timer senza alcun risparmio. Le misure disponibili non distinguono le due distribuzioni. La prossima verifica utile riguarda la distanza fra i completamenti e il tempo trascorso nell’handler durante un check.

Lo studio ha usato dati già raccolti, un inventario passivo e prove offline. Nessun parametro è stato cambiato sul NAS.

[Rapporto e test riproducibili](https://github.com/LoreXaI/Revival-OS/blob/5b35650ea1d5be628660923639ad40ae0a043814/docs/evidence/v1.91-rc1/sata-mv/README.md) · [Mappa dei controller](https://github.com/LoreXaI/Revival-OS/blob/5b35650ea1d5be628660923639ad40ae0a043814/docs/evidence/v1.91-rc1/sata-mv/hardware.md) · [Driver, NCQ e coalescenza](https://github.com/LoreXaI/Revival-OS/blob/5b35650ea1d5be628660923639ad40ae0a043814/docs/evidence/v1.91-rc1/sata-mv/driver.md) · [Storia upstream](https://github.com/LoreXaI/Revival-OS/blob/5b35650ea1d5be628660923639ad40ae0a043814/docs/evidence/v1.91-rc1/sata-mv/upstream.md) · [15 finestre fisiche](https://github.com/LoreXaI/Revival-OS/blob/5b35650ea1d5be628660923639ad40ae0a043814/docs/evidence/v1.91-rc1/sata-mv/r4-rates.tsv)

[Kernel e driver](../architecture/kernel-maintenance.md) · [Storage e SMART](../domains/storage.md) · [Prestazioni](performance.md)
