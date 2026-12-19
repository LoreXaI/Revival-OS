# r4 · Copie nelle risposte SMB e costo condiviso

L’esperimento usa il TS-419P+ sulla r4 e il MAC originale. Il listener Samba privato è in sola lettura, con file sintetici separati e accesso dal client del banco. I test conservano SMB 3.1.1 con AES-128-CCM, firma richiesta, crediti e timeout. Il client emette READ completi da 8 MiB senza impostazioni aggiuntive per la dimensione. Il RAID1 è inattivo durante queste prove.

## Correttezza e provider

Il CESA sul kernel r4 espone gli skcipher AES ECB e CBC. Il backend dedicato già qualificato ammette messaggi fino a **128 KiB comprese le intestazioni**. La risposta di 8.388.688 B supera la soglia e usa il software. Il NAS non offre un provider AES-CCM hardware per l’intero messaggio. Il prototipo usa l’API CCM incrementale standard di Nettle in trasmissione ed esclude il percorso hardware con questa dimensione. Restano invariati RX, nonce, tag e framing. [Verifica provider e vettori pubblici](tools/smb-datapath/provider/README.md)

I banchi con GnuTLS privata e Samba ARM r4 confermano l’eliminazione di 16.777.376 byte di copie esplicite a ogni READ pieno. Lo spazio di lavoro conteggiato nel livello vettoriale passa da 8.388.736 B a 232 B. Il dato include il temporaneo e l’AAD nel percorso stock, o il contesto e un blocco di appoggio nello streaming. Non include tutte le altre copie del servizio. Sono passati gli 88 casi host con ASan/UBSan, sei modalità ARM e tre errori simulati. La review indipendente ha individuato una selezione ambigua della GnuTLS emulata. La verifica ora forza la libreria privata e controlla le mappe del loader prima delle prove. [Prototipo e riproduzione](tools/smb-datapath/tx-buffers/README.md)

## Riferimento fisico e provenienza della contesa

| Finestra r4 di 60 s | SMB MiB/s | NFS MiB/s | Primo READ, s | Pausa massima, s | IRQ Ethernet · SATA · CESA |
| --- | ---: | ---: | ---: | ---: | --- |
| SMB isolato | 2,93 | 0 | 4,34 | 9,40 | 16.722 · 222 · 120 |
| SMB e NFS, file separati | 1,07 | 25,37 | 12,41 | 12,90 | 113.863 · 12.395 · 64 |

Le finestre iniziano con i file a cache fredda. L’array ha letto rispettivamente 398.544 e 3.300.384 settori. CPU totale per MiB aggregato pari a 355,51 ms per SMB isolato e 39,35 ms in contesa. In contesa il denominatore include 64 MiB SMB e 1.522 MiB NFS, quindi il valore caratterizza l’intero banco. Non rappresenta il costo per MiB di Samba. [Dati e contatori della baseline](smb-server-data/r4-smb-copy-baseline.json)

