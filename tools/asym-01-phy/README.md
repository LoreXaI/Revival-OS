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

## Conteggi TCP

Applicare `rx84-tcp.patch` con `patch -p1` nella copia isolata di
`tools/kirkwood-sim/asym01/rx84` alla revisione 2875512. Il sorgente risultante
ha SHA256 `9f12023a0444347d343d366db5db28deaf7e467f28d35d2fa006a65e2ae7892d`.
Le due letture sono esterne al tratto cronometrato. La riga TCPINFO segue il
JSON. Ogni trattino vale dato assente. I file facoltativi NN-modo.nas-tcp.json
conservano i due prefissi binari come raw_hex in before e after.

`transport.py` decodifica i soli campi presenti nei due estremi little-endian.
Il denominatore è la dose di 256 MiB, verificata byte per byte solo in full.
Accodamento e drenaggio hanno bordi separati. I contatori del namespace
restano distinti da quelli del socket. Eseguire `python3 -B -m unittest`
da questa directory anche senza il deposito privato.

## Estratti fisici

Con il registro privato GE0 completo, `python3 -B public.py REGISTRO > samples.json`
conserva i percentili anziché la sequenza dei 4095 intervalli e seleziona i
contatori utili. `python3 -B report.py samples.json` ricalcola frequenze, contrasti
e tempi CPU della primitiva. Le differenze di processo dipendono dal carico
ricevuto e dall'accodamento. La prova in RAM usa la stessa area 64 volte.

`writes.py` tratta separatamente i cinque casi NFS e ferma il tempo a fsync.
Passare `marker_bytes=4` solo se il contatore del client include il marcatore
TCP, verificato sul relativo kernel. La deduzione del prefisso richiede una
sola WRITE, nessun invio supplementare, errore o timeout maggiore e 256 KiB
esatti. La validità del contenuto dipende anche dalle prove di B al server.

Per il portatile GE1, `python3 -B ring.py CARTELLA` controlla la sequenza
dei 14 invii e gli intervalli fra gruppi. Le taglie riportate dal mittente sono
quelle previste. Per affermare la configurazione reale serve il riscontro
indipendente di GE1 dal NAS. Escludere il primo blocco dal ritmo a regime,
perché attende il consenso trasmesso dal canale di controllo. I pacchetti
UDP di controllo compaiono anche nelle statistiche globali delle interfacce.

## Come localizzare le pause senza altre acquisizioni

Per GE0 usare i due depositi in ordine, il lotto interrotto e il recupero dei soli
indici 11 e 12. Il primo comando controlla anche il punto di arresto e i rientri.
Le serie relative non comprendono indirizzi, dati del payload o orologi assoluti.

```sh
python3 -B public.py "$LOTTO" "$CODA" > samples.json
python3 -B report.py samples.json > summary.json
python3 -B export_gaps.py "$LOTTO" "$CODA" > traces.json
python3 -B pauses.py traces.json > pauses.json
python3 -B -m unittest discover
```

Per ogni serie il blocco 1 resta fuori dalle soglie. Il tempo di completamento
del blocco 1 si ricava sottraendo gli intervalli dal totale. Il primo ritorno
di recv può essere parziale. Per GE1 usare anche `ring.paired(tx, rx, i)` sui
due record di ogni dose verificata. Distinguere le 511 frontiere fra raffiche
dagli altri 3584 intervalli. A domanda intermittente il periodo imposto di
10 ms impedisce di attribuire la stessa periodicità al ricevitore.
I valori di fase e gli intervalli di accodamento restano su orologi distinti.

## Quale controprova distingue volume e tempo?

In copie separate del ricevitore `rx84.c` già aggiornato con
`rx84-tcp.patch`, applicare **una** fra `rx84-16.patch` e `rx84-13.patch`.
La prima conserva i controlli ogni 16 blocchi, la seconda li esegue ogni
13, quindi non estende la distanza massima. Entrambe scrivono nel JSON
finale il valore `start_mono_ns` già acquisito prima di ARMED. Il parser
operativo originale rifiuta campi aggiuntivi. Prima di un'eventuale prova
qualificare il contratto distinto imponendo questo campo intero positivo,
archiviandolo e applicando tutti i controlli originali agli altri campi.

Per ogni intervallo aggiungere l'origine ai tempi relativi prima di
calcolare il resto modulo 10 ms. Confrontare con la posizione zero-based
del blocco e con l'origine locale, riportando gli istanti iniziali e finali.
Separare l'effetto del lavoro supplementare e del diverso codice macchina
dalla periodicità osservata. Mantenere il controllo originale. Questi
derivati offline non fanno parte del confronto fisico fra ring.

### GE1 in collegamento diretto

`ge1.py` lavora sulle sole copie private locali. Specificare directory NAS,
directory dei JSON del mittente, primo indice ed estremo escluso.
Usare 0 6 per il primo lotto e 6 14 per la prosecuzione completa.
Le impronte per riga coprono, nell'ordine, risultato NAS con TCP_INFO,
fotografia iniziale, fotografia finale e ricevuta i3. Il parser verifica
corrispondenza fra i nomi, hash, marker, profilo, intervalli e chiusura.
Il controllo indipendente del trasporto e del ripristino resta al custode.
Un record senza DRAINED conserva soltanto valore diagnostico.

Per il replay senza archivi originali usare `python3 -B ge1_report.py`
con i JSON pubblici in ordine. Il calcolo usa i 4.095 intervalli in libera
e i 3.584 interni ai gruppi nel traffico intermittente. Conserva a parte
i 511 confini imposti. Le frequenze di attivazione di softirq non forniscono
i tempi CPU di ciascun vettore. Eseguire anche `python3 -B ge1frame.py`.

Per il confronto GE1 interrotto usare gli estremi 0 6 e 6 8. Il programma
`python3 -B ge1_mac.py ../../wiki/docs/testing/evidence/asym-01-phy/v5`
incrocia i contatori della porta con gli otto bordi e le due estremità TCP.
I valori in frames.json sono estratti dai due file nas-frame di ogni indice
con uptime in centesimi di secondo. La fotografia conclusiva ha contatori
cumulativi. Nessuna interpolazione dei sottotipi hardware tra le finestre.

## Come verificare le dipendenze di RX-PAGE?

Dalla radice del ramo eseguire
`python3 -B tools/asym-01-phy/availability.py wiki/docs/testing/evidence/asym-01-phy/v6/availability.json`.
Il [procedimento](../../wiki/docs/testing/evidence/asym-01-phy/v6/method.txt)
distingue la verifica dell'estratto pubblico, il replay del simulatore e
il controllo dei simboli sugli oggetti ARM di laboratorio. Nessuna prova
richiede il caricamento dei moduli.
