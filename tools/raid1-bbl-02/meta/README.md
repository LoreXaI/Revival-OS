# RAID1-BBL-02 · testimone dei metadati

Il [lettore](../../../buildroot/full-system/storage-layout/storage-bbl-meta.c)
apre due partizioni note in sola lettura. Il chiamante verifica provenienza,
identità fisica, fermi, salute, servizi e volume. La CLI richiede entrambi i
percorsi e la directory privata. Niente letture periodiche, attivazioni MD,
scritture sui membri o ripristini automatici. Il profilo di laboratorio usa
esclusivamente copie sintetiche.

## Contratto

Una riga di risposta contiene stato, impronta SHA-256 e UUID MD con separatori
a due punti. Un errore tecnico o una transizione rifiutata termina senza riga.
Solo il profilo `legacy` permette di preparare una modifica.

| Verbo | Condizioni e azione |
|---|---|
| `plan` | Ignora la directory. Riconosce `legacy`, `ready`, `mixed`, `risk`, `unsupported`. Ammette resync_offset zero concorde solo qui, per il caso di scritture attive su MD controllato separatamente dal chiamante. |
| `save` | A MD fermo richiede legacy pulito e due aree vuote. Crea i tre file in esclusiva, li sincronizza, li rilegge e sincronizza anche directory e padre. Nessuna sovrascrittura. |
| `verify` | A MD fermo richiede due membri pronti, rilegge il deposito e confronta ogni byte. L'unico delta ammesso per membro è la riserva a −8 settori e il relativo checksum. |
| `reconcile` | A MD fermo confronta ciascun ruolo con lo stesso deposito. Un membro intatto deve coincidere al byte. Un membro convertito deve soddisfare la stessa regola di `verify`. Può riconoscere `mixed` ma non modifica membri o stato del gestore. |

La versione di produzione richiede root, blocchi logici di 512 byte,
due letture stabili O_DIRECT e O_EXCL sui tre percorsi a freddo. Il controllo
dopo scrittura e la riconciliazione usano anche fsync. La geometria impiega
off_t a 64 bit e settori a 64 bit. Verifica checksum MD v1 inclusa tabella
dei ruoli di lunghezza dispari, identità, eventi concordi, offset e dimensioni.
Una doppia lettura riduce il rischio di osservazioni instabili. Resta necessario
l'arresto con custodia dei due componenti per la modifica vera e propria.

La sola conversione ammessa è RAID1 nativo 1.0 con due ruoli, dati da settore
zero e senza bitmap, almeno otto settori disponibili prima del superblocco.
L'intero spazio proposto deve essere uniforme a zero o FF. Le riserve già
presenti da otto settori sono riconosciute a −8 per 1.0 e +16 per 1.2,
anche con bitmap interna nelle geometrie coperte da RAID1-BBL-01. Configurazioni
diverse restano fuori ambito. Il riconoscimento della riserva non certifica
il contenuto della bitmap né la salute dei dati. Le mappe 0x8 e 0x9 indicano
registrazioni, mai semplice disponibilità della riserva.

Il deposito contiene `role0.bin`, `role1.bin` (8192 byte ciascuno, 4096 byte
di area proposta seguiti dai 4096 del superblocco) e `manifest`, tutti 0600
in directory 0700. Il manifesto collega UUID, token e, per ogni ruolo,
capacità, posizione del superblocco e SHA-256 del file. Il token dipende dalle
identità e dalla geometria ordinate per ruolo e resta invariato a fronte di
aggiornamenti ordinari degli eventi. Il confronto integrale con la copia
privata rimane più restrittivo del token. Il controllo di
[esportazione](../../../buildroot/full-system/storage-layout/storage-bbl-archive.h)
usa soltanto le copie locali e convalida anche intento, indice, elenco
dei servizi e relativa impronta. Queste impronte verificano coerenza e
integrità locale. La fiducia richiede un deposito privato integro.

## Replica offline

Dalla radice del worktree, con directory temporanea privata su filesystem
compatibile con file sparsi. Usare il compilatore con libreria crypto,
Jansson host in `$JA_HOST`, l'adattatore della toolchain ARM in `$XCC`
e qemu-arm con prefisso librerie della p1. Il binario costruito con
`BBL_META_FIXTURE` rifiuta i dispositivi a blocchi. Non distribuirlo.

