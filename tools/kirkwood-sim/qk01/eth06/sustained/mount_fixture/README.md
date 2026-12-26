# ETH-06 F3.4 · Vista di un solo inode in ARM926

L'esperimento confronta due oggetti da 1 MiB creati in successione su
un nuovo filesystem ext4 da 64 MiB interno a QEMU. Il guest usa un
disco SCSI emulato e una initramfs di prova, senza rete. Nessuna Samba
e nessuna esportazione NFS. Non eseguire il binario sul NAS.

## Replica

Usare gli stessi ingressi del guest NIC identificati nel manifesto di
questa prova. KIT include gen_init_cpio, guest-exit e busybox statica.
Impostare CC, KIT, KERNEL, DTB e QEMU con i percorsi assoluti del laboratorio.
La directory di destinazione deve essere nuova, esterna a Git e senza spazi.

```sh
sh run.sh "$LAB/anonymous"
```

Il confronto di markers.txt con expected.txt comprende il codice di uscita
del processo guest. Si possono ritirare scratch, initrd.gz e probe dopo
aver conservato il log e le impronte. L'UUID del filesystem di prova e il
log completo possono differire.

## Limite verificato

Con O_TMPFILE e O_EXCL, stat sul descrittore risolve l'inode anonimo.
Il bind di quel riferimento sul file tmpfs fallisce con ENOENT. La
chiusura libera lo spazio. Nessun collegamento temporaneo viene creato
nell'origine. Il controllo positivo usa invece un file con nome nella
sola immagine di prova. Il bind dello stesso tipo consente la lettura
al servizio sintetico senza privilegi e respinge un'apertura in scrittura.
A lettura aperta lo smontaggio ordinario restituisce EBUSY. Dopo chiusura,
smontaggio e rimozione tornano i conteggi iniziali di blocchi e inode liberi.

Il generatore lungo richiede un file con un solo collegamento e non è usato
in questa prova. Il controllo nominato non risolve la visibilità del nome
sulla radice di un volume eventualmente già esportato. Il caso anonimo
non deve sbloccare un trasferimento sul NAS.
