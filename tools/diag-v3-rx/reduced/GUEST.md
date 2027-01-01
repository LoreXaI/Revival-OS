# Come verificare RX2 ridotta in ARM926?

Il [riduttore](replay.py) riusa i controlli [RX1](../guest/reduce.py),
le [iniezioni RPC](../guest/faults.py) e la [pressione RX2](../rx2/pressure.py).
La macchina sintetica usa NFSv3 TCP N256 su loopback con due worker e
tmpfs. Il RAID1 LDMIA-U metadata 1.0 è la regressione dei servizi. Il suo
controllo ext4 non esercita cessioni al filesystem su disco. Questi tempi
non misurano il Feroceon e il guest non qualifica il MAC Marvell.

## Replay senza nuovi avvii

Dalla radice del worktree RX, con R impostata alla radice del laboratorio,
eseguire in una finestra offline. P indica il deposito privato originale.
Usare un percorso nuovo per JSON. Il riduttore non copia righe delle
console, percorsi del laboratorio o contenuti binari nel prodotto pubblico.

```bash
set -euo pipefail
umask 077
cd tools/diag-v3-rx
P="$R/out/lab-results/diag-v3-final/c/rx"
nice -n 19 python3 -B reduced/replay.py "$P" > "$NEW/arm926.json"
nice -n 19 python3 -B reduced/replay.py "$P" | cmp - "$NEW/arm926.json"
```

Per una verifica parziale usare ad esempio `--case pair --case mixed`.
Il campo `complete` vale true soltanto se sono presenti tutti e dieci i
casi. Una prova incompleta fra quelle richieste ferma il comando.
Archiviare per ogni caso `run/{start.json,console,end.json}`, `services.sh`
e `d16`. La verifica richiede la corrispondenza delle impronte, il kernel
guest RX2R, il controllo ARM, i moduli e i controlli negativi ABI e SHA.
Le impronte dei moduli al livello principale del rapporto valgono per
le prove ordinarie. I due casi con iniezione riportano le proprie.

## Cosa cambia tra i casi?

| Caso | Verifica |
|---|---|
| pair | Prima scrittura e riscrittura di 16 MiB + 37 B, sequenza 0, 20, 23, 23, 20, 0. Si controllano entrambe le viste e il file dopo smontaggio del client. |
| short | Nome del client RPC più corto, modi 20 e 23. La fixture varia il prefisso ma non ne misura direttamente la lunghezza. |
| mixed | 64 pagine già residenti, 4.032 adozioni attese alla prima scrittura, zero alla seconda. |
| errors | ENOSPC, prefisso salvato, troncamento e ripresa, scrittura disallineata e doppio scrittore. |
| drain | SIGKILL del custode dopo la prima adozione. Si richiedono completamento dei dati, nuove ammissioni in REF e contatori stabili. |
| live | File distinti, lettura locale, troncamento e unlink con descrittore aperto. |
| ab, ba | Ordini 0 e 23 opposti, ciascuno con 169 MiB impegnati e 48 giri. Due scrittori di 3 MiB con 2 MiB comuni, secondo file letto per 8 MiB a giro. Verifica per pagina su entrambe le viste, reclaim osservato, zero OOM, rilascio, sei controprove di omissione per avvio. |
| refill2 | Solo SUNRPC di prova. Dopo 64 slot vuoti si forza un prefisso di 9 slot, poi nessun progresso. Sono richiesti 67/67 slot reintegrati. |
| retry | SUNRPC e NFSD di prova. Taglio del record, risposta persa dopo adozione, XID ripetuto e WRITE servita dalla cache dei duplicati, trasmissioni in eccesso e zero timeout maggiori. Il log della cache non identifica da solo lo XID. |

I contatori `stats` sono differenze per finestra, `counters` sono istantanee
cumulative. L'ordine delle cinque colonne è nel JSON. I tick seguono
l'ordine della riga cpu di /proc/stat. La durata `write_ns` è riferita al
guest. Il numero di offerte non quantifica i byte copiati. La riserva di
memoria viene rilasciata prima dell'ultima lettura di MemAvailable, che
resta una stima. Il controllo per pagina non dimostra l'atomicità di una
WRITE intera.

## Replica in laboratorio

Solo dopo la preparazione del guest ridotto con `reduced/build.sh guest`.
R e K indicano le radici assolute del laboratorio e del simulatore, N il
tmpfs privato della build direttamente in /dev/shm, E una nuova directory
privata. Esportare le variabili e usare una singola macchina per volta.
La ricetta per gli iniettori richiede un margine di almeno 3 GiB sul tmpfs.
Per la replica sostituire P con E nel replay. Le console delle nuove prove
avranno impronte proprie.

```bash
export R K N E
for item in pair:pair mixed:mixed short:short errors:errors drain:drain live:extra ab:overlap-ab ba:overlap-ba; do
    nice -n 19 bash reduced/guest.sh "$E/${item%:*}" "${item#*:}"
done
nice -n 19 python3 -B rx2/faults.py "$E" build
RX_KERNEL="$E/refill-guest" nice -n 19 bash reduced/guest.sh "$E/refill2" refill
RX_KERNEL="$E/retry-guest" nice -n 19 bash reduced/guest.sh "$E/retry" retry
```

Le iniezioni sono confinate alle copie di laboratorio. Nessun modulo
con iniezione va incluso nel pacchetto di B.
