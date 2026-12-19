# Samba cifrato sotto contesa NFS sulla r4

Il banco fisico del 19 dicembre 2026 usa un TS-419P+ sulla r4 con RAID1 inattivo e il driver Ethernet originale. L’istanza Samba temporanea serve due fixture sintetiche sullo stesso NAS e usa SMB 3.1.1 con AES-128-CCM. Sono rimasti attivi i controlli d’integrità. I digest delle copie SMB e delle letture NFS coincidono e il banco ha rimosso listener, file e credenziali temporanei. L’istanza Samba ordinaria è rimasta disponibile.

## Dove si accumula il ritardo

| Misura, finestra mista di 25 s | Risultato |
| --- | ---: |
| SMB ricevuto e verificato | 32 MiB, 1,28 MiB/s |
| NFS verificato | 40,24 MiB/s |
| Primo READ inviato → prima callback di ricezione | 13,053 s |
| Intervallo interno fra due scritture completate sul client | 11,120 s |
| Crediti dopo i due READ pendenti | 7.936, zero controlli bloccati |
| Durata di ciascuna scrittura locale da 8 MiB | 3,64–7,65 ms |
| GnuTLS, prime quattro chiamate complete da 8.388.688 B | 23,345 s trascorsi, 4,584 s di CPU del thread |
| Worker nei campioni interni alle quattro chiamate | 24 su 24 in stato R, 824 cambi di contesto involontari e zero volontari nei segmenti interni |
| Intervallo globale di campionamento, 29,23 s | CPU al 100%, 4,81 s di softirq e 6,56 s di nfsd |

I due READ da 8 MiB erano pendenti durante la pausa interna. Fra il secondo invio e la prima risposta di quella coppia, NFS ha completato 508 letture da 1 MiB. Il campionamento TCP ha visto comunque avanzare SMB di 1.838.960 byte in 27 campioni. L’avanzamento parziale sul socket precede il completamento osservato dal client. I dati escludono una lunga attesa dei crediti o delle scritture locali in questo episodio. Le risposte 5 e 6 sono censurate a fine finestra. [Cronologia dei READ](smb-server-data/r4-smb-read-timeline.json)

