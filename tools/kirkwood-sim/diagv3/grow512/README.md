# Come provare GROW512 a MD128?

Solo sul derivato **v3-TX-RA-512**, riconosciuto dalla [ricevuta](pack/README.md).
Restano validi i vincoli del [controllore RA](../ra/README.md). Il modo 3
ora è valido, usare 4 come controllo negativo. Con MD128 e prima di avviare
il lettore, associare la coppia (3, fd) al file autorizzato attraverso il
custode esclusivo. Richiedere versione 3 e modo 3. Nessun altro controllo HR
in uso. Nuovo armamento solo dopo (0,0), lettura dello zero, chiusura e
drenaggio. Non passare direttamente da 1 a 3. Mai riusare i gate precedenti.
Per disattivare dopo perdita del custode resta il rilascio dell'ultimo
descrittore. Non propagare descrittori a figli. Rileggere lo zero da nuova
apertura. Il rientro firmware richiede la coppia H3 di B.

## Replica offline

Il ramo è experimental/kirkwood-sim. Usare le tre directory di compilazione
TX senza RA di DIAG v3 (ricetta [originaria](../README.md)). BASE deve
mantenere il prefisso lessicale registrato nei file .cmd delle build.
La sovrapposizione privata copia mm/readahead.c. Applicare ra.patch poi
grow512.patch, in ordine inverso con patch -R per il ritorno testuale.
La prima costruzione ha usato il delta composto e la successiva compilazione
target ha verificato l'identità anche con la pila separata.

```bash
set -eu
umask 077
. "$L/hr-softirq-01/a/env"
J=$(mktemp -d /tmp/grow512.XXXXXXXX)
export TMPDIR="$J"
for mode in guest target replica; do
    nice -n 19 python3 -B build.py "$BASE" "$J" "$mode"
done
python3 -B check.py "$J/target/src/mm/readahead.c"
```

Il controllo C ricompila il selettore con stati sintetici, senza concorrenti,
e verifica entrambi gli orizzonti al byte prima e dopo EOF, la discontinuità,
il limite di domanda, RANDOM, la riduzione individuale già avvenuta dopo EIO
e il conflitto BDI. Non inietta un EIO. Sul guest vedere guest/ e i controlli
della [coppia di immagini](pack/README.md).

## Criterio sul Feroceon

A e B mantengono la scelta del firmware. Prima del test, confronto A/A
sul nuovo boot con tutte le varianti spente. Conservare il protocollo
delle dosi a 1 GiB, distinguere accesso locale e N256, ordini opposti con
MD128, 3 su MD128 e MD512 globale. Sui 16 MiB richiedere zero grant e
stesso eccesso settori di REF entro il rumore A/A. Sui 264 MiB richiedere
ingresso effettivo, nessun conflitto, riduzione delle richieste e degli IRQ
e avvicinamento a MD512 in entrambi gli ordini. Non promuovere a fronte di
peggioramenti di CPU, pause o servizio concorrente oltre la dispersione A/A.
In presenza di zero grant o di controllo intervenuto, la dose non distingue
il costo di una finestra grande. Registrare contatori prima/dopo, settori,
residui, errori, filecache, RPC, integrità e drenaggio. NFS ha una propria
variabilità. Il primo indice è assoluto in pagine da 4096 B, sottrarre
262144 per l'offset di 1 GiB. La sequenzialità dedotta dai marcatori non
prova il consumo di tutti i byte e il medesimo file NFSD può servire più client.
