# Verifiche ACL POSIX e lock nel guest

Ripetere da questa directory con gli stessi parametri di [dac](../dac/README.md), un kernel con TMPFS_POSIX_ACL e i file di riscontro acl.txt e acl-pins.txt. Il guest usa tmpfs con una seconda vista bind della sottodirectory. I due percorsi devono risolvere lo stesso dispositivo e inode. I dati sono temporanei, le identità sintetiche e i processi che valutano i permessi hanno UID diversi da zero. Non c'è rete.

~~~bash
bash check.sh >acl.txt 2>acl-pins.txt
cmp "$D/acl.txt" acl.txt
cmp "$D/acl-pins.txt" acl-pins.txt
~~~

Ogni riga ACL riporta scenario, identità, vista, successo in lettura e in scrittura. common e common_plus hanno lo stesso UID di servizio. Il secondo ha un gruppo in più. lab ha un UID distinto e i gruppi di common_plus. Le regole nominative interessano gli UID. Sette scenari per due viste e tre soggetti producono 42 righe.

* base parte da 0600 di root. service assegna lettura e scrittura all'UID comune. mask restringe a lettura.
* distinct cambia il beneficiario della lettura. unchanged aggiunge l'ACL predefinita alla directory e verifica che la regola del file esistente rimanga intatta.
* inherited ricrea il file richiedendo 0640 con ACL predefinita per l'UID comune. group riparte senza ACL predefinita con 0660 per il gruppo comune.
* Le quattro righe ACL_LOCK verificano con fcntl F_SETLK il conflitto su un byte e la successiva acquisizione a lock rilasciato. Il primo processo resta sincronizzato tramite pipe. I tentativi degli altri due processi avvengono in sequenza sullo stesso intervallo. Non si verifica il coordinamento dei protocolli di rete.

I bit del profilo H3 e quelli del guest vanno esaminati separatamente. La ripetizione del test ACL richiede il supporto nel guest. Gli hash degli ingressi seguono l'ordine della prova DAC.
