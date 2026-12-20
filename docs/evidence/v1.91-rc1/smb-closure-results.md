# Chiusura del confronto Samba, CESA e memoria

Riferimento `f5d0fb1`, r4 con C2+C0, TS-419P+, coalescenza RX/TX 250/0 µs, sonda MMIO spenta e RAID1 sano e inattivo. Il servizio ordinario usa il massimo READ di 8 MiB. Le prove usano un listener isolato, SMB 3.1.1 con AES-128-CCM e firma obbligatorie, fixture sintetiche e client invariati. [Piano e soglie](smb-closure-plan.md)

## Provider confermati sul NAS

Ogni GET diagnostico ha trasferito 16 MiB con digest integro. C ha prodotto 136 messaggi da 122.960 B e un residuo da 65.616 B, tutti attribuiti a CESA. I profili automatici a 128 KiB, 256 KiB e 8 MiB hanno registrato rispettivamente 128, 64 e 2 fallback sui messaggi dati pieni. I due profili software confermano l'ambiente e il binario. Il conteggio degli IRQ rimane un dato complementare. [Ricevute SIM-06](../../../tools/smb-datapath/closure/sim06/closure-provider/manifest.json)

Il test sulla callback AES pubblica di Nettle misura 540.685 callback in-place sul messaggio pieno da 8 MiB sia con porzioni da 32 KiB sia con porzioni da 128 KiB. Il backend Revival esegue due invii aggregati a 120 KiB. Il driver registra i due `skcipher` AES. Il prototipo usa queste primitive in porzioni aggregate, con un unico messaggio autenticato prima della consegna. [Dossier del backend](smb-close-backend.md)

## `stream32` a 8 MiB contro stock automatico

Due sessioni nuove a NFS offerto a 8 MiB/s, due coppie per ordine, quattro controlli stock e dodici finestre con integrità verificata. I delta SMB di `stream32` sono 0, +16, +16 e +16 MiB per 60 s. La mediana è +0,267 MiB/s, ma nell'ordine O→S la mediana resta esattamente sul margine di 8 MiB. Le pause del file sono scese in quattro coppie su quattro, una oltre la deriva misurata nella propria sessione. NFS e dashboard restano entro i rispettivi margini. Il miglioramento della banda in entrambi gli ordini resta da confermare sopra soglia. [Coppie, ordini e deriva](smb-closure-stream32.md)

Lo screening isolato ha misurato 2,667 MiB/s con O e 2,933 MiB/s con S. Lo screening con NFS libero ha misurato 1,067 MiB/s in entrambi i bracci. In quest'ultimo caso la pausa massima è scesa da 14,400 a 12,600 s. NFS e il throughput aggregato sono cresciuti nella coppia, con una deriva del controllo dello stesso ordine. Ciascuno screening rappresenta una sola coppia. [Screening a domanda variabile](smb-closure-stream32.md)

## Confronto conclusivo CESA a 120 KiB contro stream32 a 8 MiB

Nei sei blocchi primari, 36 finestre integre, nessun timeout e due sessioni indipendenti per carico. C ha migliorato SMB e le pause oltre margine in tutte le dodici coppie. La tabella riporta mediane dei delta appaiati C meno S, quattro coppie per carico. [Ordini, coppie e riscontri](smb-closure-stream32.md)

| Carico | SMB, MiB/s | Aggregato SMB + NFS, MiB/s |
|---|---:|---:|
| SMB isolato | +2,586 | +2,586 |
| NFS offerto a 8 MiB/s | +2,519 | +2,486 |
| NFS libero | +1,248 | +0,906 |

