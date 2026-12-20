# K5 · Controprova prestazionale SMB con CESA

Il confronto riguarda la stessa operazione SMB 3.1.1 cifrata a READ massimo di 120 KiB. Sul TS-419P+ sono rimasti fissi C2+C0, coalescenza RX/TX 250/0 µs, RAID1 inattivo, client, crediti e firma. I due bracci usano lo stesso binario Samba e la stessa GnuTLS della r4, anche nel percorso che organizza i buffer. Il launcher privato seleziona il provider nel solo processo isolato. La traccia di attribuzione scrive su file nel braccio AF_ALG e il suo costo rientra nelle misure. [Verifica del worker e dei messaggi](smb-k5-cesa-provider.md)

## Piano e unità di misura

- Domanda SMB libera in finestre da 60 secondi con tre coppie per offerta. NFS assente, offerto a 8 MiB/s o libero. I controlli a 128 KiB sono software e vanno interpretati separatamente. L'ordine di software e AF_ALG si inverte nelle repliche secondo il piano.
- Domanda SMB a byte uguali con GET completi programmati dal banco sulla stessa sessione. NFS mantiene l'offerta fissata e si registrano i byte effettivi. Le attese intenzionali fra GET vanno distinte dalle pause mentre è pendente un trasferimento. La CPU del worker è la differenza di tick fra due letture della stessa identità, prima del primo GET e dopo l'ultimo.
- I byte SMB e NFS contano all'applicazione. Le letture TCP usano il proprio intervallo. Gli estremi di CPU e dischi sono su uptime NAS. I contatori C0 e MAC sono adiacenti. CPU per MiB usa gli estremi comuni quando disponibili. Altrove i valori costruiti da intervalli adiacenti sono riportati come stime.
- Nei GET a domanda libera la sonda legge i processi del gruppo isolato ogni secondo. Somma i delta dei figli presenti in due campioni adiacenti. Un figlio può uscire fra la fine del trasferimento e l'ultimo campione. Questi delta misurano il gruppo osservato e non certificano la CPU di un singolo worker sull'intera finestra. CPU totale, CPU di processo, hard IRQ e softirq sono grandezze sovrapposte.
- La traccia provider riporta evento e dimensione del messaggio per l'intera connessione. I log della connessione possono contenere risposte preparate anche dopo il termine applicativo. I byte utili e i byte verificati fuori finestra restano distinti. La prova del GET completo verifica separatamente il rapporto fra eventi e geometria dei messaggi.
- Le soglie del guardiano restano quelle del banco K5. Un arresto lascia l'esito applicativo non verificato quando non è disponibile il digest. Ogni sessione conserva il piano iniziale e i soli tentativi effettivamente avviati.

Nei TSV `offer=NA` indica NFS assente e `offer=0` indica NFS libero. Nel contratto K5, `nfs_offer_Bps=0` indica NFS assente e `null` con motivo `uncapped` indica NFS libero.

## Arresto della prima finestra senza limite NFS

Il primo tentativo a NFS libero si è chiuso dopo 7,162 s per scadenza della sonda di salute. I 46 READ completati fuori ordine rappresentano 5.652.480 B ricevuti dal client SMB. Il primo offset disponibile era 8.478.720 B, quindi il file locale non ha avuto avanzamento verificabile. Il generatore NFS ha registrato 109 MiB prima della chiusura. Il suo stato finale resta interrotto. Nessuna evidenza di timeout del protocollo in questa finestra. Il listener, il database e i file del banco sono stati rimossi. Le due coppie già complete sono state conservate e il piano è ripreso in una sessione distinta.

| Prima coppia per offerta | SMB software → CESA, MiB/s | NFS software → CESA, MiB/s | Pausa file SMB, s | Dashboard p95, s |
|---|---:|---:|---:|---:|
| SMB isolato | 2,762 → 5,191 | — | 5,900 → 2,000 | 1,542 → 1,753 |
| NFS a 8 MiB/s | 2,258 → 4,246 | 7,950 → 7,933 | 4,100 → 1,300 | 1,893 → 1,922 |

