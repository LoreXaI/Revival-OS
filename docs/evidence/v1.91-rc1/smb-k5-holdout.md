# K5 · Riserva fisica per il simulatore Kirkwood

Quattro finestre da 60 secondi sono state acquisite sul TS-419P+ in una nuova sessione, dopo aver fissato il modello, il controllo aggregato e il protocollo. Il lotto `validation-01`, sessione `s3`, è riservato alla valutazione e rimane escluso dalla taratura. I test riutilizzano C2+C0, RX/TX 250/0 µs, RAID1 inattivo e l’istanza Samba temporanea in sola lettura. Cifratura, firma, crediti e software dei client restano costanti. [Modello congelato](https://github.com/LoreXaI/Revival-OS/tree/85fcc996e4d66e0a69399f6d064ca707acbd8c66/tools/kirkwood-sim) · [Protocollo predefinito](https://github.com/LoreXaI/Revival-OS/blob/1c57c802b7aef9337de46d08c19802807d19fdae/tools/kirkwood-sim/HOLDOUT.md)

| NFS | Ordine | SMB 8 MiB → 256 KiB, MiB/s | NFS 8 MiB → 256 KiB, MiB/s | Primo READ, s | Pausa massima file, s | Dashboard p95, s |
|---|---|---:|---:|---:|---:|---:|
| Offerta 8 MiB/s | 256 KiB poi 8 MiB | 2,400 → 1,946 | 7,933 → 7,983 | 5,442 → 1,111 | 8,700 → 1,700 | 1,761 → 2,166 |
| Libero | 8 MiB poi 256 KiB | 1,067 → 1,208 | 24,083 → 23,050 | 13,022 → 0,700 | 14,100 → 0,700 | 2,226 → 2,516 |

Tutte e quattro le finestre hanno raggiunto il termine previsto con verifica SHA-256 dei prefissi SMB e delle letture NFS. Gli estremi TCP sono disponibili per entrambi i servizi in ogni finestra. La dashboard ha risposto a tutte le 80 richieste, con 20 valori per finestra. Il p99 coincide con il massimo campionato. Nella prima finestra i 262.144 B verificati dopo il termine sono esclusi dal throughput utile.

Nella seconda finestra 564 pagine NFS erano già residenti su 196.608, pari allo 0,29%. Le altre tre finestre sono partite a cache fredda. Il confronto include tutte e quattro le finestre. Nell’ultima, i tick indicano 62,150 s di CPU su 62,135 s fra i punti medi delle istantanee di uptime. Il TSV conserva la stima dai tick grezzi. K5 lascia nullo il campo che richiede estremi comuni. Nella stessa finestra il contatore Ethernet cumulativo `tx_bytes` diminuisce. Si conservano gli estremi senza stimarne il delta. Una coppia per offerta documenta il risultato su un altro intervallo dello stesso NAS e client. [Finestre della riserva](smb-server-data/k5-physical/validation.tsv) · [Banco principale](smb-k5-physical.md)

Lo script di acquisizione congelato ha SHA-256 `385e6992809360cf0baa6ccb1cc362e591700e56e594c24b975a8f876b5a8fc3`. La pulizia ha verificato rimozione dei file, del listener e del database temporanei. Il confronto non avvia un check RAID e non identifica il provider del singolo messaggio.