La campagna precedente con i file residenti agli estremi aveva contato 17 e 19 IRQ SATA, 9.311 e 55.998 IRQ Ethernet e 360 settori MD in entrambe le condizioni sui circa 29 s campionati. Questo sostiene la priorità delle misure CPU, copie e IRQ di rete. Il confronto a cache fredda mostra anche il contributo I/O sotto NFS. Gli IRQ SATA del controller condiviso 88SX7042 non misurano il tempo CPU del driver. Gli IRQ CESA sono globali e possono includere il traffico di controllo. [Dati SATA al commit 388222a](https://github.com/LoreXaI/Revival-OS/blob/388222a/docs/evidence/v1.91-rc1/sata-mv/smb-comparison.tsv)

## Pilota fisico delle dimensioni interne

| Percorso TX | SMB MiB/s | CPU mediana per chiamata | Tempo mediano per chiamata | Picco RSS osservato |
| --- | ---: | ---: | ---: | ---: |
| GnuTLS r4 | 3,20 | 1.065 ms | 2.081 ms | 36,45 MiB |
| Cursore Nettle 96 KiB | 3,20 | 990 ms | 1.922 ms | 28,54 MiB |
| Cursore Nettle 128 KiB | 3,20 | 992 ms | 2.192 ms | 28,21 MiB |
| Cursore Nettle 64 KiB | 3,20 | 989 ms | 1.893 ms | 28,18 MiB |
| Cursore Nettle 32 KiB | 3,84 | 986 ms | 1.833 ms | 28,18 MiB |
| Replica strumentata di GnuTLS | 3,20 | 1.066 ms | 2.098 ms | 36,37 MiB |

Una finestra SMB isolata da 25 s per variante, su file sintetici, con due richieste in sospeso al limite e tutti i byte consegnati verificati. Le mediane delle chiamate includono anche trasformazioni riuscite dopo il termine client. Escludendo quelle oltre il campionamento NAS il segno delle differenze CPU rimane uguale. 3,84 MiB/s corrisponde a una coppia di READ completata in più nella finestra. Il vantaggio di CPU tra le quattro dimensioni del cursore è inferiore allo 0,7%.

La replica strumentata registra 45,72 ms mediani di CPU per raccolta e allocazione, 995,61 ms nel provider, 24,29 ms per ridistribuzione e rilascio. Il tempo completo include parti aggiuntive e le singole mediane non sono additive. Lo streaming software usa un percorso diverso di ingresso alla libreria. La differenza CPU complessiva non isola da sola il costo delle copie. I lotti da 32 KiB passano al confronto appaiato per throughput e latenza osservati nel pilota. [Dati del pilota, IRQ e processo](smb-server-data/r4-smb-copy-pilot.json)

## Tre coppie da 60 s con NFS libero

Con le sonde interne TX disattivate, lo streaming software ha consegnato 80 MiB SMB in ognuna delle tre finestre. Stock ha consegnato 64, 64 e 80 MiB nei casi appaiati. I byte consegnati sono stati tutti verificati. L’ordine è stock–stream, stream–stock, stock–stream, con file distinti a cache fredda e READ da 8 MiB.

| Variazione appaiata, stream meno stock | Coppia 1 | Coppia 2 | Coppia 3 |
| --- | ---: | ---: | ---: |
| SMB, MiB/s | +0,27 | +0,27 | 0,00 |
| NFS, MiB/s | −0,27 | +1,92 | −0,07 |
| Prima risposta, s | −0,00 | −1,66 | −0,76 |
| Pausa massima fra due progressi, s | −1,00 | −0,80 | −0,10 |
| Picco RSS osservato, MiB | −7,48 | −7,72 | −8,23 |
| CPU NAS per MiB aggregato, ms | +0,30 | −0,79 | +0,46 |
| IRQ/s Ethernet | −35 | +125 | +48 |
| IRQ/s SATA | −1,56 | +6,37 | −2,41 |
| IRQ/s CESA | +0,12 | +0,08 | −0,01 |

La riduzione della memoria si ripete in tutte le coppie. La CPU aggregata per MiB resta vicina al riferimento. Nella seconda coppia le letture MD e la domanda NFS effettivamente servita crescono insieme, quindi anche l’aumento degli IRQ di rete e SATA risente del volume di lavoro. Il tempo della prima risposta e l’intervallo massimo aiutano a giudicare la continuità con poche richieste complete. I dati non sostengono una stima del p99. [Finestre verificate](smb-server-data/r4-smb-copy-nfs-free.json) · [Delta appaiati](smb-server-data/r4-smb-copy-nfs-free-pairs.json)

## Ripetere i controlli

Il [supervisore di prova](tools/smb-datapath/tx-buffers/serve-tx.c) deve essere avviato soltanto dal banco che verifica la build r4, il socket isolato, i processi e la pulizia. Usa il binario Samba privato e le librerie già verificate sul NAS. Per i confronti senza le sonde AEAD e buffer compilare con `CLEAN_MEASURE`. Le credenziali effimere, i percorsi e le tracce locali restano nel banco privato.

```sh
python3 -B tools/smb-datapath/summarize-campaign.py "$BASELINE" "$PILOT"
python3 -B tools/smb-datapath/summarize-campaign.py --pairs "$NFS_FREE"
```

[Rapporto dei READ sulla r4](smb-datapath.md) · [Qualificazione separata del MAC](https://github.com/LoreXaI/Revival-OS/blob/experimental/mv643xx-eth/docs/evidence/v1.91-rc1/kernel-mv643xx-physical.md)
