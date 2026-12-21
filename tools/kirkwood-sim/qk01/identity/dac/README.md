# F3 · Identità al filesystem in un guest ARM926

Il controllo usa un initramfs isolato, nessun dispositivo di rete, un tmpfs vuoto e un solo byte sintetico. I quattro soggetti sono combinazioni di UID e gruppi scelti per la prova. Non si configurano account né servizi. Non si modifica il filesystem del NAS. Il controllo riguarda i permessi Linux tradizionali dopo l'eventuale trasformazione delle identità da parte del servizio.

* common usa l'identità di servizio con il suo gruppo.
* common_plus_users aggiunge un secondo gruppo a quella identità.
* distinct_plus_users cambia identità e gruppo primario, mantenendo il secondo gruppo.
* common_uid_only conserva il primo UID con il solo secondo gruppo.

Le quattro foglie hanno percorsi temporanei nella radice di prova. Per ciascuna si verificano apertura, lettura e scrittura come soggetto privo di privilegi. Gli esiti negativi richiedono EACCES. Il processo principale rimuove i soli file appena creati e smonta il tmpfs. Le colonne finali sono i risultati binari di lettura e scrittura. Non si provano ACL, autenticazione, accesso attraverso SMB o NFS, né gruppi effettivi sul NAS.

| Caso | Directory | File | Proprietario e gruppo |
| --- | --- | --- | --- |
| shared_read | 0750 | 0640 | root, gruppo di servizio |
| shared_owner | 0700 | 0600 | UID e gruppo di servizio |
| users_rw | 0770 | 0660 | root, secondo gruppo |
| separate_read | 0750 | 0640 | root, gruppo dedicato al laboratorio |

Per ripetere, dalla presente directory esportare CC (compilatore ARM statico), QEMU (qemu-system-arm), KERNEL (zImage ARM926), DTB (VersatilePB), KIT (directory privata qualificata con busybox, guest-exit e gen_init_cpio). Impostare D alla cartella di evidenze identity-v1. Il runner scrive su stderr i digest degli ingressi in ordine QEMU, DTB, kernel, initramfs, helper. Una replica con toolchain o ambiente diverso deve distinguere identità degli artefatti ed equivalenza funzionale.

~~~bash
bash check.sh >report.txt 2>pins.txt
cmp "$D/report.txt" report.txt
cmp "$D/pins.txt" pins.txt
~~~

Il primo lancio ha prodotto le righe funzionali e di pulizia, ma non il marcatore finale. È escluso. Il lanciatore definitivo registra il codice di uscita con l'applet cat e richiede entrambi i marcatori. Le due repliche successive coincidono.
