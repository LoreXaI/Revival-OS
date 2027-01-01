# SIM-09 · Quali prove fare su DIAG v3?

**Prima guard e GROW512 separati. Per RX2 cominciare con NFS su RAM e
misurare CB128 anche durante TX.** La [H3 RC2](#h3-rc2) occupa il 5,12% del core a dashboard chiusa. Non sottrarre questa percentuale dalle prove
di carico. Ciascun diagnostico richiede il proprio riferimento disarmato.

Revival OS 1.91 sperimentale, Kirkwood 88F6282, Linux 6.12.119 H3.
[Tempi H3](h3-timing.md) · [DIAG v3](diag-v3.md) ·
[Metodo su main](https://github.com/LoreXaI/Revival-OS/blob/cde24dfb2c6046bbd2210ba141eaf0aff283e4ce/wiki/docs/testing/metodo-laboratorio.md)
· [Criteri congelati](https://github.com/LoreXaI/Revival-OS/blob/d5c89317d9f48aa839932e8a2636073f66f389dc/tools/kirkwood-sim/sim09/PLAN.md).

## H3 RC2

**Sulla 1.91-rc2 la CPU occupata a riposo è al 5,12% con dashboard chiusa e al 5,47% con Panoramica.**
B ha osservato un'unica coppia sullo stesso avvio, nell'ordine indicato, con entrambi i dischi in standby naturale.
La p1 `67d1d758` include la politica termica OPT-04 e SMART-FINAL. Il simulatore conserva la RC2 come
serie fisica distinta da SIM-09 v1. Non cambia la selezione storica dei diagnostici.

| Vista | Durata | Tick occupati / totali | CPU | Tick iowait | Creazioni task | Min–max CPU su 4 intervalli |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Chiusa | 120,60 s | 617 / 12.059 | 5,116510% | 0 | 1.102 | 2,46–9,75% |
| Panoramica | 120,60 s | 660 / 12.059 | 5,473091% | 3 | 1.097 | 3,25–8,26% |

Si sommano gli otto campi di CPU e si escludono idle e iowait dal numeratore.
La differenza di 43 tick equivale a +0,356580 punti percentuali. La RC2 chiusa si trova
0,628612 punti sotto il riferimento storico chiuso. I due confronti descrivono queste
finestre. La variabilità fra intervalli supera la distanza fra le medie. Mancano
repliche e ordine inverso per attribuire il delta alla vista. Il confronto storico
non isola il costo termico. Raccolta inclusa, cicli hardware ignoti.

L'operatore ha confermato Panoramica in primo piano. Zero connessioni web ai cinque bordi
per vista non escludono richieste brevi fra i campioni. Per disco si contano quattro
sonde energetiche nella prima finestra, una nel passaggio e quattro nella seconda.
Nessun risveglio osservato, tentativo SMART, acquisizione SMART o incremento dei contatori
di blocco e delle READ/WRITE NFS, passaggio compreso. La pubblicazione Health avanza,
il timestamp SMART resta invariato. Usare questi intervalli per descrivere la quiete
a dischi fermi. Non sottrarli da misure sotto carico.

[Profilo RC2 e sorgenti](evidence/sim09/rc2-v1/idle.json) ·
[Manifesto](evidence/sim09/rc2-v1/manifest.json) ·
[Impronte](evidence/sim09/rc2-v1/SHA256SUMS.txt) ·
[Acquisizione OPT-03](https://github.com/LoreXaI/Revival-OS/tree/000730d7a9350ee7f023176b7795a3905afd71fd/wiki/docs/testing/evidence/opt-03/cpu-rc2-v1).

Da `tools/kirkwood-sim`, con gli oggetti Git di candidata `000730d7` e simulatore
`9631e2c2`, eseguire `python3 -B h3rc2.py --verify`. Con `--out` e una cartella
nuova esterna si ottengono il profilo e il dataset Kirkwood `47622eec`, due viste
nella stessa sessione e otto intervalli contigui per gruppi di quattro. Il passaggio
fra le viste resta fuori dai tempi CPU. Regressione con `python3 -B -m unittest test_h3rc2`.
Il replay `python3 -B -m sim09 --verify` riproduce ancora la sola serie storica.

## Quanto lavoro di fondo rimane sulla 1.91?

B ha acquisito una sola finestra su H3 ae6beb31, p1 bfbc1f3f, BBL attiva
sui due membri, supervisore C 78cc266f, LCD a eventi, MD128, N256.
La dashboard era chiusa, entrambi i dischi in standby, contatori di
blocco invariati, nessuna connessione client segnalata ai cinque bordi.
Il campionamento è compreso. Su GE0 restano 133.158 B RX e 195.742 B TX.
[Contatori CPU](evidence/sim09/v1/closed.json) ·
[Attività ai bordi](evidence/sim09/v1/edges.json) ·
[Riduzione e sensibilità](evidence/sim09/v1/idle.json).

| Intervallo | Tick occupati / totali | Quota | Creazioni task | Cambi di contesto |
|---|---:|---:|---:|---:|
| 1 | 223 / 3.012 | 7,40% | 344 | 4.572 |
| 2 | 75 / 3.011 | 2,49% | 159 | 3.306 |
| 3 | 247 / 3.011 | 8,20% | 391 | 4.983 |
| 4 | 147 / 3.011 | 4,88% | 205 | 4.184 |
| Totale 120,45 s | 692 / 12.045 | **5,745%** | 1.099 | 17.045 |

Somma degli otto campi di CPU meno idle e iowait. Utente 200, sistema
487, softirq 5, iowait zero. Il supervisore ha accumulato cinque tick
propri e tre dei figli già attesi. Sono contatori quantizzati e inclusi
nel totale. Non coprono il costo indiretto di tutti i servizi. I 15.137
interrupt sono eventi. Mancano contatori hardware dei cicli CPU.
La P4 derivata chiusa era al 9,09% su 300 s, scarto descrittivo di
−3,345 punti. La 96 con Panoramica aperta era al 10,16%. Cambiano
versioni, vista e durate. La p1 bfbc1f3f resta senza misura a vista aperta.

Trasferire i quattro tassi costanti su 2,3191 s darebbe da 57,8 a 190,2 ms
occupati. È un confronto di scale ipotetico. A dischi attivi cambiano le
cause di lavoro e la disponibilità del core. Le finestre di 30 s non
descrivono la dispersione fra due trasferimenti di 2 s. Usare A/A a parità
di boot, dose, servizi, fase di cache e strumentazione. Evitare di aggiungere
il fondo alle cornici che lo includono già.

## Quali costi distingue il primo kit?

[TX e corse](evidence/sim09/v1/tx.json) · [Precedenti](tx-reclaim-01.md).
Per bc4eb77a mantenere RX128/TX512, RX250/TX0 µs, H3, Orion HZ100.
Nel turno storico GE0 da 16 MiB con maschera 963 sono possibili 688
omissioni della lettura del comando, 602 in IRQ e 86 nei poll. Il turno con
stderr resta escluso dal confronto prestazionale. Nel tratto a regime
622 occasioni su 255 blocchi da 64 KiB, da 31 a 53 per MiB in finestre
scorrevoli correlate. Non si può dedurre quante IRQ siano evitabili.

| Dose ipotetica | Omissioni a densità invariata | Costo netto minimo per raggiungere 20 ms |
|---|---:|---:|
| 256 MiB | 9.991 | 2,002 µs |
| 512 MiB | 19.982 | 1,001 µs |
| 1.024 MiB | 39.964 | 0,50045 µs |

A 500 ns netti si avrebbero circa 5 ms su 256 MiB, 0,215 punti del core
al ritmo assunto. Se A/A vale 0,05 ms/MiB, anche 1 GiB richiederebbe
1,281 µs per omissione. Non allungare la dose quando domina il rumore
per MiB. Distinguere il confronto 8/4 nei due ordini senza sonde dalla
diagnosi breve con maschera 451. Verificare assenza di perdite, scadenza
con margine e drenaggio, ultimo pacchetto, riasserzioni e progresso DMA.
La lettura omessa potrebbe completare una scrittura MMIO precedente.
Il modello conserva i poll e il lavoro di REF per costruzione.

**TX64 separato.** Su 36 offerte ogni 16 µs e RX ogni 249,92 µs il modello
passa da 37 IRQ a 38 con sola notifica di completamento ritardata oppure
a 12 se anche TxEnd viene accorpato. Con 20 segmenti TSO, ai due lati del
drenaggio ideale (246.080 ns ± 1 ns), REF dà 71 IRQ in entrambi i casi e
la prima ipotesi ne dà 70 e 104. Il confine appartiene al simulatore.
Prima di estendere il confronto distinguere TxEnd, completamento e
credito restituito in una raffica e nel silenzio successivo. Restano
necessarie le garanzie di avanzamento senza RX o ulteriori accodamenti.

## Quale lettura attiva la crescita?

[Replay di marcatori e misure dei due ordini](evidence/sim09/v1/read.json).
Sulla H3 diagnostica precedente, 264 MiB locali con MD512 globale hanno
reso 24,26 e 24,12 MiB/s in più di MD128, oltre i 18,88 di A/A. MD1024
aggiunge in media meno dell’1% rispetto a MD512. Con stop a 16 MiB in
letture da 64 KiB l'eccesso fisico è 192, 960 e 1.984 KiB rispettivamente.
Sul singolo NFS MD512 risparmia 1.582 e 1.583 interrupt 7042 ma rende
−9,69 e −5,64 MiB/s, con p99 a +201,45 e +10,87 ms. Nel tandem il segno
cambia. Nei quattro contrasti NFS aumentano NET_RX e NET_TX mentre i tick
softirq diminuiscono. Non usare il conteggio degli eventi come tempo CPU.

1. Conservare MD128 globale. Usare sul solo inode ammesso letture locali
   fredde da 64 KiB, file di almeno 32 MiB e posizione iniziale ripetibile.
   A 16 MiB il modello non concede ancora nulla. A **16 MiB + 192 KiB**
   ha attraversato il primo marcatore a pagina relativa 4.128. Le code
   ideali REF, GROW512 e GROW1024 sono 192, 576 e 1.088 KiB. Al precedente
   stop esatto il modello REF dà 128 KiB contro i 192 fisici. Confrontare
   le concessioni e misurare gli effettivi settori in eccesso.
2. Verificare prima il modo 3 contro REF sulla dose lunga. Il modello a
   36 MiB dà 40 concessioni a 512 e 20 a 1024, zero con salti ogni 8 MiB.
   Il guest a 512 ne vede 40 in locale ma solo 22 su NFS con primo
   marcatore a pagina 6.528. N256 è un massimo. Richieste oltre 32 pagine,
   discontinuità o un'altra apertura possono cambiare l'esito. Registrare
   first, grant, breaks, other e conflicts. Riservare il modo 1 al caso
   in cui siano osservabili concessioni utili e rimanga un limite di servizio.
3. Controllare anche il secondo lettore. Se arriva dopo 2 ms di un unico
   trasferimento indivisibile a 80 MiB/s, l'attesa residua ideale vale
   0, 4,25 e 10,5 ms. È una sensibilità FIFO senza seek. Un marcatore
   non identifica un BIO o la selezione di un membro.

**SCHED-01.** Tetto e pausa richiedono un esperimento distinto con
BDI a 1 MiB. Su marcatore atteso con domanda da 64 KiB i tetti lasciano
32 o 64 pagine. Con domanda da 256 KiB e io_pages ipotizzato a 320,
entrambi possono ammetterne 64. La pausa conserva quanto già emesso.
Su 2 MiB freddi senza altre fonti di pagine, da zero, 256 o 480 pagine
anticipate restano 512, 256 o 32 chiamate sincrone da una pagina.
Valutare il tetto prima della pausa. Separare le sessioni, rilasciare
l'apertura e ripristinare il BDI dopo il drenaggio. Nessun supervisore
aggiunto.

## Quali scritture e quali pacchetti distinguono RX2?

[Bilancio di copie, pressione e CB128](evidence/sim09/v1/rx.json) ·
[Prove di integrità RX2](https://github.com/LoreXaI/Revival-OS/blob/f277578916f8d14a10e753af4225c963b1e5c620/wiki/docs/testing/diag-v3-rx.md).

**Prima scrittura su RAM.** Sul profilo N256 confrontare 0, 20 e 23 nei
due ordini, poi riusare i file per le riscritture. Misurare separatamente
fsync, verifiche e tempo di consegna. Per 16 MiB con prefisso 128 B il
contrasto fra primitive di copia fisiche nei due ordini vale −0,267 e
+0,367 ms di CPU risparmiata per il solo allineamento. È una somma
condizionale di microprove. Conservare ALIGN come controllo geometrico.

Su 16 MiB + 37 B il guest tmpfs offre 4.096 pagine. Ne adotta 4.096 sul
nuovo, 4.032 con 64 già presenti, zero sulla riscrittura. Assumendo
100 ns per offerta e 500 per adozione, il reintegro incrementale al netto
dell'allocazione ordinaria evitata deve costare meno di 2,490 e 2,466 µs
per pagina sul nuovo. A 1,5 µs netti restano 4,06 e 3,96 ms ipotetici.
Per superare 20 ms nei due ordini occorrerebbero almeno sei prime
scritture equivalenti a costo invariato. Usare il totale dei tick senza
arrotondare ogni singola dose. Verificare spazio e pressione prima di
aumentare il lavoro. A 3 µs il saldo cambia segno.

A parità di memoria trattenuta i 48 giri guest 23 contro 0 aggiungono
133 e 112 allocstall, mentre le scansioni dirette variano di +4.406 e
−3.485 pagine. Per 128 B e 1,5 µs di reintegro, addebitare tra 311 e
461 µs CPU per stallo aggiuntivo esaurirebbe il margine secondo l'ordine
considerato. Nessuna durata di stallo è stata misurata. Richiedere anche
il controllo 20, memoria restituita dopo disarmo e contenuti con scrittori
sovrapposti. Il confronto non converte tempi ARM926 in tempi Feroceon.

**Ext4 sospesa per integrità.** Modo 25, 3.966 adozioni su 4.096 nella
prima scrittura, zero sulla riscrittura. La riserva extra è modellata
a 500 ns per RPC piena. Un EIO tardivo nel guest ha lasciato 4.096 B
persistenti. Verificare contenuto prima del retry, riavvio, journal,
mmap, troncamenti, rimozione durante la scrittura e writeback in errore.
Solo volume dedicato ammesso con MD 9:31 e UUID di laboratorio.
Nessuna prova sul volume dati ordinario.

**CB128.** Aggiungere una diagnosi di traffico breve durante TX dal NAS.
In GE0 COPY da 256 MiB ci sono 185.440 pacchetti e 281.416.755 ottetti.
Se il dominio è comune e valgono i massimi di 1.536 e 128 B, il numero
di pacchetti brevi non supera la parte intera di
`(1536 × pacchetti − ottetti) / (1536 − 128)`, ossia 2.428.
Anche ammettendoli tutti a costo di classificazione nullo servirebbero
8,24 µs netti per copia per raggiungere 20 ms. Nel TX storico ci sono
14.140 segmenti di ritorno senza payload. Se ognuno producesse una copia
idonea il requisito scenderebbe a 1,41 µs. Verificare sul MAC i descrittori
effettivi e i ripieghi. Il contatore TCP da solo non identifica gli ACK puri.

Confrontare prima FULL 31 con zero e poi PREFIX 32 con 31. Per byte_cnt
72, 66 B finiscono in uno SKB indipendente. PREFIX sincronizza 96 B per
la CPU e 1.536 B verso il dispositivo. Su 17 posizioni nominali si passa
da 76 a 55 intervalli L2. Non sono cicli risparmiati. Il replay host
bilancia 6.659 mapping e rilasci. Il test di geometria copre ogni taglia
20–128 B. Restano da verificare coerenza sul silicio, avanzamento,
reset e drenaggio. Scartare il vecchio RX-SYNC con coda estensibile.

## Come ammettere i kit e riprodurre i risultati?

La candidata osservata è ff653518, runtime 8a5b391b. **Entrambi i ritorni
storici richiedono una nuova verifica di A e B.** Il kit bc4eb77a usa e
restituisce p1 809b8018. Il kit 06382653 usa 736fc776, restituisce
16245267 e richiede soccorso e prove di interruzione per entrambe le
regioni NOR, oltre alla p1. Conservare il rientro indipendente a H3 con
la p1 corrente verificata. Nessuna transizione è autorizzata dal replay.

Prima di graduare le varianti esigere letture di stato, esecuzione
effettiva, integrità, ritorno disarmato e servizi continui. Per CPU
globale superare in entrambi gli ordini il maggiore fra due tick e la
dispersione A/A. Per il servizio usare la rispettiva A/A di banda e
latenza. In caso di ambiguità conservare REF.

[Manifesto](evidence/sim09/v1/manifest.json) ·
[Impronte](evidence/sim09/v1/SHA256SUMS.txt) ·
[Codice](https://github.com/LoreXaI/Revival-OS/tree/1910d7187d01624a9eef6ab7d80c06f89dfe9bf9/tools/kirkwood-sim/sim09).
Dal checkout pulito del simulatore, con gli oggetti Git del manifesto
disponibili localmente, eseguire senza rete o NAS

```sh
cd tools/kirkwood-sim
python3 -B -m sim09 --verify
out=$(mktemp -d)
python3 -B -m sim09 --out "$out/run"
python3 -B runner.py validate "$out/run/h3/dataset"
python3 -B -m unittest discover
python3 -B runner.py validate examples/sample
```

Campagna d44b5f22, 137 righe comprese cinque escluse. Una sola
osservazione fisica aggiunta alla 921ab50e, stessa separazione di
sviluppo, nessun adattamento dei coefficienti. Il campo generated_utc
del manifesto del dataset segue l'ora di generazione. I digest delle
prove e l'identificativo restano riproducibili. I grezzi privati di B
servono per verificare la custodia, gli estratti per il replay.