La seconda sessione con NFS libero ha perso 0,650 e 1,400 MiB/s NFS. In una coppia il progresso aggregato è sceso di 0,239 MiB/s. L'unico blocco supplementare ha confermato il costo per NFS, con −1,883 e −1,350 MiB/s nei due ordini, entrambe oltre la deriva. SMB ha guadagnato 1,149 e 1,453 MiB/s, l'aggregato −0,734 e +0,103 MiB/s. Entrambi i bracci C hanno accorciato la pausa di 10,5 s. Il risultato del throughput aggregato a NFS libero resta inconcludente. Il compromesso si valuterà in SCHED-01. Il riferimento per la candidata resta stock automatico a 8 MiB. [Conferma separata](../../../tools/smb-datapath/closure/sim06/closure-cs-free-confirm/manifest.json)

## CESA incrementale a 8 MiB

La matrice offline ha verificato l'equivalenza con Nettle a 32, 64, 96, 120 e 128 KiB di tetto interno, su host e ARM926 emulato. AF_ALG host usa driver AES-NI dichiarati, distinto da Marvell. La prima prova Marvell autonoma a 32 e 120 KiB ha superato sei casi su sei, includendo il vettore standard, una lunghezza appena oltre la soglia storica e 8.388.688 B. Il budget misurato sui socket è 180.224 B. Sul messaggio pieno, la CPU thread TX è 247,356 ms a 32 KiB e 225,697 ms a 120 KiB. La durata è rispettivamente 787,192 e 885,351 ms, una misura per taglia. Heap esplicito 32.800 e 122.912 B, oltre a stack e risorse del kernel. [Matrice, selezione e sonda](smb-close-backend.md)

I due listener isolati hanno trasferito e verificato un GET da 16 MiB per taglia. Ciascuno ha completato due READ da 8 MiB con una risposta autenticata per READ. Il log attribuisce tutti e quattro i messaggi dati a Marvell. Il percorso a 32 KiB ha effettuato 514 invii per messaggio, quello a 120 KiB 138. Le due chiamate TX per taglia hanno consumato 548,864 e 456,312 ms CPU thread. La durata monotona locale al server è stata 2.423,787 e 1.521,506 ms. Sono due messaggi per braccio strumentato, separati dal confronto a sonde interne spente. La prova applicativa conferma interoperabilità di questi GET. La qualifica del comportamento su guasto e concorrenza richiede evidenze separate. [Controlli del ponte Samba](../../../tools/smb-datapath/closure/native-abi/README.md)

A sonde interne spente, le due sessioni indipendenti in ordine opposto e con NFS offerto a 8 MiB/s hanno ottenuto gli stessi valori SMB. I controlli stock di ciascuna sessione sono stati 2,133 MiB/s. H32 ha raggiunto 5,067 MiB/s e H120 6,133 MiB/s, guadagnando rispettivamente 176 e 240 MiB per 60 s sul controllo. NFS effettivo è rimasto fra 7,933 e 7,950 MiB/s. Le pause massime sono state 9,7–11,7 s nei controlli, 4,4–4,6 s con H32 e 3,4–3,7 s con H120. Le otto finestre valide hanno verificato l'integrità dei byte dichiarati. Un tentativo antecedente della conferma è rimasto interrotto per il problema client documentato sotto. [Estratto con provenienza e soglie](../../../wiki/docs/testing/evidence/smb-cesa/r4/manifest.json)

H120 è la configurazione da sottoporre a review per prima sul TS-419P+. H32 conserva il profilo con 90.112 B di heap in meno per richiesta, con una banda SMB inferiore nel carico provato. Prima di proporre il passaggio al servizio ordinario servono prove H con NFS libero, client indipendenti, memoria simultanea e ritiro a rete reale della risposta su errore o disconnessione. Durante il check RAID rimane disponibile solo l'evidenza storica del profilo ordinario. La configurazione pubblica conserva 8 MiB stock.

## Riuso del temporaneo a 120 KiB

Il controllo nativo dopo `fork` e tutti i quattro GET da 16 MiB sono riusciti. A pari provider, entrambi i riusi hanno effettuato un'allocazione del mapping e 136 riusi. Nella diagnostica AF_ALG stock/riuso i fault minori del thread sono 1.689/91. La CPU del tratto osservato è 658,77/684,80 ms, con 17,33 ms nel rilascio del riuso. In software i fault sono 122/31 e la CPU 2.062,1/2.087,3 ms. Il percorso conserva le due copie e aggiunge la pulizia del temporaneo. Il limite di memoria residente rimasta impegnata è 31 pagine per worker. [Proprietà e prove RAM](smb-close-ram.md)

