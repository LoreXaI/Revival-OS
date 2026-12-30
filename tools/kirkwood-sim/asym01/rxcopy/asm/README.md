# Quale copia esegue il WRITE NFSv3 TCP?

**Le due copie del percorso ordinario convergono su `__memcpy` ARM.**
Verifica statica Linux 6.12.119 H3/96. L'estratto `calls.txt` conserva simboli,
indirizzi ELF, istruzioni e relocation. I tre moduli dopo `strip -g` coincidono
byte per byte con le copie nella p1 N256 con CTR+MC14 fissata per SHA-256. La prova
riguarda l'immagine in archivio. Il kernel è un ELF distinto dalla p1. Il
confronto non identifica il boot in corso e non conta le chiamate sul NAS.

## Dal socket alle pagine della RPC

Nel [ricevitore SunRPC](https://github.com/gregkh/linux/blob/v6.12.119/net/sunrpc/svcsock.c#L409-L435)
la lettura del marker usa KVEC, il corpo usa BVEC. Le chiamate indirette di
`sock_recvmsg_nosec` e `inet_recvmsg` corrispondono agli offset 0x48 e 0x34
nelle tabelle IPv4 stream e TCP. Il ramo di ricezione ordinaria raggiunge
`skb_copy_datagram_iter` e passa come callback `simple_copy_to_iter` a
`__skb_datagram_iter`. La callback richiama `_copy_to_iter`. Per leggere le
due tabelle di salto nell'estratto sottrarre 2 dal tipo. L'indice 0 è BVEC,
l'indice 1 è KVEC. La [copia verso il vettore kernel](https://github.com/gregkh/linux/blob/v6.12.119/lib/iov_iter.c#L60-L76)
raggiunge il BL a c017a998 per il corpo e c017aa30 per il marker.
La geometria effettiva dipende da segmentazione, frammenti, GRO e letture corte.

## Dalla RPC alla page cache

[`nfsd3_proc_write`](https://github.com/gregkh/linux/blob/v6.12.119/fs/nfsd/nfs3proc.c#L262-L266)
costruisce il vettore. [`nfsd_vfs_write`](https://github.com/gregkh/linux/blob/v6.12.119/fs/nfsd/vfs.c#L1202-L1206)
usa KVEC come sorgente e passa per `vfs_iter_write`. All'offset 0x18 delle
operazioni file troviamo `ext4_file_write_iter` per ext4 e
`shmem_file_write_iter` per tmpfs. Sia il [ramo buffered ext4](https://github.com/gregkh/linux/blob/v6.12.119/fs/ext4/file.c#L285-L306)
sia [tmpfs](https://github.com/gregkh/linux/blob/v6.12.119/mm/shmem.c#L3302-L3318)
chiamano `generic_perform_write`. La [copia sulla folio](https://github.com/gregkh/linux/blob/v6.12.119/mm/filemap.c#L4083)
diventa un BL a `copy_page_from_iter_atomic`, ramo KVEC con BL a c01793d4.
Le garanzie di commit, i costi successivi di writeback e gli altri rami di
I/O sono fuori da questa verifica.

## Implicazione per il microbenchmark RAM

Il codice a c0328720 (932 B) ha la stessa impronta del testo usato dal kit RAM.
È già dotato di PLD fino a +124, test per l'allineamento a parola di entrambi
gli indirizzi, test di destinazione modulo 32 per il percorso veloce e cicli
LDM/STM a otto registri. La ricomposizione con shift dipende dal disallineamento
a parola. Una fase diversa modulo 32 fra indirizzi allineati a parola non basta
per dedurla. Queste istruzioni non misurano il costo della cache fisica.

## Replay di archivio

Servono binutils ARM della build, debugfs e Python 3. Esportare CC come percorso
di gcc ARM, O come directory oggetti H3/96, P1 come immagine ext4 già disponibile
e TMPDIR come directory di lavoro privata. Il lettore usa debugfs in sola
lettura senza mount.

```sh
set -eu
nice -n 19 python3 -B calls.py > "$TMPDIR/replay.txt"
cmp calls.txt "$TMPDIR/replay.txt"
```
