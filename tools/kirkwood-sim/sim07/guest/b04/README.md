# B04 · Sorgente SMB in tmpfs e check su RAID1 separato

Questa sessione applica il profilo RAM al [banco SMB B03](../b03/README.md). B03 conserva il suo risultato su ext4, fuori dal profilo RAM. Gli avvii sono distinti. Si confrontano i bracci all'interno di B04. Un solo avvio del guest, senza fit o proiezione dei costi sul NAS.

## Come controllare le prove

Da questa directory impostare `JSON` sul pacchetto pubblicato e controllare il suo digest esterno. Con Python 3.11 o successivo, senza QEMU né ingressi privati, usare i seguenti comandi.

```sh
python3 -B reduce.py "$JSON"
python3 -B verify.py "$JSON"
python3 -B ../b03/verify.py "$JSON"
```

La sequenza `source.ram` conserva la fotografia iniziale, il mount, dieci bordi pre e post GET e lo smontaggio. Ogni fotografia registra filesystem, opzioni, dispositivo della cartella e del genitore, UID, GID, modo, memoria in KiB e, durante le prove, dispositivo, lunghezza e modo del file. I numeri 700 e 644 sono cifre ottali di modo. I nomi e gli ID appartengono al guest sintetico.

La sorgente da 49 MiB sta su tmpfs da 64 MiB con opzione noswap al punto di mount della sottocartella probe. Il genitore rimane su ext4 del RAID1. Prima della prima lettura, a ciascun bordo e dopo il rilascio si controllano assenza di swap e memoria disponibile. Le fotografie ai bordi non forniscono il minimo di memoria durante il GET. Dopo la rimozione del file di prova e lo stop del servizio si smonta il solo tmpfs. Tornano visibili il dispositivo e i diritti originali. `source.release.restored` registra il ritorno e `source.close` segue il controllo della partizione root.

Il riduttore B04 verifica la separazione e il rilascio, poi applica lo stesso calcolo di B03 alle righe del client. Restano invariati ordine, buffer client, QD1 effettiva, soglia inclusiva 500 ms, prima consegna compresa, check distinti e contatori MD ai bordi. Le letture di memoria aggiuntive sono esterne al GET. I settori di avanzamento includono i margini della misura. Non si può attribuire la differenza tra avvii al solo supporto della sorgente.

## Ricetta privata

Usare la stessa ricetta di B03 con `SRC` impostato a questa directory e un nuovo `OUT`. Sono necessari gli stessi ingressi privati. Il lanciatore differenziale controlla l'impronta del lanciatore precedente e riutilizza la sua composizione in memoria. Sotto una directory di sessione distinta conserva i nomi interni `b03.jsonl` e `b03-0` fino a `b03-4` per riusare i lettori originali. L'identità di sessione è `source.plan.session`. Controllare anche il digest di `ram.jsonl` prima di rigenerare un estratto privato. Il comando di preparazione non avvia il guest.