Nel blocco a lavoro uguale, tutte le quattro finestre hanno trasferito e verificato 48 MiB. In AF_ALG il riuso ha ridotto i fault minori del worker da 11.581 a 5.318 con CPU pari a 3,01 s in entrambi i bracci. La RSS finale è aumentata di 896 KiB e il tempo dei GET di 1,848 s. In software i fault sono scesi da 3.860 a 2.049 e la CPU da 7,11 a 7,05 s. Il banco ha prodotto una singola coppia valida per provider. [Risultati e limiti del riuso](smb-close-ram.md)

Nel blocco finale a ritmo pareggiato ogni finestra ha completato 29 GET da 120 KiB a intervalli di due secondi, con integrità verificata e NFS offerto a 8 MiB/s. In software stock → P1 i fault minori sono scesi da 869 a 84 e la CPU da 610 a 600 ms. Con AF_ALG i fault sono scesi da 924 a 141 e la CPU da 380 a 360 ms. La durata cumulata dei GET è cresciuta di 462 ms in software e 96 ms in AF_ALG. La memoria anonima finale è aumentata di 116 KiB in entrambi i profili. Le due coppie misurano il profilo richiesto con sonde interne spente. La diagnostica precedente attribuisce al primo tocco del temporaneo riusato 31 fault di raccolta in entrambi i percorsi e ulteriori 60 nella prima chiamata contigua AF_ALG. Questa copertura identifica il primo tocco del mapping P1. Nei profili stock il dettaglio per fase è ignoto. P1 resta in laboratorio perché i fault risparmiati non hanno prodotto un beneficio netto ripetibile. [Proiezione SIM-06](../../../tools/smb-datapath/p1/sim06/closure-p1-pace/manifest.json)

## Interruzione del client e recupero del banco

Alle 05:24:58–59 UTC l'aggiornamento Ubuntu del PC ha sostituito le librerie Samba 4.23.6-1ubuntu2.4 con 1ubuntu2.8. Il client isolato originale, ancora alla revisione 1ubuntu2.4, ha poi fallito anche su `--version` per simboli versionati mancanti. Il fenomeno è locale al caricatore del PC. Il tentativo P1 fixed-1 è stato interrotto prima dei GET AF_ALG. La coppia software precedente è integra, ma l'aggiornamento coincide con il braccio di riuso secondo la correlazione retrospettiva dei clock. La conserviamo fuori dal confronto prestazionale. La prima conferma H in ordine inverso si è interrotta al login di O, prima di ogni trasferimento. Le guardie e il recupero del listener ordinario sono risultati regolari in entrambi i casi.

Sono state estratte in una directory privata sotto `out/smb-close` sei dipendenze coincidenti con il client isolato, dalla snapshot Ubuntu `20261210T120000Z`. L'indice associa a ciascun pacchetto il digest SHA-256, verificato dopo download. `InRelease` ha firma valida con la chiave Ubuntu Archive Automatic Signing Key (2018). SHA-256 `9abdb8a363ef05486c2d4e4bf1a1d2563ae524f10145a2e3e72d0f8b9c3514e5`. SHA-256 di `Packages.xz` `d957c2eae803fddd72a6f84b02077124487894c07f1079441077e0b07f2e154d`. Il binario estratto e quello originale coincidono con SHA-256 `05b8a3f871e5748a2a3dcba73cc3ec1e33255a3187922058f15aa4d20737821c`. Il client carica le librerie solo nel processo di laboratorio. Il login di controllo ha poi restituito exit 0 e profilo protetto verificato. Il riferimento del NAS e i pacchetti Ubuntu installati restano invariati. [Ubuntu Snapshot Service](https://snapshot.ubuntu.com/)
