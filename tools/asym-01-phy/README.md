# ASYM-01-PHY · misurare il costo della ricezione

Questo kit serve a riprodurre le riduzioni offline sulla candidata 1.91.
Il banco fisico usa un custode separato. Gli script qui non aprono connessioni.
Per l'interpretazione e gli estratti vedere [il dossier](../../wiki/docs/testing/asym-01-phy.md).

## Come verificare la copia in RAM

Da `ram`, impostare `CC` al percorso assoluto del compilatore ARM Buildroot
con suffisso gcc, `O` alla directory degli oggetti Linux H3/96 e `QEMU`
al percorso di qemu-arm. Eseguire `sh build.sh /percorso/nuovo`.
Il programma confronta la sezione di testo dell'oggetto memcpy con i byte
sia di vmlinux sia dell'eseguibile ARM. Compila anche il controllo host
con guasto intenzionale. La durata del replay ARM926 dipende dal PC.

RXCOPY2 estende il kit RX-COPY di 2875512 ai prefissi da 112 e 128 byte
più i quattro byte del marcatore nel flusso TCP. I punti di taglio
derivano dalle pagine da 4096 byte e da segmenti ipotetici da 1448 byte.
Per ciascuno dei due ordini, 64 copie di 256 KiB riutilizzano gli
indirizzi. Il confronto integrale e le sentinelle precedono e seguono il ciclo.
Le serie con pagine già compatte trascurano il lavoro necessario per ottenerle.

## Come leggere un archivio RX84

Con il registro privato di B, dalla directory del kit, eseguire
`python3 -B frames.py /percorso/registro`. Gli ingressi sono i file
`NN-modo.rx.json`, `NN-modo.tx.json` e `NN-modo.counters.json`.
Il ricevitore è quello di `tools/kirkwood-sim/asym01/rx84` a 2875512.
La verifica byte per byte compete ai due passaggi full. La sentinella
di trunc controlla soltanto l'assenza di modifiche al buffer utente.
I blocchi completati dal mittente descrivono l'accodamento locale.

Il primo blocco include la segnalazione ARMED. Gli altri 4095 intervalli
da 64 KiB forniscono i percentili a rango superiore. Le differenze di CPU
sono appaiate per ordine. La CPU globale include gli strumenti fra i due
campioni e usa HZ 100. I delta negativi dei contatori diagnostici sono omessi.
I dati di una sequenza interrotta restano parziali anche se il parser recupera
righe valide. Esaminare sempre il risultato del custode e il rientro.

## Come verificare le scritture

`python3 -B integrity/check.py` usa il compilatore C locale e un file
temporaneo. Riproduce il limite del vecchio controllo e verifica il nuovo
contenuto pagina per pagina, inclusi i 37 byte finali. Il generatore
sostituisce in probe-v1.c il codice a partire da `static unsigned char ref`
con integrity.inc, impostando @FILE_ID@ a 1 per guard1 e a 3 per fault2.
Nel guest i comandi send e verify ricevono anche il numero di giro da 1 a 4.
La vecchia base proviene dal kit RX-COPY del simulatore, identificata dal
digest nello script. Non usare il programma C su file di lavoro.

`python3 -B ext4.py DIR` richiede le due console private ARM926 sotto
`guard1-01/run` e `fault2-03/run`. L'estratto separa i delta delle
pagine idonee, adottate, presenti, in errore e prive di slot. L'iniezione
ENOSPC è confinata al guest. `python3 -B guest.py FILE` verifica invece la
console ARM926 del servizio NFS N256 di serie con export temporaneo in RAM.
Nei due casi gli input sono fissati per digest. Nessun montaggio dal PC.

`python3 -B tmpfs.py DIR` controlla la distinta di avvio e il ritorno del
guest 23 con gli oggetti privati del test di esaurimento. La funzione
`reduce_console` è riutilizzabile sull'estratto pubblico degli eventi.
`python3 -B geometry.py` calcola il numero di coppie di operazioni L2
per intervallo. La geometria non fornisce né cicli né durata sul 6282.
