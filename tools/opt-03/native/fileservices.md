# SUPERVISE-NATIVE · Recupero Samba e NFS

Su 1.91 N256, p1 `809b8018`, [fileservices.c](fileservices.c) riconosce
un sottoinsieme del ramo sano di `recover`. `healthy_smb()` e `healthy_nfs()`
restituiscono 1 se il controllo originale può concludersi con esito 3 senza
azioni sul servizio. Lo zero rimanda la decisione al percorso originale,
compreso il timeout. Il controllo vale per il giro corrente. Non misura la
disponibilità per un client e non autorizza accessi ai dati.

## Contratto

Usare la radice di sola lettura già verificata, le impronte `ref` e gli alias
del [manifesto dei wrapper](../recover/files.json), UID e GID reali ed
effettivi di root e l'ambiente di avvio ordinario. Il chiamante conserva
`check.lock`, convalida RAID, snapshot, protezioni, assenza della sospensione
del volume, intenti prima e dopo, e decide se eseguire il controllo intero.
Nessuna prova parziale viene passata al ripiego. La scorciatoia non avvia
servizi e non consuma tentativi di recupero.

Per ciascun servizio il codice apre la directory in `/run` e il suo
`lock` regolare già esistente e vuoto. Acquisisce `flock(LOCK_EX|LOCK_NB)`
sullo stesso inode del wrapper. Legge `recovery-intent` con un solo LF,
accetta `read-only` o `read-write` e verifica `X_OK` del relativo comando.
Accetta la forma canonica di `/run/interface` con eth0 o eth1, IPv4 e
dhcp o static. Esclude IPv4 link-local e ambiguità di rete, manutenzione
e arresto. Si vedano `buildroot/full-system/service-recovery.sh` righe
38–51 e `revival-supervise` nella stessa directory.

- **Samba** · `revival-smb-read-only` righe 52–66, 108–118 e 506–525.
  Sotto `/run/revival-smb` sono richiesti `managed.pid` valido e `address`
  coincidente con la LAN. Sono ammessi i soli percorsi originali di smbd,
  compresi S1 e CESA. Il ramo sano del wrapper non confronta la modalità
  attiva con quella richiesta e non esegue un test del listener.
- **NFS** · `revival-nfs-read-only` righe 26–31, 81–88, 189–195, 219–236
  e 283–293. Sotto `/run/revival-nfs-read-only`, `owner` deve contenere
  client IPv4, indirizzo LAN e modalità concordi. `/proc/fs/nfsd/threads`
  deve essere positivo, anche 2. `rpcbind.pid` e `rpc.mountd.pid` devono
  identificare i due eseguibili attesi sotto `/usr/sbin`. Non si contattano
  RPC o Samba e non si consulta il contenuto del volume.

Su ogni PID si verificano il percorso letterale di `/proc/PID/exe`,
dispositivo e inode dell'eseguibile e `kill(pid, 0)`. Per NFS ci si limita al
caso di corrispondenza esatta dell'eseguibile accettato da BusyBox
`start-stop-daemon -K -t -q -p … -x …`. L'eventuale corrispondenza del
solo argv[0] viene lasciata alla shell.

I record in RAM sono regolari con un solo link, di proprietà di root e
non scrivibili dal gruppo o dagli altri. Il codice mantiene i descrittori
e verifica di nuovo nomi, inode, modalità, dimensione e ctime prima di
rilasciarli. Contesa, errore, sostituzione rilevata o forma inattesa
impongono il ripiego. Il controllo evita la creazione e il troncamento
del lock vuoto effettuati dal redirect della shell. I tempi del lock
non sono un segnale di disponibilità. Il controllo rimane puntuale,
come nel wrapper un processo può terminare subito dopo la verifica.

## Replay offline

Dalla directory corrente, con toolchain ARM, radice contenente
`lib/ld-linux.so.3` e BusyBox estratta dalla stessa p1, eseguire

```sh
python3 -B fileservices_test.py --busybox /bin/busybox
python3 -B fileservices_test.py --cc "$CC" --qemu-arm "$QEMU" \
    --arm-root "$ARMROOT" --busybox "$ARMROOT/busybox"
```

[Fixture Python](fileservices_test.py) e [driver C](fileservices_test.c)
usano `SN_ROOT` soltanto per i test e accettano il proprietario corrente
nel prefisso sintetico. La radice di produzione ha prefisso vuoto. Il
driver intercetta la verifica di esistenza del processo per simulare
sostituzioni durante il controllo e prova il rilascio dei descrittori.
I PID appartengono a figli sleep della fixture. La prova BusyBox su due
argv[0] e tre identificativi per processo ottiene 0, 1, 1, 0, 0, 1.
Le due esecuzioni hanno superato 88 casi ciascuna, inclusi RO/RW,
contesa, LAN incoerente, stato incompleto, PID errato, rimozione e
ripristino. QEMU user usa il kernel dell'host. La prova non misura
il costo sul Kirkwood o la continuità di un servizio reale.
