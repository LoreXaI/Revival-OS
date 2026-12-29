# OPT-01 · SMB su ARM926

**Esito.** S1-CTR a READ invariata passa il confronto funzionale. Proposta per la misura sul Kirkwood con READ ordinaria. Il limite APP01 a 1 MiB riduce il massimo ma perde più del 5% di banda nei due ordini sia su REF sia su CTR. Tenerlo fuori dalla composizione ordinaria. Nessuna decisione deriva da tempi QEMU trasferiti al NAS.

## Condizioni e controlli

Metodo 1.1 di main 55dcc629. Base a8ee03e, immagine LDMIA-U 2e6dee83. Un avvio Linux 6.12.119 su ARM926 VersatilePB con 256 MiB e 8139cp, inoltro SLIRP privato su loopback. Kernel native e U.ko (6ec4adcd) del guest RAID1-OPT-02, nota verificata in memoria. Sorgente RAID1 su due immagini SCSI sintetiche da 320 MiB, metadata 1.0, ext4, check inattivo. Ammissione RAID di laboratorio. Server smbd S1 della candidata, Direct120 e CCM su AF_ALG. Per il guest si impiegano i moduli software AES, AES generic, CBC, AF_ALG e algif_skcipher del kernel e i nomi ecb(aes) e cbc(aes) nelle due librerie TX. Un launcher temporaneo seleziona la libreria di prova e abilita la traccia a risposta. Nessuna simulazione dei tempi CESA. Percorso stock ripristinato a 8 MiB alla fine, manifest S1 e SHA della partizione root verificati.

GET di 49 MiB a cache guest fredda (sync e drop_caches prima di ogni caso) con client Linux 4.23.6 Ubuntu 1ubuntu2.4 e librerie abbinate. Otto trasferimenti sul percorso S1 con 224 risposte idonee su 224 dirette, uno stock di ritorno. Tutte le cifrature negoziate AES-128-CCM, stato verificato per ogni READ, un solo albero per GET, 9 digest di download e 9 PUT da 1 MiB + 15 B verificati sul server. L'ordine inverso nello stesso avvio evidenzia la deriva, senza replicare il boot.

| Variante | READ MiB | Banda MiB/s andata e ritorno | Massimo ms | CPU guest ms/MiB |
|---|---:|---|---|---|
| REF | 8 | 9,23 / 9,45 | 1.795 / 1.585 | 116,53 / 112,04 |
| REF | 1 | 8,27 / 8,41 | 360 / 536 | 127,55 / 125,10 |
| CTR | 8 | 9,83 / 9,66 | 1.535 / 1.535 | 107,55 / 109,80 |
| CTR | 1 | 8,59 / 8,70 | 304 / 490 | 122,86 / 121,22 |

La posizione delle risposte nel client include l'effetto della profondità. Il massimo simultaneo passa da 2 a 16 READ. La sonda registra ogni presentazione, ricezione e consegna sul client e la statistica Direct120 nel guest. I tempi comprendono questo lavoro. I contatori globali fra i due comandi in console includono anche apertura sessione e attività estranea. I primi due GET REF hanno inoltre 10.248 e 7.174 settori di scrittura MD concomitanti. Gli altri sette non ne hanno. Al ritorno, CTR a 8 MiB guadagna il 2,25% di banda e il costo guest scende del 2,00%. Manca una controprova indipendente. Sul NAS separare CPU worker, costo globale, profondità e massimi, attestando il provider Marvell. Per cache calda, RAM, copia lunga, concorrenza e persistenza delle modifiche occorrono riscontri separati.

NFSD nel guest espone 32.768 B e due thread. Questo valore dipende dalla lowmem su 256 MiB. Per F1.4 servono il massimo e le richieste effettive della 1.91 sul NAS, oltre a FSINFO e al limite del client. Lasciare il launcher invariato.

## Replay autonome

Da questa cartella eseguire con Python 3.10+ e libreria standard.

~~~sh
sha256sum -c SHA256SUMS
python3 -B replay.py | cmp - report.json
~~~

`data.json` conserva per ogni GET gli offset e le lunghezze in byte, i tempi di fine submit, ricezione e sink in nanosecondi monotoni dall'inizio GET. Ogni riga route riporta in ordine la lunghezza protetta, rc, lotti CBC ed ECB, rispettivi byte, lotto massimo, raccolta, byte XOR e azzeramento. Il massimo include gli estremi del GET. P95 nearest rank considera i divari fino a ciascun sink incluso il primo. Per sette campioni coincide con il massimo dei sette. I tick CPU sono a 100 Hz, al netto di idle e iowait. Le statistiche MD sono quelle di sysfs in ordine nativo con settori da 512 B. I grezzi privati e gli script del banco sono identificati mediante SHA-256. La riproduzione numerica non richiede immagini, client o rete. La replica del guest richiede le fixture private di ETH-06 F6 e le immagini descritte sopra.

## Costo locale S1-BUF e IOV120

S1 raccoglie 122.816 B per READ. A 8 MiB si arriva a 859.712 B raccolti su 49 MiB, a 1 MiB a 6.017.984 B. La regione di 122.912 B va azzerata in ogni caso. `cost.c` confronta allocazione e rilascio, costo a parità di azzeramento e singola copia contigua equivalente in volume. Il ciclo a due indirizzi caldi non rappresenta una sessione Samba completa. Modalità 0, 1, 2, 3 e 4 corrispondono rispettivamente a controllo, coppia malloc/free, solo azzeramento, coppia con azzeramento e copia. Si scarta il turno 0. La mediana delle otto differenze viene scalata al numero di READ. Il costo del cambio di iovec e dell'elaborazione nel kernel resta escluso.

~~~sh
"$CC" -std=gnu11 -O2 -Wall -Wextra -Werror -fno-builtin-malloc -fno-builtin-free -fno-builtin-memcpy cost.c -o cost.arm
"$QEMU" -cpu arm926 -L "$ROOT" ./cost.arm >cost-new.csv
~~~

Servono il compilatore ARMv5TE, qemu-arm e la root della candidata per leggere la libc. Le misure usano il clock CPU di processo di QEMU user. Il tempo del guest di sistema è distinto e non si somma.

**Decisione locale.** L’indirizzo è ricomparso 262.136 volte su 262.136 transizioni nell’anello di allocazione isolato. Con uguale azzeramento la stima eliminabile è 0,0053 ms per 7 coppie e 0,0371 ms per 49. La copia sintetica equivalente occupa 0,120 e 0,838 ms rispettivamente. Nessuna prova del guadagno end-to-end con utenti concorrenti. Conservare il ciclo di vita privato della richiesta e Direct120. Riaprire solo su un costo applicativo ripetuto e distinguibile dal rumore, con provider effettivo e percorsi di errore verificati.
