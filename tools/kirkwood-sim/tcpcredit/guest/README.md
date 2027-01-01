# TCP-CREDIT-01 · Replay ARM926

Il [piano](PLAN.md) separa il funzionamento TCP dal verdetto sui servizi.
Per ricalcolare i confronti dai dati ridotti pubblici basta eseguire
`python3 -B -m unittest tcpcredit.guest.test_replay` da tools/kirkwood-sim.
Per rigenerare l'estratto dalle console e dalle catture originali usare
`python3 -B reduce.py "$G" > /percorso/nuovo.json` da questa directory.
Conservare il nome di ogni avvio. Il riduttore non apre interfacce di rete.

## Riproduzione delle condizioni

Solo nel laboratorio privato con gli ingressi attestati. Preparare una
directory nuova, usare una sola macchina virtuale alla volta. Conservare
il registro per avvio e confrontare invarianti e dispersione. L'eseguibile
delle prove è stato esteso in fasi successive per TX e per la pausa.
Le impronte storiche di bench e run restano distinte. Una nuova esecuzione
con la versione cumulativa non è tenuta a riprodurre le stesse impronte
dei primi strumenti, le stesse latenze o i medesimi ACK.

```sh
set -e
export R="$(git rev-parse --path-format=absolute --git-common-dir)/.."
. "$R/out/lab-results/hr-softirq-01/a/env"
export CC QA
export G="$(mktemp -d "$L/tcp-credit-01/rebuild.XXXXXXXX")"
export TMPDIR="$G"
unset M
for kernel in base dual trace tx hr hrtx
do
    nice -n 19 bash build.sh "$kernel"
done
while read -r kernel plan tag
do
    nice -n 19 python3 -B launch.py "$kernel" "$plan" "$tag"
done <<'BOOTS'
base plain plain
trace wire wire1
dual perf rx1
dual reverse rx2
trace nfs nf1
trace nfsback nf2
dual nfs nf3
dual nfsback nf4
tx txwire tw0
hrtx txwire tw1
base txperf tx0
hr txperf tx1
hr txreverse tx2
base txreverse tx3
trace pause pause
BOOTS
python3 -B reduce.py "$G" > "$G/guest.json"
```

Gli script controllano l'archivio Linux, la configurazione iniziale del
guest READ-03B, il DTB VersatilePB e la root combined-8. Solo i sorgenti
estratti nella nuova directory ricevono i delta. La prima costruzione HR
usa un altro albero. Le versioni con sonde TX ripartono dai file originali.
Il controllo si rimuove chiudendo il guest e scegliendo base. Il kernel H3
e i suoi moduli rimangono nel laboratorio di confronto [ARM](../arm/README.md).

Due 8139cp collegate da socketpair privato, due namespace, ARM926 singolo da
256 MiB e MTU 1500. Nessun TAP, bridge o inoltro. Il client è nel medesimo
guest. La p1 è montata ro,noload su snapshot. run.sh, ns e bench vanno
eseguiti **solo nel guest** dal lanciatore. Le route /32 sono temporanee.
Il ritorno confronta /proc/net/route prima di RESTORED e richiede FINISH=0.
NFSD usa due worker, NFSv3 TCP, tmpfs, wsize 256 KiB e un montaggio per avvio.
Il confronto dei byte avviene anche sul file lato server dopo fsync e close.
I kernel di misura non raccolgono PCAP. Gli altri conservano in privato i
primi 128 byte delle trame sul lato q0. Le console contengono i contatori
completi ai bordi e la serie dei tempi.

## Lettura di guest.json

* Le chiavi degli avvii sono la terza colonna di BOOTS. Le serie mantengono
  l'ordine originale. Il TCP trasferisce 1 MiB di riscaldamento, 4 o 8 MiB
  utili e 2 MiB RX o 1 MiB TX dopo il rilascio. Il corpo usa passi da 64 KiB.
  COPY confronta tutti i dati fuori dai tempi dei passi. FULL aggiunge un
  confronto nel ciclo. I tempi TX includono la conferma dopo la verifica.
  RX conferma prima della verifica finale. La prova concorrente usa 160
  scambi di un byte su un altro socket. Solo TX misura il tratto comune.
* Le durate sono in µs salvo diversa indicazione. Quantili a rango superiore,
  excess somma il tempo oltre 2 ms. body misura il ricevitore, complete_us
  il completamento col drenaggio del treno. In TX il ricevitore può attendere
  l'inizio della fase. Preferire bulk_confirmed_us e complete_us del mittente.
  Per NFS sommare write.us e write.drain (fsync e close). I tassi per_s di
  NFS dividono gli eventi della fase per tale durata, per_MiB per 4.
* frame_ticks comprende i due estremi della connessione e la preparazione
  della prova, da /proc/stat al netto di idle e iowait. frame_ticks_MiB
  divide per i MiB delle tre fasi TCP. NET_RX e NET_TX sono attivazioni
  softirq. guest_nic riporta gli ultimi cumulativi per interfaccia e avvio.
  Le misure di contesa includono il lavoro del concorrente.
* buffers_B indica [SO_RCVBUF, TCP_WINDOW_CLAMP] dopo accept, riscaldamento,
  corpo e coda. busy_us, rwnd_us e sndbuf_us sono delta di TCP_INFO del
  mittente. retrans_B_per_GiB normalizza i byte ritrasmessi del corpo.
  unacked_end e notsent_end_B sono campioni finali, non picchi.
* connection considera l'apertura e la massima inversione del bordo destro.
  first_flight_B è l'estremo dei dati osservati prima del primo ACK di
  progresso. Le fasi sul filo usano l'ACK cumulativo in (inizio, fine],
  senza SYN, FIN o RST. Le finestre sono scalate solo dopo il SYN.
  at64 conta offerte esatte di 65.536 byte, anche su ACK con dati.
  first64_since_first_ack_us parte dal primo ACK della fase. Non misura
  direttamente il tempo dal setter. I contatori del selettore possono
  includere chiamate senza trasmissione. C1 campiona dopo il filtro RTT,
  C2 al calcolo del credito. pause avvia la fase col lettore già fermo.
* L8 imposta 8 MiB/s sul listener, A8 sul connettore, T8 e T32 dopo il
  riscaldamento. before, released e after sono [massimo, rate] in byte/s.
  status è il valore del kernel nelle sette osservazioni in ordine
  (inizializzazione, poi inizio e fine delle tre fasi). arms e kicks
  contano richieste di timer e callback TCP. len_divisions conta gli
  addebiti di pacing, senza identificarli con istruzioni o cicli ARM.