```bash
set -eu
umask 077
src=buildroot/full-system/storage-layout/storage-bbl-meta.c
suite=tools/raid1-bbl-02/meta
cc -std=c11 -O2 -Wall -Wextra -Werror -DBBL_META_FIXTURE "$src" -lcrypto -o "$TMPDIR/fixture"
"$XCC" -std=c11 -O2 -Wall -Wextra -Werror -DBBL_META_FIXTURE "$src" -lcrypto -o "$TMPDIR/fixture.arm"
cc -std=c11 -O1 -g -DBBL_META_FIXTURE -fno-omit-frame-pointer -fsanitize=address,undefined -no-pie "$src" -lcrypto -o "$TMPDIR/fixture.san"
python3 -B "$suite/check.py" "$TMPDIR/fixture"
python3 -B "$suite/archive.py" "$TMPDIR/fixture" "$JA_HOST"
python3 -B "$suite/check.py" --guest "$MD" "$TMPDIR/fixture" >"$TMPDIR/host.json"
python3 -B "$suite/check.py" --guest "$MD" "$QEMU" -L "$ROOTFS" -cpu arm926 "$TMPDIR/fixture.arm" >"$TMPDIR/arm.json"
python3 -B "$suite/check.py" --guest "$MD" "$TMPDIR/fixture.san" >"$TMPDIR/san.json"
cmp "$TMPDIR/host.json" "$TMPDIR/arm.json"
cmp "$TMPDIR/host.json" "$TMPDIR/san.json"
```

In assenza dei campioni privati omettere `--guest "$MD"` in ogni comando.
L'opzione legge i soli campioni sintetici di `raid1-bbl-02/c/md`
in `seed1→m1`, `exact→exact-migrate`, `wide→wide-migrate`. Per ciascun disco
legge la voce MBR della terza partizione e i soli 8192 byte interessati.
Il caso grande riproduce 3.903.891.112 settori di dati e il superblocco
al settore relativo 3.903.891.368, senza attraversare i buchi dei file.
Le 168 invocazioni comprendono 12 riscontri sui campioni del guest.
La prova separata dell'archivio usa la stessa logica C con UID/GID del
processo di test al posto di zero e copre 26 casi. Nessun tempo del
processo emulato è trasferito al NAS.

### Firme concorrenti e aggiornamento di un solo membro

Il lettore controlla anche la posizione MD 1.1 al settore zero, oltre alla
1.2 al settore 8 e alla 1.0 in coda. La firma v1 al settore zero esclude
la coppia dal percorso di aggiornamento anche con UUID coincidente o checksum
della 1.1 errato. La verifica aggiunge una lettura allineata da 4096 byte per
membro e per passaggio, 16 KiB per una verifica completa della coppia.
Il prefisso viene sovrascritto nel buffer prima del calcolo del testimone.
Restano invariati i due file da 8192 byte e il token.

La regressione separata preserva la riduzione storica da 168 invocazioni.
Usare gli stessi eseguibili per file regolari della sezione precedente.

```bash
python3 -B "$suite/competing.py" "$TMPDIR/fixture"
python3 -B "$suite/competing.py" --guest "$MD" "$TMPDIR/fixture"
python3 -B "$suite/competing.py" --guest "$MD" "$QEMU" -L "$ROOTFS" -cpu arm926 "$TMPDIR/fixture.arm"
python3 -B "$suite/competing.py" --guest "$MD" "$TMPDIR/fixture.san"
```

Le prime 25 invocazioni usano file sintetici con e senza una seconda firma.
Con gli archivi ARM926 disponibili si aggiungono 10 invocazioni. Il replay
verifica le ricevute e le console di sb0 e sb1, confronta le regioni finali
con exact ed exact-migrate, poi le riproduce su partizioni sintetiche con
prefisso vuoto. Per ciascun errore di scrittura con uscita zero di mdadm 4.3
richiede il rifiuto di save e verify, il riconoscimento mixed e il token
originario in reconcile. La prova impiega i dati già acquisiti in guest.
Non attiva un nuovo array e non costituisce una prova fisica.
