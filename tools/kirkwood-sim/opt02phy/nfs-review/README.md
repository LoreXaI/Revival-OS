# OPT-02-PHY · Quando una WRITE arriva davvero al server

**Il primo confronto mescola concorrenza dei processi e concorrenza del servizio.** Le due misure sono complementari. Si usano Linux 6.12.119 su ARM926, LDMIA-U, ext4, NFSv3 TCP loopback, due worker e pipe originale. Il readahead (RA) indicato è quello di md0 sul server. L'anticipazione lato client resta una variabile distinta.

## Prima serie con fsync finale

[prior.py](prior.py) legge l'estratto precedente con impronta `7e5b68c4e29bbb9e357d40d55a42906c42a5fd976fdf693da8c97447cd69ae7c`. Confronta il contatore RPC iniziale della coppia con quello prima della prima lettura e subito dopo l'ultima lettura. Su **12 coppie su 12**, fino alla fine del lettore RD non si osserva alcun incremento delle WRITE e dei COMMIT di NFSD. I byte scritti lato server non avanzano nell'intervallo. Lo scrittore WR aveva concluso 43–74 passi da 64 KiB in RAM. La fine delle sue 128 chiamate di scrittura, subito prima di fsync, arriva 99,5–174,1 ms dopo l'ultima lettura. Gli eventuali settori scritti su md0 nell'intervallo possono includere metadati. I contatori da soli non escludono dati in coda prima del trattamento RPC.

Con RA256 la coda delle latenze non cambia in una sola direzione. La tabella riporta intervalli in ms fra consegne al processo. Con 128 campioni il p95 è il settimo massimo, il p99 è il secondo massimo. Il conteggio per 256 KiB aggrega gruppi non sovrapposti di quattro consegne, con la prima come origine. È una sensibilità a traccia fissa. Il client ha continuato a chiamare read a passi di 64 KiB.

| Geometria | p95 su 64 KiB | p99 su 64 KiB | Massimo | p95 su 256 KiB |
| --- | --- | --- | --- | --- |
| N256 RA256 | 5,41 / 6,38 | 11,33 / 13,32 | 12,18 / 13,95 | 14,55 / 14,16 |
| N512 RA256 | 7,00 / 8,07 | 9,35 / 11,82 | 10,75 / 12,93 | 10,19 / 13,75 |

La differenza del p95 non dimostra interferenza da WRITE più grandi già elaborate da NFSD. Entrambi i processi condividono la CPU con il server. Anche il ritardo fra gli avvii differisce. La contesa fra produttore e consumatore sulla stessa CPU può non trasferirsi al NAS con client separato.

## Seconda serie con fsync ogni MiB

[Previsioni](FORECAST.md) congelate prima dei nuovi avvii. Due file da 8 MiB e due processi sincronizzati mediante FIFO dopo la preparazione, con rilascio preventivo della cache. Ogni 16 scritture da 64 KiB si chiama fsync. [probe.c](probe.c) registra due orari monotoni attorno al campione di proc3 prima del ciclo e dopo ogni fsync. [overlap.py](overlap.py) considera provato l'avanzamento delle WRITE durante il lavoro di RD se il contatore cresce fra due osservazioni interamente interne al tempo del lettore. È un limite inferiore. In assenza di due osservazioni interne il risultato è indeterminato. I tempi delle letture di proc3 sono compresi nella durata dello scrittore e separati dall'attesa di fsync. Il numero di tick complessivi si ottiene dal maggiore contatore finale meno il minore iniziale sui due processi, evitando la doppia attribuzione dei tratti concorrenti. Includono il client nel guest e hanno risoluzione di 10 ms.