Le stime della prima coppia isolata passano da 373 a 194 ms CPU per MiB utile. Entrambi i bracci si avvicinano alla saturazione a domanda libera. Queste stime non misurano il risparmio a parità di lavoro. [Dati per finestra e arresto](smb-server-data/k5-cesa/same-read-01.tsv)

## Repliche a domanda SMB libera

Il lotto di ripresa ha completato le ultime otto finestre con NFS assente o limitato. Tutti i bracci a 120 KiB di queste due serie hanno verificato l'integrità dei dati e sono partiti a cache fredda. Le righe seguenti confrontano le mediane di tre bracci per provider e offerta NFS. [Prime finestre](smb-server-data/k5-cesa/same-read-01.tsv) · [Otto finestre di ripresa](smb-server-data/k5-cesa/same-read-02.tsv)

| Metrica | SMB isolato, software → CESA | NFS a 8 MiB/s, software → CESA |
|---|---:|---:|
| SMB MiB/s | 2,682 → 5,229 | 2,250 → 4,246 |
| NFS MiB/s | — | 7,917 → 7,933 |
| Pausa massima file SMB, s | 4,200 → 2,000 | 4,100 → 1,300 |
| Massimo intervallo fra READ completati, s | 0,414 → 0,103 | 0,628 → 0,100 |
| Dashboard p95, s | 1,748 → 1,666 | 1,893 → 1,922 |
| Dashboard p99, s | 1,988 → 1,760 | 2,052 → 2,184 |
| IRQ CESA per finestra | 0 → 11.910 | 0 → 9.688 |
| CPU dei figli osservati del servizio, ms | 22.860 → 18.870 | 19.010 → 15.320 |

Con NFS limitato la velocità SMB aumenta in tutte le coppie, da +1,863 a +2,291 MiB/s. La variazione del p95 dashboard va da −0,235 a +0,377 s. Il p99 è il massimo di 20 campioni di ciascuna finestra. I tick della finestra software della prima coppia NFS limitato eccedono di 15 ms l'intervallo stimato e restano grezzi. I tempi dei figli osservati hanno una copertura adiacente registrata per processo e il loro costo non si somma alla CPU di sistema.

## NFS libero

Il terzo lotto ha completato il piano dopo l'arresto della prima sessione. Il termine previsto è stato raggiunto senza timeout SMB in tre bracci CESA a 120 KiB e due bracci software a 120 KiB. Un braccio software a 120 KiB e i tre controlli software a 128 KiB sono terminati con timeout SMB e prefisso verificato. Il tempo dei timeout è distinto dalla durata programmata di 60 s. NFS ha continuato a trasferire dati fino al termine previsto. [Dati e stati di tutte le finestre](smb-server-data/k5-cesa/same-read-03.tsv)

| Coppia | SMB software → CESA, MiB/s | NFS software → CESA, MiB/s | Pausa massima file SMB, s |
|---|---:|---:|---:|
| 1 | 1,074 → 2,281 | 21,633 → 21,633 | 8,900 → 1,400 |
| 2, software in timeout | 0,395 → 2,545 | 27,183 → 23,783 | 8,800 → 0,500 |
| 3 | 1,063 → 2,484 | 22,767 → 23,367 | 9,300 → 2,000 |

Nelle due coppie complete il p95 della dashboard cresce rispettivamente di 207 e 261 ms. Il braccio software della seconda coppia consegna 24.821.760 B verificati fino al timeout a 29,896 s. Il suo throughput in tabella usa la finestra pianificata. Il vantaggio di CESA a READ invariato si ripete in entrambe le coppie complete. I tre controlli software a 128 KiB hanno consegnato fra 16.384.000 e 55.967.744 B di prefisso prima del timeout. L'esito conferma la dipendenza dal provider in questo banco e documenta la contesa residua con NFS libero.