Il thread esegue circa 143 ms di CPU nella chiamata GnuTLS per MiB utile. Il tempo include preparazione e copie, oltre alla trasformazione crittografica. Detratta la CPU restano 18,761 s trascorsi durante le chiamate. Stato R, cambi di contesto e saturazione globale indicano una forte contesa di CPU. Il kernel in uso non espone una misura affidabile del tempo in run queue, quindi la quota esatta di attesa dello scheduler resta indeterminata. Il worker ha usato 5,20 s di CPU nell’intervallo campionato, con picco RSS di circa 36,5 MiB e 16.394 page fault minori. Sono contatori di processo e non misurano il costo dei singoli buffer. [Correlazione GnuTLS e worker](smb-server-data/r4-smb-aead-worker-timing.json) · [Contatori scheduler Linux 6.12](https://docs.kernel.org/6.12/scheduler/sched-stats.html)

Gli orologi client e NAS sono allineati entro l’inviluppo delle due misure di andata e ritorno. L’associazione fra coppie di chiamate e ricezioni è inferita da forma, ordine e isolamento. Le prime callback delle due coppie arrivano fra 187–647 ms e 126–586 ms dalla fine della seconda chiamata della rispettiva coppia. Entrambi i file risultavano residenti all’inizio e alla fine, ma il contatore MD è cresciuto di 360 settori e la finestra non supera il criterio rigoroso per la cache calda. Le sonde hanno un costo e questa finestra descrive un episodio, non una distribuzione delle prestazioni.

## Controllo con Samba isolato

Una terza finestra ha ripetuto le sonde sulla stessa fixture SMB con NFS fermo. Le due finestre strumentate hanno lo stesso incremento MD di 360 settori e la stessa dimensione READ. Entrambe hanno verificato l’integrità dei byte consegnati entro il termine di 25 s.

| Misura | Solo SMB | SMB con NFS |
| --- | ---: | ---: |
| SMB verificato | 80 MiB | 32 MiB |
| Velocità utile nella finestra | 3,20 MiB/s | 1,28 MiB/s |
| Primo READ inviato → prima callback di ricezione | 5,460 s | 13,053 s |
| Massima pausa interna fra scritture completate | 4,811 s | 11,120 s |
| Chiamate GnuTLS da 8 MiB interamente nella finestra | 10 | 4 |
| Tempo mediano trascorso per chiamata | 2,440 s | 5,775 s |
| CPU mediana del thread per chiamata | 1,064 s | 1,145 s |
| Softirq nell’intervallo globale di circa 29 s | 0,46 s | 4,81 s |

La mediana del tempo trascorso cresce di circa 2,37 volte, mentre quella del tempo CPU per chiamata cresce di circa l’8%. La prova sostiene la contesa di CPU come spiegazione principale dell’allungamento osservato. Rimane possibile un contributo di altri fattori. Il confronto usa una finestra strumentata per condizione e la CPU globale è prossima al 100% in entrambe, con una distribuzione diversa del lavoro. [Dati e riduzione del confronto](smb-server-data/r4-smb-mixed-vs-solo.json)

## CESA, temporanei e limite di 128 KiB

Una seconda finestra mista di 25 s ha registrato 32 MiB SMB a 1,28 MiB/s e NFS a 40,88 MiB/s, con gli stessi 360 settori sul contatore MD. Il log separato del provider conferma tre operazioni in cifratura e quattro in decifratura, di soli 68–180 byte. La cattura a permessi ristretti può perdere eventi eseguiti con un’altra identità effettiva. I contatori IRQ del CESA sono globali.

**Il backend AF_ALG dedicato passa al software sopra 128 KiB per il messaggio passato al transform, comprese le intestazioni SMB.** Le chiamate di risposta da 8.388.688 byte osservate sono quindi fuori dal percorso hardware secondo il controllo di lunghezza. Anche un READ da 128 KiB di dati può oltrepassare la soglia per via delle intestazioni. Il riscontro hardware sulle operazioni piccole rimane distinto dall’esclusione per dimensione sulle risposte grandi. [Soglia qualificata sul Kirkwood](../protocol-efficiency/samba.md#soglia-aes-ccm-di-128-kib) · [Controllo della forma nel backend Revival](../../../cesa/smb-ccm-transform-lab/prepare.py)

Samba 4.22.11 prepara un buffer di risposta e ne trasferisce la proprietà. GnuTLS 3.8.13 riceve i vettori e, nel percorso CCM, copia il messaggio in un temporaneo contiguo e poi ridistribuisce il risultato. Una risposta da 8 MiB più 80 byte comporta 16.777.376 byte di copie esplicite del messaggio e un temporaneo richiesto di 8 MiB più 96 byte, incluso il tag. Sono quantità derivate dal sorgente. Il costo CPU e la quota delle copie nella latenza richiedono una prova separata. Il percorso `encryptv` esistente raccoglie ancora i vettori. Vale la pena valutare un riuso circoscritto dei buffer Samba solo con un riscontro sul costo di allocazione, alle stesse dimensioni, concorrenza e selezione del provider. [Preparazione della risposta Samba](https://github.com/samba-team/samba/blob/samba-4.22.11/source3/smbd/smb2_read.c#L552-L686) · [Implementazione GnuTLS 3.8.13](https://github.com/gnutls/gnutls/blob/3.8.13/lib/crypto-api.c#L1603-L1710)

## Riproduzione

Le sonde sono strumenti di laboratorio per un listener isolato. Si conserva il controllo su identità di processo, socket, client e cleanup già previsto dal banco. Il codice rileva metadati di richiesta, I/O e temporizzazione. Le ricevute pubbliche usano tempi relativi e contatori aggregati. Le tracce originali restano private.

```sh
cd docs/evidence/v1.91-rc1/tools/smb-datapath
bash timeline/verify.sh
python3 -B compute/test_reduce.py
python3 -B timeline/replay.py "$MIXED_RUN"
python3 -B compute/correlate.py "$MIXED_RUN"
python3 -B compute/compare.py "$MIXED_RUN" "$SOLO_RUN"
```

Per verificare le quattro associazioni ABI effettive, passare a `timeline/verify.sh` il percorso del client x86-64 4.23.6 con SHA-256 fissato in `trace-get`. La fixture sintetica controlla ordine, crediti, scritture locali e interruzione a scadenza. La sonda AEAD avvolge il punto d’ingresso GnuTLS già usato da Samba, registra soltanto dimensioni, orologi e risultato e lascia alla libreria provider, chiavi e autenticazione. Il campionatore ARM legge procfs sui processi del solo listener di prova. [Sonda AEAD](tools/smb-datapath/aead-timing.c) · [Sonda client](tools/smb-datapath/timeline/timeline.c) · [Campionatore worker](tools/smb-datapath/compute/sample.c)

## Decisione

Conservare il limite SMB READ da 8 MiB e il backend qualificato. Il prossimo confronto va centrato sulla disponibilità di CPU per `smbd` e sul costo per MiB della costruzione delle risposte. Il confronto del driver Ethernet rimane separato e deve misurare se il suo costo di softirq e DMA cambia sul TS-419P+. I campioni di questo banco non bastano per attribuire il ritardo al driver.

La [qualificazione successiva delle copie TX](smb-copy-qualification.md) include il riscontro sul NAS e i delta appaiati di memoria, CPU e IRQ Ethernet, SATA e CESA.
