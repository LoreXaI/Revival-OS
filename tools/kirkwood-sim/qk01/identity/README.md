# Autorizzazioni · verifiche isolate

Questo dossier è separato dalle misure di rete. Le prove non installano componenti nella candidata.

* [Identità e permessi tradizionali](dac/README.md)
* [ACL nominative e lock](acl/README.md)
* [Condivisioni sovrapposte in Samba](smb/OVERLAP.md)

Per ripetere il confronto del riepilogo Account sulle due revisioni occorrono gli oggetti Git di entrambe, cc, Jansson di sviluppo e Node. Si può impostare JANSSON_PREFIX ad una build statica per host con include e lib. D indica la directory degli allegati. Dalla presente directory eseguire il seguente controllo.

~~~bash
bash accounts.sh | cmp - "$D/accounts.txt"
~~~

Lo script usa i gruppi sintetici del test originale della politica C e i nomi di prova presenti nei relativi sorgenti. Confronta la concessione risultante sulla primaria con l'etichetta prodotta dalla porzione esatta di accounts.js usando dati sintetici per utenti collegati. Non esegue il browser o l'API. Si vincola alle revisioni storiche per conservare la discordanza osservata. Per la correzione futura serve un nuovo test che verifichi il contratto di presentazione della versione aggiornata.