A parità di massimo server N512 e RA256, `r256ra` impone soltanto rsize 256 KiB e `w256ra` impone soltanto wsize 256 KiB a un mount nuovo, lasciando libera la direzione opposta. Linux 6.12.119 in fs/nfsd/nfs3proc.c annuncia lo stesso limite per entrambe le direzioni. In fs/nfs/client.c il client applica preferenze e massimi separati. Una preferenza di mount sul client non cambia la memoria prevista sul server. Nessuna modifica di FSINFO, opzioni di sicurezza, numero di worker, durabilità o politiche di export.

In Linux 6.12.119 `net/sunrpc/stats.c:107–113` espone i contatori proc3 di READ, WRITE e COMMIT (procedure 6, 7 e 21). `net/sunrpc/svc.c:1416` li incrementa prima del dispatch a riga 1534. La misura prova la presa in carico lato server durante il lettore. Per documentare l'avanzamento dello scrittore si contano a parte gli fsync interamente interni al lettore. Non attribuire ogni WRITE alla durata della chiamata fsync. Il client può avviare lavoro prima e RPC in corso possono ancora essere in fase di completamento. Le prove usano socket locali e dischi virtuali. Il confronto dei byte dopo smontaggio client, stop NFSD, sync e rilascio cache precede il controllo md0, senza simulare una perdita di alimentazione.

## Esito con otto fsync per file

**In tutti i 14 intervalli di lettura si conferma attività concorrente del server.** Fra due campioni interni si contano da 2 a 32 WRITE e uno o due COMMIT. Due o tre chiamate fsync iniziano e finiscono mentre il lettore lavora. Per ciascuna coppia di file il numero totale di COMMIT è otto. Le due serie di 7 mount superano il confronto dei contenuti, la verifica dei contatori RPC, i controlli di accesso e il ripristino di RA128 e del valore iniziale operativo NFSD 32 KiB del guest.

Valori in ordine diretto / inverso. Tempi in millisecondi, latenze su 128 consegne da 64 KiB. La coppia va dal primo avvio all'ultima fine. Le colonne lettore e fsync sono interne alla coppia e si sovrappongono parzialmente.

| RPC R/W massime KiB | RA KiB | READ e WRITE contate | Coppia | Lettore | Somma fsync | p95 | p99 | Massimo | CPU tick |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 64/64 | 128 | 128 e 128 | 652,30 / 598,67 | 312,93 / 261,46 | 377,23 / 317,30 | 10,35 / 11,13 | 21,39 / 14,41 | 21,95 / 15,69 | 65 / 60 |
| 256/256 | 128 | 64 e 32 | 557,28 / 545,29 | 222,43 / 221,77 | 292,51 / 287,63 | 8,79 / 10,42 | 13,23 / 13,63 | 13,61 / 17,14 | 53 / 54 |
| 512/512 | 128 | 64 e 16 | 550,40 / 536,63 | 222,73 / 233,42 | 280,96 / 266,27 | 6,42 / 9,15 | 12,41 / 11,98 | 13,86 / 12,18 | 52 / 52 |
| 256/256 | 256 | 64 e 32 | 548,60 / 538,26 | 212,94 / 213,81 | 284,98 / 269,83 | 6,55 / 9,04 | 11,50 / 13,82 | 14,05 / 16,90 | 54 / 53 |
| 512/512 | 256 | 64 e 16 | 535,54 / 555,37 | 242,05 / 203,18 | 266,88 / 285,70 | 9,71 / 6,50 | 12,27 / 13,11 | 16,04 / 13,56 | 54 / 54 |
| 256/512 | 256 | 64 e 16 | 567,23 / 540,87 | 225,00 / 213,62 | 298,49 / 265,27 | 7,93 / 7,72 | 13,85 / 14,63 | 14,73 / 16,26 | 55 / 53 |
| 512/256 | 256 | 64 e 32 | 542,81 / 586,26 | 213,93 / 229,41 | 296,11 / 317,46 | 8,02 / 9,77 | 14,33 / 12,75 | 14,74 / 14,68 | 54 / 57 |

