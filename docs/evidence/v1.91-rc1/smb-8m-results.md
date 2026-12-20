# Risultati della campagna SMB a 8 MiB

Banco fisico TS-419P+, Linux 6.12.119 C2+C0, RX/TX 250/0 µs, snapshot MMIO spenti, RAID1 sano e inattivo. I listener temporanei usano SMB 3.1.1 con AES-128-CCM e firma obbligatorie. I controlli a READ inferiori sono confinati al laboratorio. Il massimo READ del listener ordinario è 8 MiB. [Piano e criteri](smb-8m-campaign.md)

## Provider e limite a 8 MiB

A 120 KiB l'intero GET diagnostico ha contato 137 risposte dati elaborate da CESA su 137. A 128 KiB le 128 risposte dati sono passate a Nettle. A 8 MiB entrambe le risposte piene sono passate a Nettle, anche con il selettore automatico. Il provino ha distinto i messaggi dati dai controlli piccoli rimasti idonei all'hardware. La build effettiva non offre il percorso AEAD incrementale necessario per 8 MiB. Il costo hardware corrispondente resta senza misura. [Prova del provider](smb-8m-provider.md)

Con NFS offerto a 8 MiB/s e sonde interne spente, le mediane delle tre coppie a 120 KiB sono 2,295 MiB/s SMB in software e 4,523 MiB/s con AF_ALG. Il throughput effettivo NFS è rimasto fra 7,900 e 7,950 MiB/s. I due controlli automatici a 8 MiB hanno dato entrambi 2,133 MiB/s SMB. I risultati a 120 KiB documentano un vantaggio circoscritto al formato e al carico provati. [Controlli e coppie P0](smb-8m-campaign.md#p0--riferimento-con-sonde-interne-spente)

## Fault di memoria e ritmo delle richieste

Nel pilota a 120 KiB, con tre GET e 48 MiB verificati per braccio, il worker è passato da 3.207 a 11.939 fault minori e da 7,04 a 3,09 s CPU con CESA. Con 29 READ singoli per braccio, a intervalli di circa 2 s e con identici byte SMB, il contrasto si è ridotto a 871 contro 924 fault e 610 contro 390 ms CPU. Lo scarto assoluto mediano fra gli intervalli effettivi è stato 12,9 ms. NFS ha trasferito 472 contro 470 MiB. [Memoria B1 e cadenza](smb-8m-memory.md)

La coppia strumentata a passo 2 s ha contato, per entrambi i provider, 29 fault durante l'allocazione del temporaneo e 785 durante la copia del payload. La crescita del buffer è avvenuta sul posto in 29 casi su 29 per braccio. La base virtuale è ricorsa in 28 confronti su 28, anche se il temporaneo aveva in genere 4 pagine residenti su 31 prima della copia. La sorgente risultava residente. Il thread nel braccio AF_ALG ha registrato altri 60 fault nella prima chiamata contigua. La sonda misura residenza e indirizzi relativi. Riuso delle pagine fisiche e indirizzi dei singoli fault restano ignoti. [Sonda dei siti](smb-8m-memory.md#osservazione-diretta-dei-siti-di-allocazione-e-copia)

Con READ consecutivi, il thread ha registrato 212 fault in software e 1.752 con AF_ALG. La copia del payload spiega 205 contro 1.629 fault. Il temporaneo delle risposte piene risultava già interamente residente in 127 su 136 casi in software e 78 su 136 con AF_ALG. Il riuso dello stesso indirizzo virtuale del temporaneo era più frequente in software, 118 contro 72 volte. Questi due GET associano la differenza alle pagine rese residenti durante la copia. Nella singola coppia strumentata con un GET breve ogni 2 s, i conteggi prima della chiamata contigua coincidono e gli intervalli effettivi differiscono in mediana di 12,574 ms in valore assoluto. Fra le coppie cambiano anche richieste in volo, taglia del GET e presenza di NFS. [Dati e limiti della replica](smb-8m-memory.md#confronto-continuo-con-la-sonda-dei-siti)

## Diagnostica software a 8 MiB

`stock` e `stream32` hanno completato un GET da 16 MiB per braccio, con digest verificati e due messaggi da 8.388.688 B ciascuno. `stream32` ha usato il cursore Nettle esistente, con blocchi interni fino a 32 KiB. La sonda ha contato 232 B di scratch, 257 lotti e 259 chiamate per messaggio, senza raccolta, ridistribuzione o riallocazioni nel tratto osservato. Nel replay a estratti stock materializza e poi ridistribuisce l'intero messaggio. Il cursore evita quindi due copie di 8.388.688 B ciascuna e tre richieste di riallocazione lungo quel percorso. I contatori interni stock restano ignoti nella misura fisica. [Replay indipendente](smb-8m-qualification.md)

Le due chiamate TX su ferro hanno consumato 2.120,009 ms CPU thread in stock e 1.969,271 ms in `stream32`, con un risparmio di 150,738 ms, pari al 7,11%. La prova include solo la funzione TX ed esclude file, coda TCP e lavoro del client. Il confronto cambia anche l'ingresso in Nettle. [Ricevute diagnostiche](../../../tools/smb-datapath/qualification-8m/sim06/p2-diagnostic-01/manifest.json)

## Prestazioni a 8 MiB con NFS limitato

Tutte le sei finestre da 60 s hanno verificato l'integrità dei byte dichiarati al taglio. Le sonde interne erano spente. I delta indicano `stream32` meno `stock`, con 20 campioni dashboard validi per finestra. [Finestre e coppie](../../../tools/smb-datapath/qualification-8m/p2-copy-limit-01.tsv)

| Coppia | Ordine | SMB, MiB/s | NFS, MiB/s | Pausa massima file, s | Dashboard p95, ms | CPU NAS, punti percentuali |
|---|---|---:|---:|---:|---:|---:|
| 1 | stock → stream32 | +0,267 | +0,017 | −0,400 | +36,121 | −0,243 |
| 2 | stream32 → stock | 0 | 0 | −1,700 | +16,825 | +0,189 |
| 3 | stock → stream32 | +0,533 | +0,017 | −1,900 | +74,269 | −0,499 |

Il guadagno SMB supera la soglia prefissata nelle due coppie aperte da stock. Con ordine invertito, il throughput è identico. Le pause del file migliorano in tutte e tre le coppie. Il p95 dashboard cresce entro il margine di 0,40 s. I cambiamenti dell'occupazione CPU NAS sono tutti inferiori a mezzo punto e cambiano segno. Le finestre dichiarano anche differenze di residenza iniziale e ritrasmissioni. La prova dimostra un risparmio nel TX isolato, mentre il beneficio prestazionale sotto carico resta da confermare in entrambi gli ordini. [Revisione e soglie](smb-8m-qualification.md#controllo-dei-criteri-p2)

La coppia osservata separata ha verificato 15 e 16 READ completi da 8 MiB e 476 MiB NFS per braccio. Il primo READ è passato da 10,126 a 8,736 s e il massimo intervallo fra completamenti da 11,263 a 8,471 s. Due READ erano ancora in volo al taglio per ciascun braccio. La CPU dei figli diretti stabili del processo Samba è passata da 18,31 a 18,16 s, il massimo RSS di un figlio da 37.376 a 29.172 KiB e i fault minori da 63.529 a 32.786. RSS indica il massimo osservato di un figlio su 58 campioni per braccio. La CPU e i fault si riferiscono al gruppo campionato. La strumentazione, la singola coppia e il diverso volume SMB verificato al taglio limitano l'interpretazione. [Finestre osservate](../../../tools/smb-datapath/qualification-8m/sim06/p2-copy-observed-01/manifest.json)

## Decisione per il firmware

Conservare il percorso ordinario a 8 MiB. Tenere `stream32` come candidato software di laboratorio per la memoria e la regolarità, con una replica indipendente e bilanciata prima di una scelta. Per P1 manca una variante di riuso del temporaneo GnuTLS con proprietà, pulizia e quota per worker qualificate. P2 hardware è sospeso per assenza del backend compatibile. Le prove comparative P3 e P4 non sono state aperte. Restano da qualificare il confronto a 8 MiB isolato e a NFS libero su C2, due client ordinari, disconnessione con richiesta pendente, memoria concorrente e l'eventuale concorrenza con un check RAID già attivo.

Il primo tentativo della sonda continua resta registrato come interrotto. Il riduttore richiedeva che il READ residuo fosse l'ultimo. La replica ha verificato il multinsieme delle dimensioni contro il relay, preservando l'ordine effettivo di completamento. Il controllo finale ha confermato kernel e impostazioni Ethernet, RAID1 sano e inattivo, assenza di errori ext4, SMB 8 MiB, NFS, rTorrent e dashboard operativi, e la rimozione delle risorse temporanee del banco. I nuovi lotti SIM-06 includono manifest separati con hash e divieto di fit. [Lotti e riproduzione](smb-8m-qualification.md#scambio-sim-06)