## CPU a pari byte SMB verificati

Tre coppie alternano software e CESA, tutte a READ massimo di 120 KiB. Ogni finestra offre tre GET da 16 MiB a +2, +22 e +42 s e completa 48 MiB SMB verificati. NFS ha la stessa offerta di 8 MiB/s nei sei bracci. I byte effettivi variano da 469 a 480 MiB. Il client mantiene una sola sessione SMB durante le letture del worker. PID e istante d'avvio coincidono ai due estremi di ciascuna finestra. [Dettaglio per finestra](smb-server-data/k5-cesa/matched-01.tsv)

| Coppia | NFS effettivo, software → CESA, MiB | CPU worker, s | CPU worker per MiB SMB, ms | CPU NAS occupata, % |
|---|---:|---:|---:|---:|
| 1 | 480 → 475 | 7,05 → 3,09 | 146,9 → 64,4 | 81,89 → 74,53 |
| 2 | 475 → 469 | 7,09 → 3,08 | 147,7 → 64,2 | 80,76 → 73,90 |
| 3 | 475 → 474 | 7,00 → 3,14 | 145,8 → 65,4 | 79,59 → 74,84 |

Il tempo CPU del worker per MiB cala fra il 55,1% e il 56,6%. Il valore mediano passa da 146,9 a 64,4 ms/MiB. Il minor costo del worker è misurato sugli stessi 48 MiB. La CPU totale occupata scende di 4,75–7,37 punti percentuali con 1–6 MiB NFS effettivi in meno. Quest'ultimo confronto riguarda pari domanda offerta, con il lavoro totale verificato indicato per ciascun braccio.

I fault minori del worker passano da 2.223–3.461 a 11.917–11.956. I fault maggiori sono zero. L'RSS osservato a fine misura scende da 16.816–23.020 a 12.876–13.268 KiB. Le letture RSS sono puntuali. Gli intervalli fra i GET includono le attese imposte dal banco. Il TSV conserva anche la pausa massima interna al singolo GET.

## Costo dentro GnuTLS

Otto GET completi da 16 MiB senza NFS, sempre a READ da 120 KiB. Per ogni provider e replica una prova usa la sonda AEAD e una ne è priva, con ordine invertito. Il relay verifica le lunghezze e il client verifica l'intero file. Il tempo CPU del thread racchiude la chiamata `gnutls_aead_cipher_encryptv2`. Include la preparazione eseguita dentro GnuTLS e, nel braccio AF_ALG, il logging del provider. Gli istogrammi associano 136 chiamate piene e un residuo ai dati di ciascun GET strumentato. I messaggi di controllo sono conteggiati a parte. [Dati della diagnostica](smb-server-data/k5-cesa/aead-diag-01.tsv)

| Replica | CPU GnuTLS software → CESA, ms/MiB di file | Mediana CPU per risposta piena, ms |
|---|---:|---:|
| 1 | 129,49 → 41,88 | 15,13 → 4,87 |
| 2 | 129,26 → 41,82 | 15,09 → 4,85 |

La CPU per MiB nella chiamata si riduce di circa il 68% nelle due repliche. La durata lato client comprende relay e verifica del worker. I tick occupati del NAS comprendono i controlli via SSH, le guardie e gli altri carichi. Nei quattro confronti fra sonda attiva e spenta, la differenza di CPU occupata sul NAS va da −310 a +1.050 ms su intervalli di durata diversa. Questa dispersione non offre una correzione utilizzabile per il tempo all'interno di GnuTLS. Il tempo del thread resta distinto dalla CPU del worker nel confronto a pari byte.

Il banco qualifica il vantaggio di CESA a 120 KiB su questo TS-419P+, a RAID inattivo. Il limite di produzione rimane 8 MiB. Le letture durante manutenzione RAID, gli upload e una distribuzione con dimensione diversa richiedono una qualifica distinta.
