# K5 · Ricezione e traffico bidirezionale con C2

Sul TS-419P+ è stata usata la stessa C2+C0, RX/TX 250/0 µs, con RAID1 inattivo ed ext4 in lettura-scrittura. In un perimetro di prova isolato sono stati ricevuti 64 MiB via SSH e poi trasferiti 64 MiB per direzione contemporaneamente. Il tempo include l’avvio SSH, il trasferimento e il digest remoto dell’upload. Il client verifica il digest del ritorno a fine misura. Il limite di 64 MiB per direzione è applicato dal ricevitore della fixture. La prova misura un carico SSH protetto e limitato dalla piattaforma, senza qualifica a velocità di linea o del PUT SMB.

| Metrica | RX | Bidirezionale |
|---|---:|---:|
| Durata, s | 26,04 | 35,70 |
| Ricevuti dal NAS, MiB | 64 | 64 |
| Inviati dal NAS, MiB | 0 | 64 |
| Velocità verso il NAS, MiB/s | 2,458 | 1,793 |
| Velocità dal NAS, MiB/s | — | 1,793 |
| Velocità aggregata, MiB/s | 2,458 | 3,585 |
| RX elaborati / refill | 48.605 / 48.605 | 56.618 / 56.618 |
| Fallimenti refill / overrun RX | 0 / 0 | 0 / 0 |
| Scarti MAC RX grezzi | 14 | 6 |
| IRQ del vettore eth0 | 15.859 | 24.790 |
| Dashboard, campioni | 9 | 12 |
| Dashboard, mediana / massimo, ms | 1.087 / 1.306 | 1.201 / 1.726 |

I digest sono verificati in entrambe le finestre riuscite. Le due letture C0 agli estremi misurano il deficit netto. I buchi temporanei del ring restano fuori dalla misura. Gli scarti del MAC comprendono più cause. Le sonde dashboard sono troppo poche per stimare un p99. Il primo tentativo si è fermato prima dell'avvio del trasferimento con uscita SSH 255 della lettura iniziale. La fixture è stata rimossa. Il nuovo runner ha eseguito la stessa lettura da uno script temporaneo verificato e le due finestre si sono concluse. Il record di arresto resta separato dalle misure.

Lo scope, i file e la sonda temporanea sono stati rimossi dopo i controlli. La configurazione Ethernet e lo stato del RAID sono stati verificati nuovamente. SHA-256 wrapper iniziale `6ecd0fba74f64c014bf4293e82bee5a11776b54c5d4fc470f0e6d5cf12047550`. SHA-256 wrapper del rilancio `ae141d51e4a75d760dfe551a02967e5e6ce646f3334e493a86ffdb205693c9ed`.
