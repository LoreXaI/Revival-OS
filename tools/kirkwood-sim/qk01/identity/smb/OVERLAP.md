# Condivisioni Samba sovrapposte · controllo funzionale nel guest

**Le regole di sola lettura hanno effetto sull'accesso attraverso quella condivisione.** In questo controllo lo stesso utente legge la medesima foglia attraverso due condivisioni. Quando una è scrivibile, gli aggiornamenti effettuati attraverso quella via sono visibili anche tramite l'altra. La conclusione vale per il template sintetico provato.

## Perimetro

QEMU ARM926 di QK-01 sulla revisione sperimentale a2ed82752ed22d5399cd1bf7d31bdcab117a1524, root r4, Samba 4.22.11, client smbprotocol 1.17.0, SMB 3.1.1 cifrato con firma richiesta. Una sessione, listener temporaneo usernet ristretto su loopback, RAID1 sintetico appena creato. Nessun NAS o volume di servizio.

Le quattro condivisioni sono aggiunte a un template temporaneo nel guest. Passano dal lanciatore e da testparm. La prova non passa attraverso la dashboard o il generatore delle regole della candidata. Non stabilisce se la dashboard consenta questa configurazione. Il controllo esclude anche NFS, ACL estese e l'effetto di altri gruppi o altre identità.

Il solo account di prova autenticato ha UID 1000. Le quattro condivisioni ammettono quell'account e impongono lo stesso utente e gruppo di servizio di prova, con UID e GID 37. Sulla foglia privata, directory 0700 e file 0600, la creazione attraverso Samba produce proprietario e gruppo 37. Il controllo autonomo sul percorso originale senza identità forzata riceve STATUS_ACCESS_DENIED. Sono evidenze funzionali e di proprietà sul filesystem. Non sono campionamenti delle credenziali del processo per ogni chiamata.

## Risultato

| Accesso in scrittura | Accesso in sola lettura | Regola in sola lettura | Esito |
|---|---|---|---|
| Genitore | Figlia | read list per nome utente | Il genitore crea A. La figlia legge A, riceve un diniego all'apertura per modifica e legge B dopo la modifica del genitore. |
| Figlia | Genitore | read list per gruppo | Il genitore legge B e riceve un diniego all'apertura per modifica. La figlia scrive C e il genitore legge C. |

Le due coppie sono presenti contemporaneamente come quattro nomi di condivisione. Le prove usano un solo file di 4.097 B con il primo byte variabile. Le dodici operazioni includono nove successi e tre dinieghi verificati. Dopo ogni operazione riuscita si controllano dal guest dispositivo, inode e digest sul percorso comune. La chiusura verifica arresto del servizio, rimozione della foglia, ripristino del template, smontaggio, chiusura della VM e root invariata.

Il primo tentativo non è arrivato al servizio SMB. La console è andata in timeout durante il trasferimento del template in un comando lungo. Dopo arresto della VM e verifica della root si è usato un guest nuovo con invio in blocchi più brevi e controllo esplicito degli UID. Solo il secondo tentativo produce i dodici risultati.

## Riproduzione

Dalla radice qk01, RUN è il percorso del runner, CHECK quello del verificatore e D contiene la ricevuta result.json. La verifica della ricevuta richiede solo Python e gli ingressi dichiarati nel manifesto. Un nuovo avvio usa la configurazione QK-01, LAB esportata, PY con le librerie del banco e OUT destinazione privata nuova con percorso assoluto breve. Per ogni avvio si generano credenziali effimere.

~~~bash
python3 -B "$CHECK" "$D/result.json" "$RUN"
umask 077
"$PY" -B "$RUN" "$OUT"
python3 -B "$CHECK" "$OUT/result.json" "$RUN"
~~~
