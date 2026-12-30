# G13 · Integrità residua del RAID1 dopo due riavvii

**La lista dei blocchi guasti sopravvive al riassemblaggio e al riavvio pulito.** In questo caso il membro interessato torna a presentarsi come `in_sync` mentre l'elenco `bad_blocks` continua a proteggere lo stesso intervallo. Con tale elenco presente, il selettore RR-LBA continua a lasciare la lettura al percorso nativo Linux anche con `degraded=0` e `recovery=0`.

Prova funzionale isolata sul kernel ARM926 6.12.119 della g11 con sonda, quattro supporti sintetici Virtio-SCSI, rotazione dichiarata prima dell'assemblaggio, RAID1 MD0 con due membri e metadati 1.0. La ricetta separata riprende la g11 invariata e aggiunge osservazioni e due riavvii in nuovi processi QEMU. Gli SHA-256 integrali dei quattro supporti coincidono a ogni passaggio. Le console, i log host, le impronte delle immagini temporanee, gli esami dei superblocchi e le tracce QEMU rimangono nel laboratorio privato. Le immagini temporanee sono consumate dalla fixture originale dopo l'ultimo arresto.

## Sequenza osservata

| Avvio e stato | Evidenza |
|---|---|
| 1 · originale e primo recupero | READ EIO su sdb, ripiego su retry, rimozione esplicita, aggiunta sdd3. WRITE EIO su sdd al settore dispositivo 34816 durante il recupero. |
| 1 · fine recupero | `[UU]`, clean, idle, degraded 0, mismatch_cnt 0, errors 0. Su sdd3 compaiono `in_sync,write_error,want_replacement`. Settori MD da 32768 incluso a 34688 escluso in 15 voci da 128. Il blocco iniziale di 4096 byte vale zero su sdd3. MD restituisce il dato corretto. |
| 1 · riassemblaggio RO | Su sdd3 resta `in_sync`. Le 15 voci diventano quattro, di 512, 512, 512 e 384 settori. Medesima copertura di 1920 settori da 512 B, pari a 960 KiB. Lettura corretta. |
| 2 · avvio da dischi conservati | Sia RO sia RW, elenco inalterato. Nel primo passaggio RW con 4096 KiB, `rr=-1`. I metadati del primo ricambio mostrano ancora Feature Map 0x8 e Bad Block Log con blocchi presenti. |
| 2 · secondo recupero | Rimozione esplicita del membro interessato e aggiunta di sde3. In ricostruzione il selettore ricade. Dopo il recupero sceglie 0, poi torna a −1 alla disattivazione. Check completato a zero differenze, superblocchi dei due membri attivi con Feature Map 0x0. |
| 3 · nuova riapertura RO e RW | Elenchi vuoti sui due membri nuovi o superstiti. RR 0 in RW, poi −1 alla disattivazione. Nuovo check pulito e SHA-256 di ciascuna estensione dati da 130944 settori coincidente con il calcolo indipendente. Seguono mkfs, tre confronti del payload compreso il riassemblaggio RO ed e2fsck. |

Il confronto fra le letture di `mdadm --examine` prima e dopo ciascun riavvio è esatto a parità di terminatori di riga normalizzati. Gli eventi sono rispettivamente 39 e 65. L'attributo del kernel si chiama `unacknowledged_bad_blocks` e risulta vuoto in tutte le istantanee. Nessuna scrittura a questo attributo o a `bad_blocks`, nessun tentativo di riabilitare il membro guasto. Le osservazioni riguardano il ricambio attivo e il superstite dopo la sostituzione. La prova non attesta la bonifica del dispositivo rimosso.

**Come leggere il risultato.** Il controllo deve rileggere i registri di ciascun membro e confrontare intervalli di settori. Il conteggio delle righe cambia anche a copertura invariata. Prima del check lo zero di `mismatch_cnt` è lo stato esposto e non una certificazione di concordanza. I due check espliciti sul nuovo insieme sdc3/sde3 risultano a zero differenze. L'intervallo logico interessa il RAID1 di questa geometria con offset componente 0 e partizione a 2048 settori. La prova non riguarda meccanica reale, interruzione di alimentazione, RAID di altra geometria o integrità di ext4 preesistente. Nessuna ammissione al banco.

## Riproduzione

Dalla directory `tools/kirkwood-sim/diagv3` col laboratorio privato in `RR` (radice relativa `diag-v3/c/rr-final`), la directory degli allegati v2 in `E` e TMPDIR privato:

```sh
(cd "$RR/residual" && sha256sum -c g13.sha256)
nice -n 19 python3 -B residual/audit.py "$RR/residual/g13" "$E/residual.json"
```

La riduzione verifica la ricetta generata, il profilo comune con la g11, gli avvii e le identità dei supporti, i campi MD, gli attributi, la sonda e i contenuti. Controlla 14 mutazioni incluse una lacuna, una sovrapposizione, un disco scambiato, variazioni del selettore, un settore non riconosciuto e una discordanza fra membri. Occorrono i log privati e la g11 originale. L'estratto pubblico conserva gli attributi osservati e le impronte dei 17 file. Gli UUID restano nei log privati.

Per un'eventuale ripetizione autonoma in slot autorizzato usare [la base Virtio](../virtio/README.md) con il profilo trace già verificato, `W` pari a RUN su tmpfs, `R` radice Revival e `RR/residual` nuova destinazione privata senza sovrascrivere la g13. Dalla presente directory il comando è `nice -n 19 bash run.sh g13` con le variabili esportate e TMPDIR uguale a W. Le immagini restano nella directory temporanea durante i tre processi QEMU. Gli script guest sono riservati alle immagini sintetiche. Un nuovo avvio ha UUID, log ed eventualmente contatori propri e va conservato come nuova esposizione.
