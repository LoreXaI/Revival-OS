# K5 · Controprova prestazionale SMB con CESA

Il confronto riguarda la stessa operazione SMB 3.1.1 cifrata a READ massimo di 120 KiB. Sul TS-419P+ sono rimasti fissi C2+C0, coalescenza RX/TX 250/0 µs, RAID1 inattivo, client, crediti e firma. I due bracci usano lo stesso binario Samba e la stessa GnuTLS della r4, anche nel percorso che organizza i buffer. Il launcher privato seleziona l'unica differenza sperimentale, il percorso di provider per il processo isolato. Con AF_ALG la build dispone della traccia di attribuzione. La scrittura di questo log esiste nel solo braccio in cui si osserva il provider CESA e il suo costo rientra nelle misure. [Verifica del worker e dei messaggi](smb-k5-cesa-provider.md)

## Piano e unità di misura

- Domanda SMB libera in finestre da 60 secondi con tre coppie per offerta. NFS assente, offerto a 8 MiB/s o libero. I controlli a 128 KiB sono software e vanno interpretati separatamente. L'ordine di software e AF_ALG si inverte nelle repliche secondo il piano.
- Domanda SMB a byte uguali con GET completi programmati dal banco sulla stessa sessione. NFS mantiene l'offerta fissata e si registrano i byte effettivi. Le attese intenzionali fra GET vanno distinte dalle pause mentre è pendente un trasferimento. La CPU del worker è la differenza di tick fra due letture della stessa identità, prima del primo GET e dopo l'ultimo.
- I byte SMB e NFS contano all'applicazione. Le letture TCP usano il proprio intervallo. Gli estremi di CPU e dischi sono su uptime NAS. I contatori C0 e MAC sono adiacenti. CPU per MiB usa gli estremi comuni quando disponibili. Altrove i valori costruiti da intervalli adiacenti sono riportati come stime.
- Nei GET a domanda libera la sonda legge i processi del gruppo isolato ogni secondo. Somma i delta dei figli presenti in due campioni adiacenti. Un figlio può uscire fra la fine del trasferimento e l'ultimo campione. Questi delta misurano il gruppo osservato e non certificano la CPU di un singolo worker sull'intera finestra. CPU totale, CPU di processo, hard IRQ e softirq sono grandezze sovrapposte.
- La traccia provider riporta evento e dimensione del messaggio per l'intera connessione. I log della connessione possono contenere risposte preparate anche dopo il termine applicativo. I byte utili e i byte verificati fuori finestra restano distinti. La prova del GET completo verifica separatamente il rapporto fra eventi e geometria dei messaggi.
- Le soglie del guardiano restano quelle del banco K5. Un arresto lascia l'esito applicativo non verificato quando non è disponibile il digest. Ogni sessione conserva il piano iniziale e i soli tentativi effettivamente avviati.

## Arresto della prima finestra senza limite NFS

Il primo tentativo a NFS libero si è chiuso dopo 7,162 s per scadenza della sonda di salute. I 46 READ completati fuori ordine rappresentano 5.652.480 B ricevuti dal client SMB. Il primo offset disponibile era 8.478.720 B, quindi il file locale non ha avuto avanzamento verificabile. Il generatore NFS ha registrato 109 MiB prima della chiusura. Il suo stato finale resta interrotto. Nessuna evidenza di timeout del protocollo in questa finestra. Il listener, il database e i file del banco sono stati rimossi. Le due coppie già complete sono state conservate e il piano è ripreso in una sessione distinta.

| Prima coppia per offerta | SMB software → CESA, MiB/s | NFS software → CESA, MiB/s | Pausa file SMB, s | Dashboard p95, s |
|---|---:|---:|---:|---:|
| SMB isolato | 2,762 → 5,191 | — | 5,900 → 2,000 | 1,542 → 1,753 |
| NFS a 8 MiB/s | 2,258 → 4,246 | 7,950 → 7,933 | 4,100 → 1,300 | 1,893 → 1,922 |

Le stime della prima coppia isolata passano da 373 a 194 ms CPU per MiB utile. Entrambi i bracci si avvicinano alla saturazione a domanda libera. Queste stime non misurano il risparmio a parità di lavoro. [Dati per finestra e arresto](smb-server-data/k5-cesa/same-read-01.tsv)