- **RA128.** N512 dimezza le WRITE rispetto a N256 e mantiene la stessa media di 128 KiB per READ. La durata della coppia scende dell'1,24% e dell'1,59%, la somma degli fsync di 11,55 e 21,36 ms. Il p95 e il p99 scendono in entrambi gli ordini. Il massimo sale di 0,25 ms all'andata e scende di 4,95 ms al ritorno. Il lettore termina più tardi di 0,30 e 11,65 ms. Il minore numero di RPC è il risultato più solido. Uno o due tick di differenza CPU non bastano a garantire un risparmio.
- **RA256.** Dalla configurazione N256 a N512 il tempo di coppia diminuisce di 13,06 ms e poi aumenta di 17,11 ms. Anche il segno delle differenze di p95, p99 e massimo cambia. Per N512 la pausa massima di 16,04 ms all'andata si sovrappone alle attese di fsync soltanto per 1,81 ms. Il ritorno mostra 10,32 ms di sovrapposizione su 13,56 ms. Le attese di fsync spiegano male da sole il fenomeno.
- **N512 con vincolo su una sola direzione e RA256.** Limitare wsize a 256 KiB raddoppia le WRITE, allunga la coppia e aumenta la somma degli fsync nei due ordini, con effetto discordante sul p95. Limitare soltanto rsize lascia invariati i conteggi RPC e inverte il segno del confronto di durata fra gli ordini. Nessun vantaggio ripetibile che richieda una nuova politica per i mount o una modifica alle preferenze del server.
- Le otto letture di proc3 dentro la finestra dello scrittore richiedono 2,689–3,334 ms trascorsi in totale. Il controllo dei tempi ha richiesto di separare anche gli 0,172–0,242 ms complessivi tra ritorni di fsync e inizio del campionamento. Il replay riconcilia la durata dello scrittore con i 128 passi, gli otto fsync, i campioni e questi intervalli. Anche questi tempi possono includere sospensioni. Gli ordini inversi non eliminano la variabilità né permettono di sommare questi effetti al risultato delle prove con fsync finale.

**Decisione.** Tenere N512 e RA128 come controllo nativo di scrittura per confrontarlo con N256 a parità di lettura sul client reale. Nessuna prova per attribuire una regressione di continuità sistematica alle WRITE da 512 KiB. L'esperimento lascia aperto il bilancio di servizio sul Feroceon, soprattutto per lettori remoti e risorse condivise.

## Replay offline

Dalla directory di questa nota, impostare `OLD` al file `records.json` della prima serie N512. I due riduttori Python 3.10+ usano esclusivamente i contatori e i tempi pubblicati. Il primo rifiuta input con impronta diversa. L'impronta SHA-256 dell'output di `overlap.py` è `954556c5453499ad6fb44de64cfba40dd44ee29033529d08cc7dafe5992548a5`. L'impronta SHA-256 dell'output di `prior.py` è `6b154e89d0b8d872e98edb02e46a79784cd6cca2ef90b1de19e3805d2a6fed4f`.

```sh
sha256sum -c SHA256SUMS
python3 -B prior.py "$OLD" | sha256sum
python3 -B overlap.py | sha256sum
python3 -B -m unittest test_review
```

Per replicare i due avvii serve una copia indipendente con gli ingressi privati di OPT-02 sotto `$R/out`, `G` alla [fixture ARM926](https://github.com/LoreXaI/Revival-OS/tree/11f62d77d875f4bd9d5f309120771cd2bef9480f/tools/raid1-opt-02/guest) con la directory sorella raid1-opt-01 e `PY` a Python con pexpect. Nella copia, esportare R e G, eseguire `nice -n 19 "$PY" -B guest.py up:native:up:write down:native:down:write` e poi `python3 -B overlap.py extract .`. Il secondo comando rigenera l'estratto con i nuovi tempi e le nuove impronte. Non eseguire services.sh sull'host. La console e l'avvio originali sono conservati nel deposito privato di OPT-02-PHY con impronte negli estratti pubblici.
